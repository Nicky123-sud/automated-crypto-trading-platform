"""A candle the exchange never had gives no entry signal, in the pinned Freqtrade (TD-76, #463).

Freqtrade puts a flat candle without volume in the place of a missing one. A backtest that passes
over a named hour (``backtest.halts``) therefore shows the strategies one such candle. Neither
candidate may ask for an entry on it. Synthetic candles only (A32).
"""

from __future__ import annotations

import unittest
from collections.abc import Callable

from freqtrade.data.converter import ohlcv_fill_up_missing_data
from pandas import DataFrame

from engine.strategy.container_tests import test_range_mean_reversion as ranging
from engine.strategy.container_tests import test_trend_ema_rsi as trending

PAIR = "BTC/USDT"


class MissingCandleTests(unittest.TestCase):
    def check(self, df: DataFrame, signals: Callable[[DataFrame], DataFrame]) -> None:
        would_have = 0
        asked = signals(df)
        for row in list(asked.index[asked["enter_long"] == 1])[:20]:
            gone = row + 1  # the candle after a signal: the likeliest place for another one
            filled = ohlcv_fill_up_missing_data(df.drop(index=gone), "5m", PAIR)
            flat = filled.iloc[gone]
            self.assertEqual(len(filled), len(df))
            self.assertEqual(flat["volume"], 0)
            before = df["close"].iloc[row]
            self.assertEqual([flat[c] for c in ("open", "high", "low", "close")], [before] * 4)
            self.assertEqual(signals(filled)["enter_long"].iloc[gone], 0)
            filled.loc[gone, "volume"] = 1.0
            would_have += int(signals(filled)["enter_long"].iloc[gone])
        self.assertGreater(would_have, 0, "the check must be able to see a signal there")

    def test_the_trend_strategy(self) -> None:
        df = trending.frame(trending.wave(1500))
        self.check(df, lambda d: trending.signals(trending.strategy(), d))

    def test_the_range_strategy(self) -> None:
        df = ranging.frame(ranging.range_then_breakout())
        self.check(df, lambda d: ranging.signals(ranging.strategy(), d))


if __name__ == "__main__":
    unittest.main()
