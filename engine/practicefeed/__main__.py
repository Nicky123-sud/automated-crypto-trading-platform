"""Keep one practice account's equity and books current (S4-21, #326; ADR-017).

Every :data:`TICK_SECONDS` it

1. asks Binance's public market-data host for the best bids (no key) and stores them for the risk
   service. A mark's time is when the request was sent, so it is never newer than the price. The
   dashboard's price stream is display-only and is not read here (TD-11);
2. values the account's **own books** (starting capital plus recorded simulated fills) and records
   the equity snapshot the risk service decides on. The first one after 00:00 UTC is the day's
   start (A44). If a held coin has no fresh price, nothing is recorded: equity becomes unknown
   after 90 seconds and every entry is refused;
3. on start and every minute, checks the books and records the run (ADR-011 R4, R7).

Freqtrade's database is never read. The process holds no exchange key and places no order. Its
database role (``feed_app``, TD-42) cannot read or write an approval, an order or a fill. It serves
one account, which must be labelled ``simulated``. A failure is logged and retried on the next
tick; an old value is never written as new.

    DATABASE_URL (feed_login), TRADEPLAT_ACCOUNT_ID
    python -m engine.practicefeed
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Final
from urllib.parse import quote
from uuid import UUID

import structlog
from riskengine import practice
from riskengine.capital import read_capital
from riskengine.contracts import PAIRS, canonical_uuid
from riskengine.equity import Mark
from riskengine.snapshots import take_snapshot
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from engine.recorder.binance_public import REST_BASE_URL
from tradecore.money import to_decimal

__all__ = [
    "RECONCILE_SECONDS",
    "TICK_SECONDS",
    "Feed",
    "Tick",
    "main",
    "marks_from",
    "public_bids",
    "serve",
]

TICK_SECONDS: Final = 10
RECONCILE_SECONDS: Final = 60  # ADR-011 R4b
HTTP_TIMEOUT_SECONDS: Final = 5
MAX_ANSWER_BYTES: Final = 65_536
HEARTBEAT: Final = Path(tempfile.gettempdir()) / "practicefeed.tick"

log = structlog.get_logger("practicefeed")


Bids = Callable[[], Awaitable[Mapping[str, Mark]]]


def marks_from(raw: bytes, at: datetime) -> dict[str, Mark]:
    """The approved pairs' marks from one ``bookTicker`` answer. A malformed pair is left out; a
    malformed answer raises."""
    rows = json.loads(raw)
    if not isinstance(rows, list):
        raise ValueError("bookTicker: a list was expected")
    names = {pair.replace("/", ""): pair for pair in PAIRS}
    found: dict[str, Mark] = {}
    for row in rows:
        try:
            pair = names[row["symbol"]]
            if not isinstance(row["bidPrice"], str):  # a JSON number would be a float
                continue
            bid = to_decimal(row["bidPrice"], name="bid")
        except (ValueError, KeyError, TypeError, ArithmeticError):
            continue
        if bid > 0:
            found[pair] = Mark(pair, bid, at)
    return found


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def public_bids(base: str = REST_BASE_URL) -> Bids:
    """Best bids from ``GET /api/v3/ticker/bookTicker``: public market data, no key, no redirect."""
    symbols = json.dumps([p.replace("/", "") for p in PAIRS], separators=(",", ":"))
    url = f"{base}/api/v3/ticker/bookTicker?symbols={quote(symbols)}"
    opener = urllib.request.build_opener(_NoRedirect)

    def fetch() -> bytes:
        with opener.open(url, timeout=HTTP_TIMEOUT_SECONDS) as answer:
            return bytes(answer.read(MAX_ANSWER_BYTES))

    async def bids() -> Mapping[str, Mark]:
        at = datetime.now(UTC)
        return marks_from(await asyncio.to_thread(fetch), at)

    return bids


@dataclass(frozen=True)
class Tick:
    equity: Decimal | None  # None: unknown, nothing recorded
    reconciled: str | None  # None: not due


@dataclass
class Feed:
    engine: AsyncEngine
    bids: Bids
    account_id: UUID
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    last_check: datetime | None = None

    async def _marks(self) -> Mapping[str, Mark]:
        """No answer is no prices: an account without coins still has a known equity."""
        try:
            return await self.bids()
        except (OSError, ValueError) as exc:
            log.warning("practice_prices_unavailable", error_type=type(exc).__name__)
            return {}

    async def tick(self) -> Tick:
        async with self.engine.begin() as conn:
            capital = await read_capital(conn, self.account_id)
        if capital is None or capital.label != practice.LABEL:
            raise LookupError("not a practice account")
        checked = None
        start = self.last_check is None
        now = self.now()
        if self.last_check is None or (now - self.last_check).total_seconds() >= RECONCILE_SECONDS:
            async with self.engine.begin() as conn:
                checked = await practice.reconcile(
                    conn, self.account_id, "start" if start else "timer"
                )
            self.last_check = now
        marks = await self._marks()
        now = self.now()  # after the bids: a mark newer than the snapshot would not count
        async with self.engine.begin() as conn:
            await practice.lock(conn, self.account_id)  # no fill lands between books and snapshot
            await practice.write_marks(conn, marks)
            balances = await practice.read_balances(conn, self.account_id)
            snapshot = await take_snapshot(
                conn, self.account_id, balances, marks, now, source="simulated"
            )
        return Tick(None if snapshot is None else snapshot.equity, checked)


async def serve(
    feed: Feed, stop: asyncio.Event, *, ticks: int | None = None, every: int = TICK_SECONDS
) -> int:
    """Tick until ``stop`` (or ``ticks`` times, for tests). Returns the number that failed."""
    failed = done = 0
    while not stop.is_set() and (ticks is None or done < ticks):
        try:
            result = await feed.tick()
            level = log.info if result.equity is not None else log.warning
            level("practice_tick", equity_known=result.equity is not None, check=result.reconciled)
            HEARTBEAT.touch()  # the container health check reads its age
        except Exception as exc:
            failed += 1
            log.error("practice_tick_failed", error_type=type(exc).__name__)
        done += 1
        try:
            await asyncio.wait_for(stop.wait(), timeout=every)
        except TimeoutError:
            continue
    return failed


def main(env: Mapping[str, str] | None = None) -> int:
    env = os.environ if env is None else env
    account = canonical_uuid(env.get("TRADEPLAT_ACCOUNT_ID", ""))
    missing = [name for name in ("DATABASE_URL",) if not env.get(name)]
    if account is None:
        missing.append("TRADEPLAT_ACCOUNT_ID")
    if account is None or missing:
        log.error("settings_missing", names=missing)
        return 2

    async def run() -> None:
        engine = create_async_engine(env["DATABASE_URL"], pool_pre_ping=True)
        try:
            await serve(Feed(engine, public_bids(), account), asyncio.Event())
        finally:
            await engine.dispose()

    asyncio.run(run())
    return 0


if __name__ == "__main__":
    sys.exit(main())
