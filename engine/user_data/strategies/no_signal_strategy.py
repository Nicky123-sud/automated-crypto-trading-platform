"""Placeholder strategy for the local stack: it never emits a signal.

Freqtrade needs a strategy to start, so this one keeps the dry-run engine running on public data
without ever creating an entry or exit. Since S3-01 it inherits the strategy base, so even a
signal would go through the risk client (which refuses everything outside backtesting).
"""

from engine.strategy.base import TradeSignalStrategy
from pandas import DataFrame


class NoSignalStrategy(TradeSignalStrategy):
    timeframe = "5m"
    minimal_roi = {"0": 10}  # noqa: RUF012 - Freqtrade reads these as class attributes

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["enter_long"] = 0
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["exit_long"] = 0
        return dataframe
