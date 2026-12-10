"""A simple trend and volatility regime label per candle (S3-04; replaced by S5-09's detector).

For each candle, from the candles **up to and including it** (no look-ahead):

- trend: the close against its simple moving average over :data:`TREND_PERIOD` candles, and the
  average's slope over the same window: ``up`` (close above a rising average), ``down`` (close
  below a falling one), otherwise ``flat``;
- volatility: the average true range over :data:`ATR_PERIOD` candles as a fraction of the close,
  ``high`` when above the median of that fraction so far, otherwise ``low``.

The label is ``"<trend>_<volatility>"`` (for example ``up_high``), or ``warmup`` until both windows
are full. Decimal only.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from statistics import median
from typing import Final

from backtest.fills import Candle

__all__ = ["ATR_PERIOD", "LABELS", "TREND_PERIOD", "WARMUP", "label_at", "labels"]

TREND_PERIOD: Final = 50
ATR_PERIOD: Final = 14
WARMUP: Final = "warmup"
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
