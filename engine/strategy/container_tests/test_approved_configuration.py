"""S4-23 (#328): the approved configuration inside the pinned Freqtrade. Standard-library unittest.

``engine.launcher.plan`` writes the files, Freqtrade loads them, and ``engine.launcher.check`` must
accept exactly the approved parameters and refuse everything Freqtrade itself would let through.
"""

from __future__ import annotations

import io
import json
import logging
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
<<<<<<< HEAD
from typing import Any
=======
>>>>>>> origin/main
from unittest import mock

from freqtrade.resolvers import StrategyResolver

from engine.launcher import check
<<<<<<< HEAD
from engine.launcher.plan import TIMEFRAMES, plan_of, render
=======
from engine.launcher.plan import plan_of, render
>>>>>>> origin/main

STRATEGIES = Path("/freqtrade/user_data/strategies")
BASE = json.loads(Path("/freqtrade/config/config.dry-run.json").read_text(encoding="utf-8"))
APPROVED = {
    "trend_ema_rsi": {"ema_fast": "11", "ema_slow": "49", "atr_mult": "2.5"},
    "range_mean_reversion": {"range_period": "51", "width_atr": "5.5", "atr_mult": "2"},
}


<<<<<<< HEAD
def verdict(
    strategy: str, params: dict[str, str], timeframe: str = "1h", loaded: str | None = None
) -> tuple[int, str]:
    """The exit code and the one line ``check`` prints for these approved parameters; ``loaded``:
    the strategy ends up on this candle size instead."""
=======
def verdict(strategy: str, params: dict[str, str]) -> tuple[int, str]:
    """The exit code and the one line ``check`` prints for these approved parameters."""
>>>>>>> origin/main
    found = {
        "strategy": strategy,
        "version": 1,
        "pairs": ["BTC/USDT"],
        "allocation": "0.4",
        "params": params,
<<<<<<< HEAD
        "timeframe": timeframe,
=======
>>>>>>> origin/main
    }
    with tempfile.TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()) as said:
        plan = plan_of({"configurations": [found], "invalid": 0}, STRATEGIES)
        render(plan, BASE, STRATEGIES, Path(tmp))
<<<<<<< HEAD
        load = StrategyResolver.load_strategy

        def other(config: dict[str, Any]) -> Any:
            strategy = load(config)
            strategy.timeframe = loaded or strategy.timeframe
            return strategy

        with mock.patch.object(StrategyResolver, "load_strategy", other):
            code = check.main([tmp])
=======
        code = check.main([tmp])
>>>>>>> origin/main
    return code, said.getvalue()


class ApprovedConfiguration(unittest.TestCase):
    def test_every_strategy_holds_exactly_its_approved_parameters(self) -> None:
        for strategy, params in APPROVED.items():
            with self.subTest(strategy):
                self.assertEqual(verdict(strategy, params), (0, ""))

<<<<<<< HEAD
    def test_each_approved_candle_size_reaches_the_strategy(self) -> None:
        good = APPROVED["trend_ema_rsi"]  # its own code says 5m
        for size in TIMEFRAMES:
            with self.subTest(size):
                self.assertEqual(verdict("trend_ema_rsi", good, size), (0, ""))
        code, said = verdict("trend_ema_rsi", good, "1h", loaded="5m")
        self.assertEqual((code, said), (1, "REFUSED: candle_size_differs\n"))

=======
>>>>>>> origin/main
    def test_what_freqtrade_would_let_through_is_refused(self) -> None:
        good = APPROVED["trend_ema_rsi"]
        cases = {
            "one left out: the default would run": ({"ema_fast": "11"}, "parameter_names_differ"),
            "an unknown one": (good | {"stop_distance": "0.02"}, "parameter_names_differ"),
            "more decimals than it holds": (good | {"atr_mult": "2.55"}, "parameter_value_differs"),
            "out of its range": (good | {"ema_fast": "41"}, "parameter_out_of_range"),
            "a fraction of a candle": (good | {"ema_fast": "11.5"}, "parameter_not_whole"),
        }
        for name, (params, reason) in cases.items():
            with self.subTest(name):
                code, said = verdict("trend_ema_rsi", params)
                self.assertEqual(code, 1)
                self.assertIn(f"REFUSED: {reason}", said)
                self.assertNotIn("2.5", said)

    def test_no_parameter_value_is_logged(self) -> None:
        with self.assertLogs(level=logging.INFO) as logs:
            logging.getLogger("other").info("the log is recording")
            verdict("trend_ema_rsi", APPROVED["trend_ema_rsi"])
        text = "\n".join(logs.output)
        self.assertNotIn("atr_mult", text)
        self.assertNotIn("Strategy Parameter", text)

    def test_the_strategy_reports_what_the_launcher_started(self) -> None:
        config = BASE | {"strategy": "NoSignalStrategy", "strategy_path": STRATEGIES}
        config["user_data_dir"] = Path("/freqtrade/user_data")
        strategy = StrategyResolver.load_strategy(config)
        with mock.patch.dict(os.environ, {"TRADEPLAT_CONFIG_STATUS": "cash: a reason"}):
            self.assertEqual(strategy.version(), "cash: a reason")
        with mock.patch.dict(os.environ):
            os.environ.pop("TRADEPLAT_CONFIG_STATUS", None)
            self.assertIsNone(strategy.version())


if __name__ == "__main__":
    unittest.main()
