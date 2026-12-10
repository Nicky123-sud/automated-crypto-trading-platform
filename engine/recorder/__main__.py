"""Run the public order-book and trade recorder (S1-09). Public WebSocket streams, no API key.

  DATABASE_URL=postgresql://... python -m engine.recorder --duration-hours 24 --interval 5

Every connection failure is logged as a reconnect and retried with capped exponential backoff;
the recorder only stops at the deadline. A summary goes to stdout and to --report when given.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import psycopg
import websockets

from engine.recorder.binance_public import REST_BASE_URL, WS_BASE_URL, stream_url
from engine.recorder.session import APPROVED_PAIRS, RecorderSession, pair_for

EXCHANGE = "binance"
SNAPSHOT_LIMIT = 1000
log = logging.getLogger("recorder")

_SNAPSHOT_SQL = (
    "INSERT INTO orderbook_snapshots"
    " (exchange, symbol, exchange_ts, last_update_id, depth, bids, asks)"
    " VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING"
)
_TRADE_SQL = (
    "INSERT INTO public_trades (exchange, symbol, trade_id, exchange_ts, price, amount, side)"
    " VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING"
)


@dataclass
class Totals:
    snapshots: int = 0
    trades: int = 0
    reconnects: int = 0
    resyncs: int = 0


def _dsn() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise SystemExit("DATABASE_URL is not set")
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def backoff(attempt: int, cap: float = 60.0) -> float:
    """1, 2, 4, ... seconds, capped."""
    return float(min(2 ** max(attempt - 1, 0), cap))


def _fetch_snapshot(rest_base: str, symbol: str) -> dict[str, Any]:
    if not rest_base.startswith("https://"):
        raise ValueError("only https REST URLs are allowed")
    query = urlencode({"symbol": symbol, "limit": SNAPSHOT_LIMIT})
    url = f"{rest_base.rstrip('/')}/api/v3/depth?{query}"
    # https only, checked above (B310 is about file: and custom schemes)
    with urllib.request.urlopen(url, timeout=10) as response:  # noqa: S310  # nosec B310
        body: dict[str, Any] = json.loads(response.read())
    return body


async def _write(
    conn: psycopg.AsyncConnection[Any], session: RecorderSession, depth: int, totals: Totals
) -> list[str]:
    snapshots, resync = session.take_snapshots(depth)
    trades = session.take_trades()
    async with conn.cursor() as cur:
        if snapshots:
            await cur.executemany(
                _SNAPSHOT_SQL,
                [
                    (
                        EXCHANGE,
                        pair_for(s.symbol),
                        s.exchange_ts,
                        s.last_update_id,
                        depth,
                        json.dumps(s.bids),
                        json.dumps(s.asks),
                    )
                    for s in snapshots
                ],
            )
        if trades:
            await cur.executemany(
                _TRADE_SQL,
                [
                    (
                        EXCHANGE,
                        pair_for(t.symbol),
                        t.trade_id,
                        t.exchange_ts,
                        t.price,
                        t.amount,
                        t.side,
                    )
                    for t in trades
                ],
            )
    totals.snapshots += len(snapshots)
    totals.trades += len(trades)
    return resync


async def _connection(  # noqa: PLR0913 - one connection's settings, all keyword-only
    conn: psycopg.AsyncConnection[Any],
    *,
    url: str,
    rest_base: str,
    depth: int,
    interval: float,
    deadline: float,
    totals: Totals,
) -> None:
    loop = asyncio.get_running_loop()
    session = RecorderSession()
    async with websockets.connect(url, open_timeout=15, ping_interval=20, max_size=2**22) as ws:
        log.info("connected to %s", url)
        pending: dict[str, asyncio.Task[dict[str, Any]]] = {}

        def request_snapshot(symbol: str) -> None:
            pending[symbol] = asyncio.create_task(
                asyncio.to_thread(_fetch_snapshot, rest_base, symbol)
            )

        for symbol in session.books:
            request_snapshot(symbol)
        next_write = loop.time() + interval
        try:
            while loop.time() < deadline:
                wait = max(0.01, min(deadline, next_write) - loop.time())
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=wait)
                except TimeoutError:
                    raw = None
                resync: list[str] = session.handle(raw) if raw is not None else []
                for symbol, task in list(pending.items()):
                    if task.done():
                        del pending[symbol]
                        resync += session.load_snapshot(symbol, task.result())
                if loop.time() >= next_write:
                    resync += await _write(conn, session, depth, totals)
                    next_write += interval
                for symbol in resync:
                    if symbol not in pending:
                        request_snapshot(symbol)
        finally:
            totals.resyncs += session.resyncs
            await _write(conn, session, depth, totals)
            for task in pending.values():
                task.cancel()


async def run(args: argparse.Namespace) -> Totals:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + args.duration_hours * 3600
    url = stream_url([p.replace("/", "") for p in APPROVED_PAIRS], args.ws_base)
    totals = Totals()
    failures = 0
    async with await psycopg.AsyncConnection.connect(_dsn(), autocommit=True) as conn:
        while loop.time() < deadline:
            try:
                await _connection(
                    conn,
                    url=url,
                    rest_base=args.rest_base,
                    depth=args.depth,
                    interval=args.interval,
                    deadline=deadline,
                    totals=totals,
                )
                failures = 0
            except (OSError, TimeoutError, ValueError, websockets.WebSocketException) as exc:
                failures += 1
                totals.reconnects += 1
                delay = backoff(failures)
                log.warning(
                    "reconnect %d in %.0f s after %s: %s",
                    totals.reconnects,
                    delay,
                    type(exc).__name__,
                    exc,
                )
                await asyncio.sleep(min(delay, max(0.0, deadline - loop.time())))
    return totals


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine.recorder")
    parser.add_argument("--duration-hours", type=float, required=True)
    parser.add_argument("--interval", type=float, default=5.0, help="seconds between snapshots")
    parser.add_argument("--depth", type=int, default=20)
    parser.add_argument("--ws-base", default=WS_BASE_URL)
    parser.add_argument("--rest-base", default=REST_BASE_URL)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    started = datetime.now(tz=UTC)
    log.info("recorder started for %s, %.2f h", APPROVED_PAIRS, args.duration_hours)
    totals = asyncio.run(run(args))
    finished = datetime.now(tz=UTC)
    summary = (
        f"# Recorder run\n\nStarted {started:%Y-%m-%d %H:%M:%S} UTC, finished "
        f"{finished:%Y-%m-%d %H:%M:%S} UTC ({finished - started} elapsed).\n\n"
        f"- Snapshots written: {totals.snapshots}\n- Trades written: {totals.trades}\n"
        f"- Reconnects (logged): {totals.reconnects}\n- Book resyncs (logged): {totals.resyncs}\n"
    )
    sys.stdout.write(summary)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(summary, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
