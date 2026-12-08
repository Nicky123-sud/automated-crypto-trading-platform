"""The pinned Freqtrade's backtest export matches ``backtest.intents`` (S3-02, increment 1).

Runs the synthetic S3-01 backtest with Freqtrade's own export switched on, reads the file Freqtrade
writes (plain JSON, or the zip newer versions write), and parses it with
``backtest.intents.from_freqtrade``. So the field names the parser relies on are checked against
the pinned image on every CI run; nothing from this run is committed (A32).

Needs ``backtest/src`` on ``PYTHONPATH`` (the CI ``stack`` step mounts it read-only at
``/opt/backtest_src``).
"""

from __future__ import annotations

import json
import os
import unittest
import zipfile
from decimal import Decimal
from pathlib import Path
from unittest import mock

from backtest.intents import REQUIRED_FIELDS, from_freqtrade
from freqtrade.configuration import Configuration
from freqtrade.enums import RunMode
from freqtrade.optimize.backtesting import Backtesting

from engine.strategy.container_tests.test_base_in_freqtrade import STRATEGIES, BacktestTests


def _export_text(directory: Path) -> str:
    """The backtest result JSON Freqtrade wrote: a .json, or the result inside a .zip."""
    candidates = sorted(directory.glob("backtest-result-*"), key=lambda p: p.stat().st_mtime)
    candidates = [p for p in candidates if not p.name.endswith((".meta.json", "_config.json"))]
    if not candidates:
        raise AssertionError(f"no backtest export in {directory}: {sorted(os.listdir(directory))}")
    latest = candidates[-1]
    if latest.suffix == ".zip":
        with zipfile.ZipFile(latest) as archive:
            names = [n for n in archive.namelist() if n.endswith(".json")]
            main = [n for n in names if not n.endswith(("_config.json", ".meta.json"))]
            return archive.read(sorted(main, key=len)[0]).decode("utf-8")
    return latest.read_text(encoding="utf-8")


class ExportTests(unittest.TestCase):
    root: Path

    @classmethod
    def setUpClass(cls) -> None:
        BacktestTests.setUpClass.__func__(cls)  # type: ignore[attr-defined]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()  # type: ignore[attr-defined]

    def test_the_export_parses_into_one_intent_per_trade(self) -> None:
        results = self.root / "backtest_results"
        results.mkdir(exist_ok=True)
        args = {
            "config": [str(self.root / "config.json")],
            "strategy": "SignalWithStop",
            "strategy_path": str(STRATEGIES),
            "datadir": str(self.root / "data" / "binance"),
            "user_data_dir": str(self.root),
            "timerange": "20260101-20260103",
            "export": "trades",
            "exportdirectory": str(results),
            "exportfilename": str(results),
        }
        isolated = {k: v for k, v in os.environ.items() if not k.startswith("FREQTRADE__")}
        with mock.patch.dict(os.environ, isolated, clear=True):
            config = Configuration(args, RunMode.BACKTEST).get_config()
        backtesting = Backtesting(config)
        backtesting.start()
        trades = backtesting.all_bt_content["SignalWithStop"]["results"]
        self.assertGreater(len(trades), 0)

        text = _export_text(results)
        exported = json.loads(text)["strategy"]["SignalWithStop"]["trades"]
        for field in REQUIRED_FIELDS:
            with self.subTest(field=field):
                self.assertIn(field, exported[0], "the parser relies on this export field")

        intents = from_freqtrade(text, strategy="SignalWithStop")
        self.assertEqual(len(intents), len(trades))
        for intent, (_, row) in zip(
            intents, trades.sort_values("open_date").iterrows(), strict=True
        ):
            with self.subTest(trade=intent.id):
                self.assertEqual(intent.pair, row["pair"])
                self.assertIsInstance(intent.entry_price, Decimal)
                self.assertEqual(intent.exit_reason, row["exit_reason"])
                self.assertEqual(intent.exit_type == "stop", "stop_loss" in row["exit_reason"])


if __name__ == "__main__":
    unittest.main()
