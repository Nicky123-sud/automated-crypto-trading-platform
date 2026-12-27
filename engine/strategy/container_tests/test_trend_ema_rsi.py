"""The EMA/RSI trend candidate inside the pinned Freqtrade (S3-06, FR-10).

Runs in the image (pandas and Freqtrade's parameter classes come from it), like the other
container tests. Synthetic candles only; nothing from a real run is committed (A32).

- entries only on closed candles after the fast EMA has crossed above the slow EMA, with the RSI
  in its band, and never during the warm-up;
- no profit target: it leaves on the cross back or at its stop (S3-16);
- a positive stop below the close on every signal row, and no stop anywhere else;
- look-ahead: computing on a prefix of the candles gives exactly the signals of the full run;
- at most three tuned parameters, defaults only in the file; a Freqtrade parameter file (what the
  walk-forward writes) changes them.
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

from trend_ema_rsi import TrendEmaRsi  # noqa: E402 - the strategy folder is added just above

START = datetime(2026, 1, 1, tzinfo=UTC)
STARTUP = TrendEmaRsi.startup_candle_count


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


def wave(count: int) -> list[float]:
    """A slow fall, then a rise with small wiggles: one clear cross up, later a cross back."""
    out = []
    for i in range(count):
        trend = -0.02 * i if i < 600 else -12 + 0.03 * (i - 600)
        if i > 1100:
            trend = 3 - 0.04 * (i - 1100)
        out.append(1000 + trend + 0.6 * math.sin(i / 3))
    return out


def strategy(**params: object) -> TrendEmaRsi:
    instance = TrendEmaRsi({"runmode": RunMode.BACKTEST, "dry_run": True})
    for name, value in params.items():
        getattr(instance, name).value = value
    return instance


def signals(instance: TrendEmaRsi, df: DataFrame) -> DataFrame:
    meta = {"pair": "BTC/USDT"}
    out = instance.populate_indicators(df.copy(), meta)
    out = instance.populate_entry_trend(out, meta)
    return instance.populate_exit_trend(out, meta)


class TrendEmaRsiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.df = frame(wave(1500))
        self.out = signals(strategy(), self.df)

    def test_there_are_entries_and_exits_to_check(self) -> None:
        self.assertGreater(int(self.out["enter_long"].sum()), 0)
        self.assertGreater(int(self.out["exit_long"].sum()), 0)

    def test_no_signal_during_the_warmup(self) -> None:
        self.assertEqual(int(self.out["enter_long"].iloc[:STARTUP].sum()), 0)

    def test_entries_only_on_closed_candles_after_the_cross_with_rsi_in_band(self) -> None:
        entries = self.out[self.out["enter_long"] == 1]
        self.assertTrue((entries["ema_fast"] > entries["ema_slow"]).all())
        self.assertTrue(entries["rsi"].between(50, 70).all())
        below = self.out["ema_fast"] <= self.out["ema_slow"]
        crossed = self.out.index[(~below) & below.shift(1, fill_value=False)]
        crossed = [i for i in crossed if i >= STARTUP]
        self.assertTrue(crossed, "the series must cross up after the warm-up")
        self.assertGreaterEqual(entries.index.min(), crossed[0])

    def test_every_signal_has_a_positive_stop_below_its_close(self) -> None:
        entries = self.out[self.out["enter_long"] == 1]
        self.assertFalse(entries["stop_price"].isna().any())
        self.assertTrue((entries["stop_price"] > 0).all())
        self.assertTrue((entries["stop_price"] < entries["close"]).all())
        expected = entries["close"] - 2.0 * entries["atr"]
        self.assertTrue(((entries["stop_price"] - expected).abs() < 1e-9).all())

    def test_no_stop_on_rows_without_a_signal(self) -> None:
        quiet = self.out[self.out["enter_long"] == 0]
        self.assertTrue(quiet["stop_price"].isna().all())

    def test_a_stop_that_would_not_be_positive_means_no_signal(self) -> None:
        out = signals(strategy(atr_mult=4.0), frame([w / 400 for w in wave(1500)]))
        entries = out[out["enter_long"] == 1]
        self.assertTrue((entries["stop_price"] > 0).all())

    def test_a_fast_ema_not_faster_than_the_slow_one_never_signals(self) -> None:
        out = signals(strategy(ema_fast=40, ema_slow=30), self.df)
        self.assertEqual(int(out["enter_long"].sum()), 0)

    def test_appending_future_candles_does_not_change_past_signals(self) -> None:
        columns = ["enter_long", "exit_long", "stop_price", "ema_fast", "ema_slow", "rsi", "atr"]
        for cut in (STARTUP + 50, 700, 1000, 1250):
            short = signals(strategy(), self.df.iloc[:cut].copy())
            full = self.out.iloc[:cut]
            for column in columns:
                left, right = (
                    short[column].reset_index(drop=True),
                    full[column].reset_index(drop=True),
                )
                same = (left == right) | (left.isna() & right.isna())
                self.assertTrue(same.all(), f"{column} changed before candle {cut}")

    def test_at_most_three_tuned_parameters_with_their_defaults(self) -> None:
        tuned = {
            name: value
            for name, value in vars(TrendEmaRsi).items()
            if isinstance(value, BaseParameter)
        }
        self.assertEqual(set(tuned), {"ema_fast", "ema_slow", "atr_mult"})
        self.assertLessEqual(len(tuned), 3)
        self.assertEqual(TrendEmaRsi.ema_fast.value, 12)
        self.assertEqual(TrendEmaRsi.ema_slow.value, 50)
        self.assertEqual(float(TrendEmaRsi.atr_mult.value), 2.0)

    def test_no_profit_target_so_the_exit_does_not_depend_on_the_candle_size(self) -> None:
        self.assertEqual(TrendEmaRsi.minimal_roi, {"0": 100})

    def test_long_only_and_no_position_adjustment(self) -> None:
        self.assertFalse(TrendEmaRsi.can_short)
        self.assertFalse(TrendEmaRsi.position_adjustment_enable)
        self.assertNotIn("enter_short", self.out.columns)


class ParameterFileTests(unittest.TestCase):
    """The walk-forward hands each variant to Freqtrade as a parameter file next to the strategy."""

    def test_a_parameter_file_sets_the_tuned_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "trend_ema_rsi.py").write_bytes(
                (STRATEGY_DIR / "trend_ema_rsi.py").read_bytes()
            )
            (folder / "trend_ema_rsi.json").write_text(
                json.dumps(
                    {
                        "strategy_name": "TrendEmaRsi",
                        "params": {"buy": {"ema_fast": 9, "ema_slow": 60, "atr_mult": 3.5}},
                    }
                )
            )
            config = {
                "strategy": "TrendEmaRsi",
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
                loaded.ft_bot_start()  # as a backtest does: this applies the parameter file
        self.assertEqual(loaded.ema_fast.value, 9)
        self.assertEqual(loaded.ema_slow.value, 60)
        self.assertEqual(float(loaded.atr_mult.value), 3.5)


if __name__ == "__main__":
    unittest.main()
