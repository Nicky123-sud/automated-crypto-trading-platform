"""Candidate strategy: EMA trend with an RSI filter and an ATR stop (S3-06, FR-10).

- **Entry:** on a closed candle where the fast EMA is above the slow EMA and the RSI is inside its
  band. Every indicator is recursive (``ewm(adjust=False)``): a value depends only on its own and
  earlier candles, so adding later candles never changes an earlier signal.
- **Stop:** ``close - atr_mult * ATR`` on every signal row (``stop_price``). A row whose stop is
  missing, not positive or not below the close never signals; the base refuses it anyway.
- **Exit:** the fast EMA crosses back below the slow EMA. There is no profit target (S3-16): a trend
  strategy earns from its few long moves, and a fixed percentage means something else on every
  candle size (4% is far away on 5m and about one stop away on 4h).
- Long only (spot), no position adjustment: the base enforces both (ADR-009).

Tuned parameters, at most three (ticket decision): ``ema_fast``, ``ema_slow`` and ``atr_mult``.
**This file holds the defaults only.** Tuned values, results and the G1/G2 evidence stay in the
private research store (S3-10, A32); the walk-forward passes each variant in through Freqtrade's
parameter file in a throwaway work directory.

The strategy emits signals only: it never calls the exchange, and nothing here runs it in
dry-run or live mode.
"""

from engine.strategy.base import TradeSignalStrategy
from freqtrade.strategy import DecimalParameter, IntParameter
from pandas import DataFrame, Series, concat

RSI_PERIOD = 14
ATR_PERIOD = 14
RSI_LOW = 50  # the trend has momentum ...
RSI_HIGH = 70  # ... but is not yet overbought


def ema(series: Series, span: int) -> Series:
    return series.ewm(span=span, adjust=False).mean()


def rsi(close: Series, period: int = RSI_PERIOD) -> Series:
    """Wilder's RSI; recursive, so causal."""
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    return 100 - 100 / (1 + gain / loss)


def atr(dataframe: DataFrame, period: int = ATR_PERIOD) -> Series:
    """Wilder's average true range; recursive, so causal."""
    previous = dataframe["close"].shift(1)
    true_range = concat(
        [
            dataframe["high"] - dataframe["low"],
            (dataframe["high"] - previous).abs(),
            (dataframe["low"] - previous).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.ewm(alpha=1 / period, adjust=False).mean()


class TrendEmaRsi(TradeSignalStrategy):
    timeframe = "5m"
    minimal_roi = {"0": 100}  # noqa: RUF012 - no target: the exit is the cross back
    startup_candle_count = 400  # three times the longest slow EMA allowed below

    ema_fast = IntParameter(5, 40, default=12, space="buy")
    ema_slow = IntParameter(20, 130, default=50, space="buy")
    atr_mult = DecimalParameter(1.0, 4.0, default=2.0, decimals=1, space="buy")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["ema_fast"] = ema(dataframe["close"], int(self.ema_fast.value))
        dataframe["ema_slow"] = ema(dataframe["close"], int(self.ema_slow.value))
        dataframe["rsi"] = rsi(dataframe["close"])
        dataframe["atr"] = atr(dataframe)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        stop = dataframe["close"] - float(self.atr_mult.value) * dataframe["atr"]
        warmed = dataframe.index >= self.startup_candle_count
        signal = (
            warmed
            & (int(self.ema_fast.value) < int(self.ema_slow.value))
            & (dataframe["ema_fast"] > dataframe["ema_slow"])
            & dataframe["rsi"].between(RSI_LOW, RSI_HIGH)
            & (stop > 0)
            & (stop < dataframe["close"])
            & (dataframe["volume"] > 0)
        )
        dataframe["enter_long"] = signal.fillna(False).astype(int)
        dataframe["stop_price"] = stop.where(dataframe["enter_long"] == 1)
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        crossed_back = (dataframe["ema_fast"] < dataframe["ema_slow"]) & (
            dataframe["ema_fast"].shift(1) >= dataframe["ema_slow"].shift(1)
        )
        dataframe["exit_long"] = crossed_back.fillna(False).astype(int)
        return dataframe
