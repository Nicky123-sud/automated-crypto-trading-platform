"""Placeholder strategy for the Sprint 1 local stack: it never emits a signal.

Strategies are out of scope in Sprint 1. Freqtrade requires one to start, so this one keeps the
engine running on public data without ever creating an entry or exit.
"""

from freqtrade.strategy import IStrategy
from pandas import DataFrame


class NoSignalStrategy(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "5m"
    minimal_roi = {"0": 10}  # noqa: RUF012 - Freqtrade reads these as class attributes
    stoploss = -0.02
    can_short = False

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["enter_long"] = 0
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        dataframe["exit_long"] = 0
        return dataframe
