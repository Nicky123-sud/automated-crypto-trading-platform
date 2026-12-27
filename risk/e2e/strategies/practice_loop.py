"""A strategy for the practice end-to-end run only (risk/e2e). It is not a trading idea.

It signals an entry while the pair's 24-hour volume is above ``signal_volume``, which the run's own
market server controls per pair, with a stop 1.8% below the last price. An exit it signals at a
volume of zero, or beside an entry above ``EXIT_VOLUME``. By default nothing reaches the entry's
volume: only the parameter of the approved configuration makes it trade (S4-23). It reads the
ticker, not the candles, so the run need not wait for the next candle of the approved size (TD-49).
"""

from engine.strategy.base import TradeSignalStrategy
from freqtrade.strategy import DecimalParameter
from pandas import DataFrame

EXIT_VOLUME = 1500


class PracticeLoop(TradeSignalStrategy):
    timeframe = "1d"  # not the approved size: the approval must decide
    process_only_new_candles = False
    minimal_roi = {"0": 100}  # noqa: RUF012 - Freqtrade reads these as class attributes
    startup_candle_count = 0

    signal_volume = DecimalParameter(1, 9999, default=9999, decimals=4, space="buy")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        ticker = self.dp.ticker(metadata["pair"])
        wanted = ticker["baseVolume"] > float(self.signal_volume.value)
        dataframe["enter_long"] = int(wanted)
        dataframe["stop_price"] = ticker["last"] * 0.98203  # off the price tick on purpose
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:  # type: ignore[type-arg]
        # Beside an entry signal, so that Freqtrade never asks for the entry; or alone, which sells.
        volume = self.dp.ticker(metadata["pair"])["baseVolume"]
        dataframe["exit_long"] = int(volume > EXIT_VOLUME or volume == 0)
        return dataframe
