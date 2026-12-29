"""Candles for a backtest period, and the gap check that refuses incomplete data (S3-04).

Candles come from the local ``candles`` table (the S1-08 downloader; public data). Every price is
read as ``NUMERIC`` into ``Decimal`` (NEW-6). A period with any missing candle is refused with the
list of gaps: nothing is interpolated (S3-04 decision 4). The only gap that is passed over is one
that equals a named entry of ``backtest.halts`` exactly: candles the exchange itself does not have
(TD-76). Times are UTC-aware; a naive bound is
refused (A44).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from backtest.fills import Candle
from backtest.halts import NEVER_TRADED

__all__ = [
    "PAIRS",
    "TIMEFRAMES",
    "Gap",
    "GapError",
    "check_period",
    "gaps",
    "load_candles",
    "unexplained",
]

PAIRS: Final = ("BTC/USDT", "ETH/USDT", "BNB/USDT")  # A30, ADR-013
TIMEFRAMES: Final[dict[str, timedelta]] = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "4h": timedelta(hours=4),
    "1d": timedelta(days=1),
}
EXCHANGE: Final = "binance"


@dataclass(frozen=True, slots=True)
class Gap:
    pair: str
    start: datetime  # first missing candle
    end: datetime  # last missing candle
    missing: int


class GapError(ValueError):
    """The period has missing candles; the run is refused (no interpolation)."""

    def __init__(self, found: Sequence[Gap]) -> None:
        self.gaps = tuple(found)
        listed = "; ".join(
            f"{g.pair} {g.start.isoformat()}..{g.end.isoformat()} ({g.missing})" for g in found
        )
        super().__init__(f"candle gaps in the period, run refused: {listed}")


def check_period(pairs: Sequence[str], timeframe: str, start: datetime, end: datetime) -> None:
    """Refuse an unapproved pair, an unknown timeframe, a naive or empty period."""
    if not pairs:
        raise ValueError("name at least one pair")
    unknown = [p for p in pairs if p not in PAIRS]
    if unknown:
        raise ValueError(f"pairs {unknown} are not approved; only {list(PAIRS)} (A30)")
    if len(set(pairs)) != len(pairs):
        raise ValueError("a pair is named twice")
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"timeframe must be one of {sorted(TIMEFRAMES)}")
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("the period bounds must be timezone-aware (UTC, A44)")
    if end <= start:
        raise ValueError("the period must end after it starts")


def gaps(
    series: Mapping[str, Sequence[Candle]], timeframe: str, start: datetime, end: datetime
) -> list[Gap]:
    """Missing candles in ``[start, end)`` for every pair, as contiguous ranges."""
    step = TIMEFRAMES[timeframe]
    found: list[Gap] = []
    for pair, candles in series.items():
        present = {c.open_time for c in candles}
        run_start: datetime | None = None
        run_count = 0
        at = start
        while at < end:
            if at in present:
                if run_start is not None:
                    found.append(Gap(pair, run_start, at - step, run_count))
                    run_start, run_count = None, 0
            else:
                if run_start is None:
                    run_start = at
                run_count += 1
            at += step
        if run_start is not None:
            found.append(Gap(pair, run_start, end - step, run_count))
    return found


def unexplained(found: Sequence[Gap], timeframe: str) -> list[Gap]:
    """``found`` without the gaps that equal an entry of ``NEVER_TRADED``: same pair, same candle
    size, same first and same last candle."""
    named = {(e.pair, e.first, e.last) for e in NEVER_TRADED if e.timeframe == timeframe}
    return [g for g in found if (g.pair, g.start, g.end) not in named]


_SELECT: Final = (
    "SELECT open_time, open, high, low, close, volume FROM candles"
    " WHERE exchange = %(exchange)s AND symbol = %(pair)s AND timeframe = %(tf)s"
    " AND open_time >= %(start)s AND open_time < %(end)s ORDER BY open_time"
)


def load_candles(
    conn: Any, pairs: Sequence[str], timeframe: str, start: datetime, end: datetime
) -> dict[str, list[Candle]]:
    """The period's candles per pair (a psycopg connection); raises :class:`GapError` on a gap
    that is not named in ``backtest.halts``."""
    check_period(pairs, timeframe, start, end)
    series: dict[str, list[Candle]] = {}
    with conn.cursor() as cur:
        for pair in pairs:
            cur.execute(
                _SELECT,
                {"exchange": EXCHANGE, "pair": pair, "tf": timeframe, "start": start, "end": end},
            )
            series[pair] = [
                Candle(open_time=r[0], open=r[1], high=r[2], low=r[3], close=r[4], volume=r[5])
                for r in cur.fetchall()
            ]
    found = unexplained(gaps(series, timeframe, start, end), timeframe)
    if found:
        raise GapError(found)
    return series
