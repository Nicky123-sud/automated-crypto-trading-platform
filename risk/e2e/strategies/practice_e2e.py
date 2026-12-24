"""A strategy for the practice end-to-end run only (risk/e2e). It is not a trading idea.

It signals an entry while the last closed candle's volume is above 100, which the run's own market
server controls per pair, with a stop 1.8% below the close.
"""

from engine.strategy.base import TradeSignalStrategy
from pandas import DataFrame


class PracticeE2E(TradeSignalStrategy):
    timeframe = "1m"
    minimal_roi = {"0": 100}  # noqa: RUF012 - Freqtrade reads these as class attributes
    startup_candle_count = 0

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["enter_long"] = (dataframe["volume"] > 100).astype(int)
        dataframe["stop_price"] = dataframe["close"] * 0.98203  # off the price tick on purpose
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["exit_long"] = 0
        return dataframe
