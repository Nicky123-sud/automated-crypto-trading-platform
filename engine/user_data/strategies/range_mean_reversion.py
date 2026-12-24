"""Candidate strategy: range mean-reversion, one entry and one exit at a time (S3-08, FR-10).

Replaces the excluded grid (ADR-006, P13): no resting multi-order ladder, only one long position
per pair (Freqtrade opens at most one trade per pair), entered near the bottom of a detected
range and closed at its middle.

- **Range:** a Donchian channel over ``range_period`` closed candles. It counts as a range only
  when its width is at most ``width_atr`` times the ATR (a quiet market, not a trend).
- **Breakout lock-out:** a close above or below the *previous* window's channel is a breakout.
  For the next ``range_period`` candles no entry is signalled, so the strategy goes quiet when the
  price leaves the range and stays quiet until a new range has formed.
- **Entry:** a valid range, no recent breakout, and the close in the lowest :data:`ENTRY_ZONE` of
  the range.
- **Stop:** ``range low - atr_mult * ATR`` on every signal row (``stop_price``); a row without a
  positive stop below the close never signals.
- **Exit:** the close reaches the middle of the range.

Every indicator uses only its own and earlier candles (rolling windows, recursive ATR), so adding
later candles never changes an earlier signal. Tuned parameters, at most three:
``range_period``, ``width_atr`` and ``atr_mult``. **This file holds the defaults only**; tuned
values, results and the G1/G2 evidence stay in the private research store (S3-10, A32). The
strategy emits signals only: it never calls the exchange.
"""

from engine.strategy.base import TradeSignalStrategy
from freqtrade.strategy import DecimalParameter, IntParameter
from pandas import DataFrame, Series, concat

ATR_PERIOD = 14
ENTRY_ZONE = 0.2  # the lowest fifth of the range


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


class RangeMeanReversion(TradeSignalStrategy):
    timeframe = "5m"
    minimal_roi = {"0": 100}  # noqa: RUF012 - no target: the exit is the range middle
    startup_candle_count = 300  # covers the longest range window plus its lock-out

    range_period = IntParameter(24, 144, default=48, space="buy")
    width_atr = DecimalParameter(3.0, 12.0, default=6.0, decimals=1, space="buy")
    atr_mult = DecimalParameter(0.5, 3.0, default=1.0, decimals=1, space="buy")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        period = int(self.range_period.value)
        dataframe["range_high"] = dataframe["high"].rolling(period).max()
        dataframe["range_low"] = dataframe["low"].rolling(period).min()
        dataframe["range_mid"] = (dataframe["range_high"] + dataframe["range_low"]) / 2
        dataframe["atr"] = atr(dataframe)
        dataframe["in_range"] = (dataframe["range_high"] - dataframe["range_low"]) <= float(
            self.width_atr.value
        ) * dataframe["atr"]
        breakout = (dataframe["close"] > dataframe["range_high"].shift(1)) | (
            dataframe["close"] < dataframe["range_low"].shift(1)
        )
        dataframe["breakout"] = breakout
        dataframe["recent_breakout"] = (
            breakout.astype(int).rolling(period, min_periods=1).max().astype(bool)
        )
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        width = dataframe["range_high"] - dataframe["range_low"]
        stop = dataframe["range_low"] - float(self.atr_mult.value) * dataframe["atr"]
        signal = (
            (dataframe.index >= self.startup_candle_count)
            & dataframe["in_range"]
            & ~dataframe["recent_breakout"]
            & (dataframe["close"] <= dataframe["range_low"] + ENTRY_ZONE * width)
            & (stop > 0)
            & (stop < dataframe["close"])
            & (dataframe["volume"] > 0)
        )
        dataframe["enter_long"] = signal.fillna(False).astype(int)
        dataframe["stop_price"] = stop.where(dataframe["enter_long"] == 1)
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["exit_long"] = (
            (dataframe["close"] >= dataframe["range_mid"]).fillna(False).astype(int)
        )
        return dataframe
