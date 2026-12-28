"""Keep the stored candles current (S3-15, #324). Public market data only, no API key.

    DATABASE_URL (market_login)
    python -m engine.marketdata

Every minute, three seconds after it begins, each pair and timeframe whose newest closed candle is
not stored yet is read from there to now. So an interruption of any length is caught up by the next
round, and a stopped service has nothing to remember: the database says where to go on. On start and
once a day (UTC) the whole stored history is checked for holes, which are read again. A hole the
exchange has no candles for stays in ``market_data_gaps``.

A series with nothing stored starts :data:`BACKFILL` back; older history is the downloader's job
(``engine.downloader``). Each answer is stored before the next request, and storing a candle twice
does nothing. The service never deletes or changes a candle.

Before every request it reads until when the exchange wants silence (TD-65), and asks for nothing
until then, also if that cannot be read. When it is told itself (429 or 418) it stores the end at
the same place, so that the practice feed is silent too. What it missed is read by the next round.
"""

from __future__ import annotations

import logging
import os
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Final, Protocol

import psycopg

from engine.downloader.binance_vision import Candle
from engine.downloader.store import TIMEFRAMES, find_gaps, insert_candles
from engine.marketdata.klines import (
    BinanceKlines,
    RateLimitedError,
    UpstreamError,
    last_closed,
)
from engine.marketdata.store import (
    bounds,
    record_gaps,
    record_success,
    seconds_of_silence,
    silence,
)
from engine.recorder.session import APPROVED_PAIRS

__all__ = ["BACKFILL", "CandleService", "main", "seconds_to_next_round"]

EXCHANGE: Final = "binance"
BACKFILL: Final = timedelta(days=30)
ROUND_SECONDS: Final = 60
SETTLE_SECONDS: Final = 3  # a candle needs a moment to appear after it closed
PAUSE_MS: Final = 100  # at most 10 requests a second: a fifth of the public limit
MAX_SLEEP_SECONDS: Final = 3600  # of a stored silence: then it is read again
HEARTBEAT: Final = Path(tempfile.gettempdir()) / "marketdata.tick"

log = logging.getLogger("engine.marketdata")


class Klines(Protocol):
    def server_time(self) -> datetime: ...
    def candles(
        self, pair: str, timeframe: str, first: datetime, last: datetime
    ) -> list[Candle]: ...


class QuietError(Exception):
    """The exchange may not be asked now: it wants silence, or nobody can say whether it does."""

    def __init__(self, wait_seconds: int) -> None:
        super().__init__(f"no request for {wait_seconds} s")
        self.wait_seconds = wait_seconds


Connect = Callable[[], psycopg.Connection[Any]]


def _pause() -> None:
    time.sleep(PAUSE_MS / 1000)


