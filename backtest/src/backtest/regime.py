"""A simple trend and volatility regime label per candle (S3-04; replaced by S5-09's detector).

For each candle, from the candles **up to and including it** (no look-ahead):

- trend: the close against its simple moving average over :data:`TREND_PERIOD` candles, and the
  average's slope over the same window: ``up`` (close above a rising average), ``down`` (close
  below a falling one), otherwise ``flat``;
- volatility: the average true range over :data:`ATR_PERIOD` candles as a fraction of the close,
  ``high`` when above the median of that fraction so far, otherwise ``low``.

The label is ``"<trend>_<volatility>"`` (for example ``up_high``), or ``warmup`` until both windows
are full. Decimal only.

**S5-09 Part A (#82): a causal research classifier on daily closes** (:func:`classify`), one of
``trend``, ``range``, ``sideways`` or ``unknown`` per day, from the closes up to and including
that day only. It feeds no strategy, gate or order. With ``n`` = S3-12's ``SIDEWAYS_DAYS`` and
``band`` = its ``SIDEWAYS_BAND`` (imported, one shared definition, still an owner decision, #223):

- ``unknown``: fewer than ``n`` days so far, or a missing day inside the last ``n``;
- ``sideways``: the last ``n`` closes pass ``g1.within_sideways_band`` (the G1 test itself);
- ``trend``: otherwise, when the net move over the window, ``|last / first - 1|``, exceeds ``band``;
- ``range``: otherwise (a wide band without that net move: an oscillation).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from statistics import median
from typing import Final

from backtest.fills import Candle
from backtest.g1 import SIDEWAYS_BAND, SIDEWAYS_DAYS, within_sideways_band

__all__ = [
    "ATR_PERIOD",
    "LABELS",
    "REGIMES",
    "TREND_PERIOD",
    "WARMUP",
    "classify",
    "classify_at",
    "label_at",
    "labels",
]

TREND_PERIOD: Final = 50
ATR_PERIOD: Final = 14
WARMUP: Final = "warmup"
REGIMES: Final = ("trend", "range", "sideways", "unknown")
LABELS: Final = (
    *(f"{trend}_{vol}" for trend in ("up", "down", "flat") for vol in ("high", "low")),
    WARMUP,
)


def _true_range(candle: Candle, previous_close: Decimal) -> Decimal:
    return max(
        candle.high - candle.low,
        abs(candle.high - previous_close),
        abs(candle.low - previous_close),
    )


def labels(candles: Sequence[Candle]) -> dict[datetime, str]:
    """The regime label of every candle, keyed by its open time."""
    out: dict[datetime, str] = {}
    closes: list[Decimal] = []
    ranges: list[Decimal] = []
    fractions: list[Decimal] = []
    averages: list[Decimal] = []
    for index, candle in enumerate(candles):
        closes.append(candle.close)
        if index > 0:
            ranges.append(_true_range(candle, candles[index - 1].close))
        if len(closes) >= TREND_PERIOD:
            averages.append(sum(closes[-TREND_PERIOD:], Decimal(0)) / TREND_PERIOD)
        if len(ranges) >= ATR_PERIOD:
            atr = sum(ranges[-ATR_PERIOD:], Decimal(0)) / ATR_PERIOD
            fractions.append(atr / candle.close)
        if len(averages) <= TREND_PERIOD or not fractions:
            out[candle.open_time] = WARMUP
            continue
        average, earlier = averages[-1], averages[-1 - TREND_PERIOD]
        if candle.close > average > earlier:
            trend = "up"
        elif candle.close < average < earlier:
            trend = "down"
        else:
            trend = "flat"
        volatility = "high" if fractions[-1] > median(fractions) else "low"
        out[candle.open_time] = f"{trend}_{volatility}"
    return out


def label_at(table: dict[datetime, str], at: datetime | None) -> str:
    """The label of the candle opening at ``at``; ``warmup`` if unknown."""
    if at is None:
        return WARMUP
    return table.get(at, WARMUP)


def classify_at(
    closes: Sequence[tuple[date, Decimal]],
    index: int,
    *,
    days: int = SIDEWAYS_DAYS,
    band: Decimal = SIDEWAYS_BAND,
) -> str:
    """The S5-09 research regime of day ``index``, from ``closes[: index + 1]`` only. ``days``
    and ``band`` default to the proposed rule (other values: #223 Part C only)."""
    if index + 1 < days:
        return "unknown"
    window = closes[index + 1 - days : index + 1]
    seen = [day for day, _ in window]
    span = timedelta(days=days - 1)
    if seen != sorted(set(seen)) or seen[-1] - seen[0] != span:
        return "unknown"  # a missing, repeated or out-of-order day inside the window
    values = [close for _, close in window]
    if within_sideways_band(values, days=days, band=band):
        return "sideways"
    first, last = values[0], values[-1]
    if first > 0 and abs(last / first - Decimal(1)) > band:
        return "trend"
    return "range"


def classify(
    closes: Sequence[tuple[date, Decimal]],
    *,
    days: int = SIDEWAYS_DAYS,
    band: Decimal = SIDEWAYS_BAND,
) -> list[str]:
    """The research regime of every day, in order (daily closes sorted by day, no look-ahead)."""
    return [classify_at(closes, i, days=days, band=band) for i in range(len(closes))]
