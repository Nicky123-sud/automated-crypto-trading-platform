"""Strategies used only by the container tests (S3-01). Not research strategies: no parameters.

Each signals on a fixed schedule of synthetic candles; they differ only in the stop they write.
"""

from engine.strategy.base import TradeSignalStrategy
from pandas import DataFrame

SIGNAL_EVERY = 48  # candles (4 hours of 5-minute candles)
STOP_FRACTION = 0.98  # the test stop: 2% below the signal close


class _Scheduled(TradeSignalStrategy):
    timeframe = "5m"
    minimal_roi = {"0": 100}  # noqa: RUF012 - Freqtrade reads these as class attributes
    startup_candle_count = 0

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["enter_long"] = (dataframe.index % SIGNAL_EVERY == SIGNAL_EVERY - 1).astype(int)
        self.write_stop(dataframe)
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["exit_long"] = (dataframe.index % SIGNAL_EVERY == SIGNAL_EVERY // 2).astype(int)
        return dataframe

    def write_stop(self, dataframe: DataFrame) -> None:
        dataframe["stop_price"] = dataframe["close"] * STOP_FRACTION


class SignalWithStop(_Scheduled):
    """A valid stop on every signal: entries happen only if the backtest risk client approves."""


class SignalWithoutStop(_Scheduled):
    """No stop_price column at all: every entry must be refused."""

    def write_stop(self, dataframe: DataFrame) -> None:
        return None


class SignalStopAboveEntry(_Scheduled):
    """A stop above the entry price: every entry must be refused."""

    def write_stop(self, dataframe: DataFrame) -> None:
        dataframe["stop_price"] = dataframe["close"] * 1.01


class SignalStopNaN(_Scheduled):
    """A NaN stop: every entry must be refused."""

    def write_stop(self, dataframe: DataFrame) -> None:
        dataframe["stop_price"] = float("nan")