@dataclass
class CandleService:
    klines: Klines
    connect: Connect
    exchange: str = EXCHANGE
    pause: Callable[[], None] = _pause
    checked: dict[tuple[str, str], date] = field(default_factory=dict)

    def _fill(
        self,
        conn: psycopg.Connection[Any],
        pair: str,
        timeframe: str,
        first: datetime,
        last: datetime,
    ) -> int:
        """Read and store the candles from ``first`` to ``last``. Returns how many were new."""
        stored = 0
        while first <= last:
            _may_ask(conn)
            page = self.klines.candles(pair, timeframe, first, last)
            if not page:
                break  # the exchange has none
            stored += insert_candles(conn, self.exchange, pair, timeframe, page)
            first = page[-1].open_time + TIMEFRAMES[timeframe]
            self.pause()
        return stored

    def _check(
        self, conn: psycopg.Connection[Any], pair: str, timeframe: str, last: datetime
    ) -> None:
        """Look for holes in everything that is stored, and up to ``last``; fill what can be."""
        held = bounds(conn, self.exchange, pair, timeframe)
        if held is None:
            return
        end = last + TIMEFRAMES[timeframe]
        gaps = find_gaps(conn, self.exchange, pair, timeframe, held[0], end)
        if gaps:
            record_gaps(conn, self.exchange, pair, timeframe, gaps)
            filled = sum(self._fill(conn, pair, timeframe, gap.start, gap.end) for gap in gaps)
            left = find_gaps(conn, self.exchange, pair, timeframe, held[0], end)
            log.info(
                "gaps pair=%s timeframe=%s found=%d filled_candles=%d left=%d missing_candles=%d",
                pair,
                timeframe,
                len(gaps),
                filled,
                len(left),
                sum(gap.missing for gap in left),
            )
            gaps = left
        record_gaps(conn, self.exchange, pair, timeframe, gaps)

    def _series(
        self, conn: psycopg.Connection[Any], pair: str, timeframe: str, now: datetime
    ) -> bool:
        """Bring one series up to date. True if its newest closed candle is stored."""
        last = last_closed(now, timeframe)
        key, today = (pair, timeframe), now.date()
        held = bounds(conn, self.exchange, pair, timeframe)
        due = self.checked.get(key) != today
        if held is not None and key not in self.checked:
            # Just started: how far the series fell behind is a gap too, so look before filling.
            self._check(conn, pair, timeframe, last)
            due = False
            held = bounds(conn, self.exchange, pair, timeframe)
        first = last - BACKFILL if held is None else held[1] + TIMEFRAMES[timeframe]
        if first <= last:
            stored = self._fill(conn, pair, timeframe, first, last)
            log.info("stored pair=%s timeframe=%s candles=%d", pair, timeframe, stored)
            held = bounds(conn, self.exchange, pair, timeframe)
        if due:
            self._check(conn, pair, timeframe, last)
        self.checked[key] = today
        if held is None or held[1] < last:
            return False
        record_success(conn, self.exchange, pair, timeframe, held[1])
        return True

    def round(self) -> list[str]:
        """One pass over every series. Returns the ones that are not current."""
        with self.connect() as conn:
            try:
                return self._round(conn)
            except RateLimitedError as limited:
                try:
                    conn.rollback()
                    silence(conn, limited.wait_seconds)
                except psycopg.Error as error:  # this service waits all the same
                    log.error("silence_not_stored reason=%s", _reason(error))
                raise

    def _round(self, conn: psycopg.Connection[Any]) -> list[str]:
        _may_ask(conn)
        now = self.klines.server_time()  # before the candles: what it calls closed is closed
        behind = []
        for pair in APPROVED_PAIRS:
            for timeframe in TIMEFRAMES:
                name = f"{pair} {timeframe}"
                try:
                    if not self._series(conn, pair, timeframe, now):
                        behind.append(name)
                except RateLimitedError:
                    raise
                except (UpstreamError, psycopg.DataError, psycopg.IntegrityError) as error:
                    conn.rollback()  # the other series go on
                    behind.append(name)
                    log.warning("unavailable series=%s reason=%s", name, _reason(error))
        return behind


def _may_ask(conn: psycopg.Connection[Any]) -> None:
    left = seconds_of_silence(conn)
    if left is None:
        raise QuietError(ROUND_SECONDS)
    if left > 0:
        raise QuietError(left)


def _reason(error: Exception) -> str:
    """A database error can name the host and the user: only its class is logged."""
    return str(error) if isinstance(error, UpstreamError) else type(error).__name__


def seconds_to_next_round(now: datetime) -> int:
    """Whole seconds until three seconds after the next minute began."""
    return ROUND_SECONDS - now.second + SETTLE_SECONDS


def serve(
    service: CandleService,
    *,
    sleep: Callable[[int], None] = time.sleep,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    rounds: int | None = None,
) -> None:
    """Run until stopped (or ``rounds`` times, for tests). A failed round is tried again."""
    done = 0
    while rounds is None or done < rounds:
        wait = 0
        try:
            behind = service.round()
            if behind:
                log.warning("behind series=%s", ", ".join(behind))
            else:
                HEARTBEAT.touch()  # the container health check reads its age
        except RateLimitedError as error:
            wait = error.wait_seconds
            log.warning("rate_limited wait_seconds=%d", wait)
        except QuietError as error:
            wait = min(error.wait_seconds, MAX_SLEEP_SECONDS)
            log.warning("quiet wait_seconds=%d", error.wait_seconds)
        except (UpstreamError, psycopg.Error) as error:
            log.warning("round_failed reason=%s", _reason(error))
        done += 1
        sleep(max(wait, seconds_to_next_round(now())))


def main(env: Mapping[str, str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    env = os.environ if env is None else env
    dsn = env.get("DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://", 1)
    if not dsn:
        log.error("DATABASE_URL is not set")
        return 2
    serve(CandleService(BinanceKlines(), lambda: psycopg.connect(dsn, connect_timeout=10)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
