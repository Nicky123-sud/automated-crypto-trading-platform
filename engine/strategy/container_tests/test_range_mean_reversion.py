"""The range mean-reversion candidate inside the pinned Freqtrade (S3-08, FR-10).

Runs in the image (pandas and Freqtrade's parameter classes come from it). Synthetic candles
only; nothing from a real run is committed (A32).

- entries inside a detected range, in its lowest fifth, never during the warm-up;
- **no entry after a breakout** (synthetic range, then a strong trend);
- a positive stop below the close on every signal row, and no stop anywhere else;
- look-ahead: computing on a prefix of the candles gives exactly the full run's signals;
- at most three tuned parameters, defaults only in the file; a parameter file changes them.
"""

from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from freqtrade.enums import RunMode
from freqtrade.resolvers import StrategyResolver
from freqtrade.strategy.parameters import BaseParameter
from pandas import DataFrame, to_datetime

STRATEGY_DIR = Path("/freqtrade/user_data/strategies")
sys.path.insert(0, str(STRATEGY_DIR))

from range_mean_reversion import ENTRY_ZONE, RangeMeanReversion  # noqa: E402

START = datetime(2026, 1, 1, tzinfo=UTC)
STARTUP = RangeMeanReversion.startup_candle_count
BREAKOUT = 1200  # the candle where the trend starts


def frame(closes: list[float]) -> DataFrame:
    rows = []
    previous = closes[0]
    for i, close in enumerate(closes):
        rows.append(
            {
                "date": START + timedelta(minutes=5 * i),
                "open": previous,
                "high": max(previous, close) * 1.001,
                "low": min(previous, close) * 0.999,
                "close": close,
                "volume": 10.0,
            }
        )
        previous = close
    df = DataFrame(rows)
    df["date"] = to_datetime(df["date"], utc=True)
    return df


def range_then_breakout(count: int = 1600) -> list[float]:
    """A quiet range around 1000 (a 20-candle wave of +-10), then a trend of +3 a candle."""
    out = []
    for i in range(count):
        if i < BREAKOUT:
            out.append(1000 + 10 * math.sin(2 * math.pi * i / 20))
        else:
            out.append(1000 + 3 * (i - BREAKOUT + 1))
    return out


def strategy(**params: object) -> RangeMeanReversion:
    instance = RangeMeanReversion({"runmode": RunMode.BACKTEST, "dry_run": True})
    for name, value in params.items():
        getattr(instance, name).value = value
    return instance


def signals(instance: RangeMeanReversion, df: DataFrame) -> DataFrame:
    meta = {"pair": "BTC/USDT"}
    out = instance.populate_indicators(df.copy(), meta)
    out = instance.populate_entry_trend(out, meta)
    return instance.populate_exit_trend(out, meta)


class RangeMeanReversionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.df = frame(range_then_breakout())
        self.out = signals(strategy(), self.df)
        self.entries = self.out[self.out["enter_long"] == 1]

    def test_there_are_entries_inside_the_range_and_exits(self) -> None:
        self.assertGreater(len(self.entries), 0)
        self.assertGreater(int(self.out["exit_long"].sum()), 0)
        self.assertTrue(self.entries["in_range"].all())

    def test_no_signal_during_the_warmup(self) -> None:
        self.assertEqual(int(self.out["enter_long"].iloc[:STARTUP].sum()), 0)

    def test_no_entry_after_a_breakout(self) -> None:
        self.assertEqual(int(self.out["enter_long"].iloc[BREAKOUT:].sum()), 0)
        self.assertTrue(self.out["breakout"].iloc[BREAKOUT : BREAKOUT + 5].any())

    def test_entries_are_in_the_lowest_fifth_of_the_range(self) -> None:
        width = self.entries["range_high"] - self.entries["range_low"]
        ceiling = self.entries["range_low"] + ENTRY_ZONE * width
        self.assertTrue((self.entries["close"] <= ceiling + 1e-9).all())

    def test_every_signal_has_a_positive_stop_below_the_range(self) -> None:
        stops = self.entries["stop_price"]
        self.assertFalse(stops.isna().any())
        self.assertTrue((stops > 0).all())
        self.assertTrue((stops < self.entries["close"]).all())
        self.assertTrue((stops < self.entries["range_low"]).all())
        expected = self.entries["range_low"] - 1.0 * self.entries["atr"]
        self.assertTrue(((stops - expected).abs() < 1e-9).all())

    def test_no_stop_on_rows_without_a_signal(self) -> None:
        quiet = self.out[self.out["enter_long"] == 0]
        self.assertTrue(quiet["stop_price"].isna().all())

    def test_a_wide_market_is_not_a_range(self) -> None:
        out = signals(strategy(width_atr=0.5), self.df)  # no channel is that narrow
        self.assertEqual(int(out["enter_long"].sum()), 0)

    def test_appending_future_candles_does_not_change_past_signals(self) -> None:
        columns = ["enter_long", "exit_long", "stop_price", "range_high", "range_low", "atr"]
        for cut in (STARTUP + 40, 700, BREAKOUT - 1, BREAKOUT + 30):
            short = signals(strategy(), self.df.iloc[:cut].copy())
            full = self.out.iloc[:cut]
            for column in columns:
                left = short[column].reset_index(drop=True)
                right = full[column].reset_index(drop=True)
                same = (left == right) | (left.isna() & right.isna())
                self.assertTrue(same.all(), f"{column} changed before candle {cut}")

    def test_at_most_three_tuned_parameters_with_their_defaults(self) -> None:
        tuned = {
            name: value
            for name, value in vars(RangeMeanReversion).items()
            if isinstance(value, BaseParameter)
        }
        self.assertEqual(set(tuned), {"range_period", "width_atr", "atr_mult"})
        self.assertEqual(RangeMeanReversion.range_period.value, 48)
        self.assertEqual(float(RangeMeanReversion.width_atr.value), 6.0)
        self.assertEqual(float(RangeMeanReversion.atr_mult.value), 1.0)

    def test_long_only_and_no_position_adjustment(self) -> None:
        self.assertFalse(RangeMeanReversion.can_short)
        self.assertFalse(RangeMeanReversion.position_adjustment_enable)
        self.assertNotIn("enter_short", self.out.columns)


class RangeParameterFileTests(unittest.TestCase):
    def test_a_parameter_file_sets_the_tuned_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = STRATEGY_DIR / "range_mean_reversion.py"
            (folder / "range_mean_reversion.py").write_bytes(source.read_bytes())
            (folder / "range_mean_reversion.json").write_text(
                json.dumps(
                    {
                        "strategy_name": "RangeMeanReversion",
                        "params": {"buy": {"range_period": 72, "width_atr": 8.5, "atr_mult": 2.0}},
                    }
                )
            )
            config = {
                "strategy": "RangeMeanReversion",
                "strategy_path": str(folder),
                "runmode": RunMode.BACKTEST,
                "dry_run": True,
                "stake_currency": "USDT",
                "stake_amount": "unlimited",
                "timeframe": "5m",
                "user_data_dir": folder,
                "exchange": {"name": "binance", "pair_whitelist": ["BTC/USDT"]},
            }
            isolated = {k: v for k, v in os.environ.items() if not k.startswith("FREQTRADE__")}
            with mock.patch.dict(os.environ, isolated, clear=True):
                loaded = StrategyResolver.load_strategy(config)
                loaded.ft_bot_start()
        self.assertEqual(loaded.range_period.value, 72)
        self.assertEqual(float(loaded.width_atr.value), 8.5)
        self.assertEqual(float(loaded.atr_mult.value), 2.0)


if __name__ == "__main__":
    unittest.main()
