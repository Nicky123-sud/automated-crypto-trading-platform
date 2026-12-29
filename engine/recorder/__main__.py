"""Run the public order-book and trade recorder (S1-09). Public WebSocket streams, no API key.

  DATABASE_URL=postgresql://... python -m engine.recorder --duration-hours 24 --interval 5

Every connection failure is logged as a reconnect and retried with capped exponential backoff;
the recorder only stops at the deadline. Without ``--duration-hours`` it has none (S3-15, #324: the
``recorder`` service). What was missed while it was away, by a cut connection or because it was not
running, is written to ``market_data_gaps`` with the first rows after it. A summary goes to stdout
and to --report when given.

Order books start from a REST request. While the exchange wants silence (TD-65) none is sent: the
trades go on, and the books start again afterwards, with the hole recorded as a gap.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import os
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import psycopg
import websockets

from engine.marketdata.klines import RateLimitedError, UpstreamError, http_get
from engine.marketdata.store import GAP_SQL, SILENCE_LEFT_SQL, SILENCE_SQL, STATUS_SQL
from engine.recorder.binance_public import REST_BASE_URL, WS_BASE_URL, stream_url
from engine.recorder.continuity import Continuity, Missed
from engine.recorder.session import APPROVED_PAIRS, RecorderSession, pair_for

EXCHANGE = "binance"
SNAPSHOT_LIMIT = 1000
LAST_ANSWER_SECONDS = 2  # what a cut connection waits for an order book on its way
SILENCE_CHECK_SECONDS = 60  # a stored silence is read again after this long at most
HEARTBEAT = Path(tempfile.gettempdir()) / "recorder.tick"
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
_LAST_SNAPSHOT_SQL = (
    "SELECT max(exchange_ts) FROM orderbook_snapshots WHERE exchange = %s AND symbol = %s"
)
_LAST_TRADE_SQL = (
    "SELECT trade_id, exchange_ts FROM public_trades WHERE exchange = %s AND symbol = %s"
    " ORDER BY exchange_ts DESC, trade_id::bigint DESC LIMIT 1"
)


@dataclass
class Totals:
    snapshots: int = 0
    trades: int = 0
    reconnects: int = 0
    resyncs: int = 0
    gaps: int = 0


def _dsn() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise SystemExit("DATABASE_URL is not set")
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def backoff(attempt: int, cap: float = 60.0) -> float:
    """1, 2, 4, ... seconds, capped."""
    return float(min(2 ** max(attempt - 1, 0), cap))


def _fetch_snapshot(rest_base: str, symbol: str) -> dict[str, Any]:
    query = urlencode({"symbol": symbol, "limit": SNAPSHOT_LIMIT})
    url = f"{rest_base.rstrip('/')}/api/v3/depth?{query}"
    body: dict[str, Any] = json.loads(http_get(url))  # https only
    return body


@dataclass
class Silence:
    """Whether the exchange may be asked now. Lives as long as the recorder, so that a new
    connection does not ask either if the silence could not be stored."""

    conn: psycopg.AsyncConnection[Any]
    until: float = 0.0  # on the event loop's clock

    async def may_ask(self) -> bool:
        now = asyncio.get_running_loop().time()
        if now < self.until:
            return False
        left = SILENCE_CHECK_SECONDS
        try:
            row = await (await self.conn.execute(SILENCE_LEFT_SQL)).fetchone()
            if row is not None:
                left = int(row[0])
        except psycopg.Error as error:  # nobody can say: no request
            log.error("silence_not_read reason=%s", type(error).__name__)
        if left > 0:
            log.warning("quiet wait_seconds=%d: no order book is asked for", left)
            self.until = now + min(left, SILENCE_CHECK_SECONDS)
        return left <= 0

    async def begin(self, seconds: int) -> None:
        """The exchange asked for it: nobody on this computer asks."""
        self.until = max(self.until, asyncio.get_running_loop().time() + seconds)
        log.warning("rate_limited wait_seconds=%d", seconds)
        try:
            await self.conn.execute(SILENCE_SQL, (seconds,))
        except psycopg.Error as error:  # the recorder keeps it all the same
            log.error("silence_not_stored reason=%s", type(error).__name__)


async def _last_recorded(conn: psycopg.AsyncConnection[Any], interval: float) -> Continuity:
    """Where the stored books and trades end: what comes next is compared with that."""
    seen = Continuity(timedelta(seconds=interval))
    for pair in APPROVED_PAIRS:
        cursor = await conn.execute(_LAST_SNAPSHOT_SQL, (EXCHANGE, pair))
        row = await cursor.fetchone()
        if row is not None and row[0] is not None:
            seen.books[pair] = row[0]
        cursor = await conn.execute(_LAST_TRADE_SQL, (EXCHANGE, pair))
        row = await cursor.fetchone()
        if row is not None:
            seen.trades[pair] = (int(row[0]), row[1])
    return seen


async def _write(
    conn: psycopg.AsyncConnection[Any],
    session: RecorderSession,
    depth: int,
    totals: Totals,
    seen: Continuity,
) -> list[str]:
    snapshots, resync = session.take_snapshots(depth)
    trades = session.take_trades()
    missed: list[Missed] = []
    newest: dict[tuple[str, str], datetime] = {}
    for s in snapshots:
        pair = pair_for(s.symbol)
        missed += seen.snapshot(pair, s.exchange_ts)
        newest[pair, "book"] = s.exchange_ts
    for t in trades:
        pair = pair_for(t.symbol)
        missed += seen.trade(pair, int(t.trade_id), t.exchange_ts)
        newest[pair, "trades"] = t.exchange_ts
    # One transaction: rows after a gap are never stored without the gap.
    async with conn.transaction(), conn.cursor() as cur:
        for gap in missed:
            await cur.execute(
                GAP_SQL, (EXCHANGE, gap.pair, gap.series, gap.start, gap.end, gap.missing)
            )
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
        for (pair, series), at in newest.items():
            await cur.execute(STATUS_SQL, (EXCHANGE, pair, series, at))
    for gap in missed:
        log.warning("gap %s %s: %d missing from %s to %s", *gap)
    totals.snapshots += len(snapshots)
    totals.trades += len(trades)
    totals.gaps += len(missed)
    if len(snapshots) == len(session.books):
        HEARTBEAT.touch()  # the container health check reads its age
    return resync


async def _last_answers(tasks: list[asyncio.Task[dict[str, Any]]], silence: Silence) -> None:
    """The connection ends, but an answer still on its way may be a request for silence."""
    if tasks:
        await asyncio.wait(tasks, timeout=LAST_ANSWER_SECONDS)
    for task in tasks:
        if not task.cancel() and isinstance(error := task.exception(), RateLimitedError):
            await silence.begin(error.wait_seconds)


async def _connection(  # noqa: PLR0913 - one connection's settings, all keyword-only
    conn: psycopg.AsyncConnection[Any],
    *,
    url: str,
    rest_base: str,
    depth: int,
    interval: float,
    deadline: float,
    totals: Totals,
    seen: Continuity,
    silence: Silence,
) -> None:
    loop = asyncio.get_running_loop()
    session = RecorderSession()
    async with websockets.connect(url, open_timeout=15, ping_interval=20, max_size=2**22) as ws:
        log.info("connected to %s", url)
        pending: dict[str, asyncio.Task[dict[str, Any]]] = {}

        wanted = set(session.books)  # they need an order book from the exchange

        next_write = loop.time() + interval
        try:
            while loop.time() < deadline:
                for symbol in sorted(wanted - set(pending)):
                    if not await silence.may_ask():
                        session.books[symbol].reset()  # nothing piles up until it can be asked for
                        continue
                    wanted.discard(symbol)
                    pending[symbol] = asyncio.create_task(
                        asyncio.to_thread(_fetch_snapshot, rest_base, symbol)
                    )
                wait = max(0.01, min(deadline, next_write) - loop.time())
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=wait)
                except TimeoutError:
                    raw = None
                wanted.update(session.handle(raw) if raw is not None else [])
                for symbol, task in list(pending.items()):
                    if task.done():
                        del pending[symbol]
                        try:
                            wanted.update(session.load_snapshot(symbol, task.result()))
                        except RateLimitedError as limited:
                            await silence.begin(limited.wait_seconds)
                            wanted.add(symbol)
                if loop.time() >= next_write:
                    wanted.update(await _write(conn, session, depth, totals, seen))
                    next_write += interval
        finally:
            totals.resyncs += session.resyncs
            await _write(conn, session, depth, totals, seen)
            await _last_answers(list(pending.values()), silence)


async def run(args: argparse.Namespace) -> Totals:
    loop = asyncio.get_running_loop()
    hours = args.duration_hours
    deadline = math.inf if hours is None else loop.time() + hours * 3600
    url = stream_url([p.replace("/", "") for p in APPROVED_PAIRS], args.ws_base)
    totals = Totals()
    failures = 0
    async with await psycopg.AsyncConnection.connect(_dsn(), autocommit=True) as conn:
        seen = await _last_recorded(conn, args.interval)
        silence = Silence(conn)
        while loop.time() < deadline:
            written = totals.snapshots
            try:
                await _connection(
                    conn,
                    url=url,
                    rest_base=args.rest_base,
                    depth=args.depth,
                    interval=args.interval,
                    deadline=deadline,
                    totals=totals,
                    seen=seen,
                    silence=silence,
                )
                failures = 0
            except (
                OSError,
                TimeoutError,
                ValueError,
                UpstreamError,
                websockets.WebSocketException,
            ) as exc:
                # A connection that worked ends the earlier failures: Binance cuts every one daily.
                failures = 1 if totals.snapshots > written else failures + 1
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
    parser.add_argument("--duration-hours", type=float, help="run until stopped if left out")
    parser.add_argument("--interval", type=float, default=5.0, help="seconds between snapshots")
    parser.add_argument("--depth", type=int, default=20)
    parser.add_argument("--ws-base", default=WS_BASE_URL)
    parser.add_argument("--rest-base", default=REST_BASE_URL)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    started = datetime.now(tz=UTC)
    log.info("recorder started for %s, hours: %s", APPROVED_PAIRS, args.duration_hours or "no end")
    totals = asyncio.run(run(args))
    finished = datetime.now(tz=UTC)
    summary = (
        f"# Recorder run\n\nStarted {started:%Y-%m-%d %H:%M:%S} UTC, finished "
        f"{finished:%Y-%m-%d %H:%M:%S} UTC ({finished - started} elapsed).\n\n"
        f"- Snapshots written: {totals.snapshots}\n- Trades written: {totals.trades}\n"
        f"- Reconnects (logged): {totals.reconnects}\n- Book resyncs (logged): {totals.resyncs}\n"
        f"- Gaps recorded: {totals.gaps}\n"
    )
    sys.stdout.write(summary)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(summary, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
