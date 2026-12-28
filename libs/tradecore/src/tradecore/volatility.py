"""The average true range, one formula for the research and the permission gate (S4-28, #426).

The research labels every candle with it (``backtest.regime``) and the risk service measures the
market with it at the moment of a decision (ADR-019), so both must use this code and not a copy.
``ATR = the simple mean of the last ATR_PERIOD true ranges``; one more candle is needed, because
the first true range is measured against the close before it.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from itertools import pairwise
from typing import Final, Protocol

from tradecore.money import MoneyError

__all__ = ["ATR_PERIOD", "HighLowClose", "atr_fraction", "true_range"]

ATR_PERIOD: Final = 14


class HighLowClose(Protocol):
    @property
    def high(self) -> Decimal: ...
    @property
    def low(self) -> Decimal: ...
    @property
    def close(self) -> Decimal: ...


def true_range(candle: HighLowClose, previous_close: Decimal) -> Decimal:
    return max(
        candle.high - candle.low,
        abs(candle.high - previous_close),
        abs(candle.low - previous_close),
    )


def atr_fraction(candles: Sequence[HighLowClose]) -> Decimal:
    """The ATR of the newest candle as a fraction of its close. ``candles`` are in time order and
    without a hole, which only the caller can know; too few of them raises."""
    window = candles[-(ATR_PERIOD + 1) :]
    if len(window) <= ATR_PERIOD:
        raise MoneyError(f"the average true range needs {ATR_PERIOD + 1} candles")
    ranges = [true_range(candle, before.close) for before, candle in pairwise(window)]
    return sum(ranges, Decimal(0)) / ATR_PERIOD / window[-1].close
