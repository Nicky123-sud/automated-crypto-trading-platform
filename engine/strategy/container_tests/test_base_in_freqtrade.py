"""The strategy base inside the pinned Freqtrade 2026.11 image (S3-01). Standard-library unittest.

Two layers:
- callback tests call the base's callbacks directly with stand-in data provider and wallets, to
  cover every failure mode in the ticket;
- backtest tests run Freqtrade's real backtesting engine over two days of synthetic 5-minute
  candles (generated here, no market data, no account) and inspect the trades it produced.

Every candle opens at the previous close, so an entry's fill price equals its signal candle's
close, and the stop the base approved is known exactly: ``close * STOP_FRACTION``.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import textwrap
import unittest
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from freqtrade.configuration import Configuration
from freqtrade.enums import ExitType, RunMode
from freqtrade.optimize.backtesting import Backtesting
from freqtrade.persistence import LocalTrade
from pandas import DataFrame

from engine.strategy import base as base_module
from engine.strategy.base import EXIT_STOP_MISSING, TradeSignalStrategy
from engine.strategy.container_tests.strategies.fixture_strategies import (
    STOP_FRACTION,
    SignalWithStop,
)
from engine.strategy.guards import (
    FORBIDDEN_ATTRIBUTES,
    FORBIDDEN_FLAGS,
    FORBIDDEN_OVERRIDES,
    StrategyContractError,
)
from engine.strategy.risk_client import (
    BacktestRiskClient,
    RefuseAllRiskClient,
    RiskDecision,
)

STRATEGIES = Path(__file__).resolve().parent / "strategies"
# The repository's dry-run config, mounted read-only by compose. Its ccxt_config sends public
# market requests to data-api.binance.vision: api.binance.com answers HTTP 451 to CI runners.
DRY_RUN_CONFIG = Path("/freqtrade/config/config.dry-run.json")
RISK_CEILING = Decimal("0.005")  # the approved risk per trade (A3)
EQUITY = 1000.0  # dry_run_wallet of the synthetic backtests (no real account)
FEE = 0.001
START = datetime(2026, 1, 1, tzinfo=UTC)
CANDLES = 2 * 24 * 12  # two days of 5-minute candles
# Freqtrade's backtester switches exchange-side stops off by mutating the strategy's order_types
# dict in place (it is shared with the class), so the declared value is read before any backtest.
DECLARED_ORDER_TYPES = dict(TradeSignalStrategy.order_types)


# Stand-ins for Freqtrade's data provider and wallets ---------------------------------------------


def signal_frame(close: float = 100.0, stop: float | None = 98.0, enter: int = 1) -> DataFrame:
    row: dict[str, Any] = {"close": close, "enter_long": enter}
    if stop is not None:
        row["stop_price"] = stop
    return DataFrame([row])


def strategy(
    runmode: RunMode = RunMode.BACKTEST, frame: DataFrame | None = None, equity: float = EQUITY
) -> SignalWithStop:
    instance = SignalWithStop({"stake_currency": "USDT", "dry_run": True})
    instance.dp = SimpleNamespace(  # type: ignore[assignment]
        runmode=runmode,
        get_analyzed_dataframe=lambda pair, timeframe: (
            signal_frame() if frame is None else frame,
            None,
        ),
    )
    instance.wallets = SimpleNamespace(get_total_stake_amount=lambda: equity)  # type: ignore[assignment]
    return instance


def stake(instance: TradeSignalStrategy, rate: float = 100.0, max_stake: float = 1e9) -> float:
    return instance.custom_stake_amount(
        "BTC/USDT", START, rate, 100.0, 5.0, max_stake, 1.0, None, "long"
    )


def confirm(instance: TradeSignalStrategy, amount: float, rate: float = 100.0) -> bool:
    return instance.confirm_trade_entry(
        "BTC/USDT", "limit", amount, rate, "GTC", START, None, "long"
    )


# Set on the instance on first use, so not on the class.
INSTANCE_STATE = (
    "_selected_client",
    "_approved_stops",
    "_approval_ids",
    "_fills_reported",
    "_orders_reported",
    "_orders_waiting",
    "_signal_answers",
    "_signals_known",
    "_signals_waiting",
    "_signals_failed",
    "_signals_late",
    "_signals_at_exit",
    "_unused_waiting",
)


class RaisingClient:
    def size(self, request: object) -> RiskDecision:
        raise RuntimeError("risk service down")

    def approve(self, request: object) -> RiskDecision:
        raise RuntimeError("risk service down")


class ReturnsClient:
    def __init__(self, value: object) -> None:
        self.value = value

    def size(self, request: object) -> Any:
        return self.value

    def approve(self, request: object) -> Any:
        return self.value


def with_client(client: object) -> mock._patch[Any]:
    return mock.patch.object(TradeSignalStrategy, "_select_risk_client", lambda self: client)


# Contract and guards against the real base --------------------------------------------------------


class ContractTests(unittest.TestCase):
    def test_a_boolean_is_not_a_number(self) -> None:
        with self.assertRaises(base_module.MoneyError):
            base_module._dec(True, "rate")

    def test_class_attributes(self) -> None:
        self.assertIs(TradeSignalStrategy.can_short, False)
        self.assertIs(TradeSignalStrategy.position_adjustment_enable, False)
        self.assertIs(TradeSignalStrategy.use_custom_stoploss, True)
        self.assertEqual(TradeSignalStrategy.stoploss, -0.10)
        self.assertIs(DECLARED_ORDER_TYPES["stoploss_on_exchange"], True)

    def test_every_forbidden_override_fails_at_import(self) -> None:
        for name in FORBIDDEN_OVERRIDES:
            source = textwrap.dedent(
                f"""
                from engine.strategy.base import TradeSignalStrategy
                class Bad(TradeSignalStrategy):
                    timeframe = "5m"
                    def {name}(self, *args, **kwargs):
                        return True
                """
            )
            with self.subTest(name=name), self.assertRaisesRegex(StrategyContractError, name):
                exec(compile(source, f"<bad_{name}>", "exec"), {})  # noqa: S102 - test input

    def test_every_forbidden_flag_fails_at_import(self) -> None:
        for flag, allowed in FORBIDDEN_FLAGS.items():
            source = textwrap.dedent(
                f"""
                from engine.strategy.base import TradeSignalStrategy
                class Bad(TradeSignalStrategy):
                    timeframe = "5m"
                    {flag} = {not allowed}
                """
            )
            with self.subTest(flag=flag), self.assertRaisesRegex(StrategyContractError, flag):
                exec(compile(source, f"<bad_{flag}>", "exec"), {})  # noqa: S102 - test input

    def test_every_forbidden_order_setting_fails_at_import(self) -> None:
        # TD-04: a strategy that re-defines its order settings cannot even be imported.
        for name in FORBIDDEN_ATTRIBUTES:
            source = textwrap.dedent(
                f"""
                from engine.strategy.base import TradeSignalStrategy
                class Bad(TradeSignalStrategy):
                    timeframe = "5m"
                    {name} = {{}}
                """
            )
            with self.subTest(name=name), self.assertRaisesRegex(StrategyContractError, name):
                exec(compile(source, f"<bad_{name}>", "exec"), {})  # noqa: S102 - test input

    def test_an_order_setting_from_a_mixin_after_the_base_fails_at_import(self) -> None:
        # TD-04 review (8 Dec 2026): the mixin is after the base in the MRO, and the base leaves
        # unfilledtimeout (and the exit callbacks) to Freqtrade, so its value would be read.
        for name, body in (
            ("unfilledtimeout", 'unfilledtimeout = {"entry": 1, "exit": 1, "unit": "minutes"}'),
            ("order_time_in_force", 'order_time_in_force = {"entry": "IOC", "exit": "IOC"}'),
            ("confirm_trade_exit", "def confirm_trade_exit(self, *a, **k):\n    return False"),
        ):
            source = (
                "from engine.strategy.base import TradeSignalStrategy\n"
                "class Mixin:\n" + textwrap.indent(body, "    ") + "\n"
                "class Bad(TradeSignalStrategy, Mixin):\n"
                '    timeframe = "5m"\n'
            )
            with self.subTest(name=name), self.assertRaisesRegex(StrategyContractError, name):
                exec(compile(source, f"<mixin_{name}>", "exec"), {})  # noqa: S102 - test input

    def test_a_strategy_that_vetoes_exits_cannot_be_imported(self) -> None:
        source = textwrap.dedent(
            """
            from engine.strategy.base import TradeSignalStrategy
            class VetoExits(TradeSignalStrategy):
                timeframe = "5m"
                def confirm_trade_exit(self, *args, **kwargs):
                    return False
            """
        )
        with self.assertRaisesRegex(StrategyContractError, "confirm_trade_exit"):
            exec(compile(source, "<veto_exits>", "exec"), {})  # noqa: S102 - test input

    def test_the_forbidden_names_exist_on_the_base(self) -> None:
        # A typo in the guard's list would silently protect nothing.
        for name in FORBIDDEN_OVERRIDES:
            if name in INSTANCE_STATE:
                continue  # instance state, created on first use
            with self.subTest(name=name):
                self.assertTrue(hasattr(TradeSignalStrategy, name), name)

    def test_no_signal_strategy_is_on_the_base(self) -> None:
        source = Path("/freqtrade/user_data/strategies/no_signal_strategy.py")
        namespace: dict[str, Any] = {}
        exec(compile(source.read_text(), str(source), "exec"), namespace)  # noqa: S102
        self.assertTrue(issubclass(namespace["NoSignalStrategy"], TradeSignalStrategy))


# Callbacks: every failure mode -----------------------------------------------------------------


class ClientSelectionTests(unittest.TestCase):
    def test_backtest_and_hyperopt_size_at_the_ceiling(self) -> None:
        for mode in (RunMode.BACKTEST, RunMode.HYPEROPT):
            with self.subTest(mode=mode):
                self.assertIsInstance(strategy(mode)._risk_client(), BacktestRiskClient)

    def test_every_other_mode_refuses_all(self) -> None:
        for mode in (RunMode.DRY_RUN, RunMode.LIVE, RunMode.PLOT, RunMode.OTHER):
            with self.subTest(mode=mode):
                self.assertIsInstance(strategy(mode)._risk_client(), RefuseAllRiskClient)

    def test_an_unreadable_risk_config_refuses_all(self) -> None:
        with mock.patch.dict(os.environ, {base_module.RISK_CONFIG_ENV: "/nonexistent.toml"}):
            self.assertIsInstance(strategy()._risk_client(), RefuseAllRiskClient)

    def test_dry_run_with_a_signal_places_no_entry(self) -> None:
        instance = strategy(RunMode.DRY_RUN)
        self.assertEqual(stake(instance), 0.0)
        self.assertIs(confirm(instance, 0.01), False)


class SizingAndApprovalTests(unittest.TestCase):
    def test_an_approved_entry_risks_at_most_the_ceiling(self) -> None:
        instance = strategy()
        amount = stake(instance) / 100.0
        self.assertGreater(amount, 0)
        risk = amount * (100.0 - 98.0) + FEE * amount * (100.0 + 98.0)
        self.assertLessEqual(risk, EQUITY * float(RISK_CEILING))
        self.assertIs(confirm(instance, amount), True)

    def test_approval_refuses_more_than_was_sized(self) -> None:
        instance = strategy()
        amount = stake(instance) / 100.0
        self.assertIs(confirm(instance, amount * 1.01), False)

    def test_confirm_without_a_sized_stop_is_refused(self) -> None:
        self.assertIs(confirm(strategy(), 0.01), False)

    def test_a_stake_above_max_stake_is_refused(self) -> None:
        self.assertEqual(stake(strategy(), max_stake=1.0), 0.0)

    def test_short_side_is_refused(self) -> None:
        instance = strategy()
        self.assertEqual(
            instance.custom_stake_amount(
                "BTC/USDT", START, 100.0, 100.0, 5.0, 1e9, 1.0, None, "short"
            ),
            0.0,
        )

    def test_unapproved_pair_is_refused(self) -> None:
        instance = strategy()
        result = instance.custom_stake_amount(
            "DOGE/USDT", START, 100.0, 100.0, 5.0, 1e9, 1.0, None, "long"
        )
        self.assertEqual(result, 0.0)

    def test_bad_stops_are_refused(self) -> None:
        frames = {
            "missing": signal_frame(stop=None),
            "nan": signal_frame(stop=math.nan),
            "zero": signal_frame(stop=0.0),
            "negative": signal_frame(stop=-1.0),
            "at entry": signal_frame(stop=100.0),
            "above entry": signal_frame(stop=101.0),
            "no signal on the last candle": signal_frame(enter=0),
            "empty frame": DataFrame(),
        }
        for label, frame in frames.items():
            with self.subTest(stop=label):
                self.assertEqual(stake(strategy(frame=frame)), 0.0)


class RiskClientFailureTests(unittest.TestCase):
    def test_a_raising_client_means_no_entry(self) -> None:
        with with_client(RaisingClient()):
            instance = strategy()
            self.assertEqual(stake(instance), 0.0)
            instance._pending_stops()["BTC/USDT"] = Decimal(98)
            self.assertIs(confirm(instance, 0.01), False)

    def test_anything_but_an_approved_decision_means_no_entry(self) -> None:
        malformed = [
            None,
            True,
            1,
            {"approved": True, "quantity": Decimal(1), "reason": "x"},
            RiskDecision(False, Decimal(1), "refused"),
            RiskDecision(1, Decimal(1), "truthy"),  # type: ignore[arg-type]
            SimpleNamespace(approved=True, quantity=Decimal(1), reason="lookalike"),
        ]
        for value in malformed:
            with self.subTest(value=repr(value)), with_client(ReturnsClient(value)):
                instance = strategy()
                self.assertEqual(stake(instance), 0.0)
                instance._pending_stops()["BTC/USDT"] = Decimal(98)
                self.assertIs(confirm(instance, 0.01), False)

    def test_broken_wallets_mean_no_entry(self) -> None:
        instance = strategy()
        instance.wallets = None  # type: ignore[assignment]
        self.assertEqual(stake(instance), 0.0)


class StopTests(unittest.TestCase):
    def trade(self, stored: str | None = None) -> Any:
        data: dict[str, str] = {} if stored is None else {"stop_price": stored}
        return SimpleNamespace(
            entry_side="buy",
            get_custom_data=data.get,
            set_custom_data=data.__setitem__,
            data=data,
        )

    def test_the_approved_stop_is_stored_on_fill_and_enforced(self) -> None:
        instance = strategy()
        amount = stake(instance) / 100.0
        self.assertIs(confirm(instance, amount), True)
        trade = self.trade()
        instance.order_filled("BTC/USDT", trade, SimpleNamespace(ft_order_side="buy"), START)
        self.assertEqual(Decimal(trade.data["stop_price"]), Decimal(98))
        stop = instance.custom_stoploss("BTC/USDT", trade, START, 100.0, 0.0, False)
        # Freqtrade 2026.11 takes the stop as a positive distance from the current rate.
        self.assertAlmostEqual(stop, 0.02, places=6)  # 98 is 2% below 100

    def test_a_price_already_below_the_stop_closes_the_trade_at_once(self) -> None:
        """TD-44, through Freqtrade's own stop code: the entry filled at 100 with a stop at 98, and
        the first price seen afterwards is already below it."""
        for rate in (98.0, 97.95, 91.0):
            with self.subTest(rate=rate):
                instance = strategy()
                instance.config.update(dry_run=True)
                instance._ft_stop_uses_after_fill = True  # as Freqtrade's resolver sets it
                trade = LocalTrade(
                    pair="BTC/USDT",
                    stake_amount=100.0,
                    amount=1.0,
                    open_rate=100.0,
                    open_date=START,
                    fee_open=0.001,
                    fee_close=0.001,
                    is_open=True,
                    price_precision=0.01,
                    precision_mode_price=4,
                )
                with mock.patch.object(LocalTrade, "get_custom_data", lambda _s, key: "98"):
                    profit = trade.calc_profit_ratio(rate)
                    instance.ft_stoploss_adjust(rate, trade, START, profit, 0, after_fill=True)
                    self.assertEqual(trade.stop_loss, rate)
                    found = instance.ft_stoploss_reached(rate, trade, START, profit, 0)
                self.assertEqual(found.exit_type, ExitType.STOP_LOSS)
        self.assertEqual(instance.order_types["stoploss"], "market")

    def test_an_exit_fill_does_not_store_a_stop(self) -> None:
        instance = strategy()
        instance._pending_stops()["BTC/USDT"] = Decimal(98)
        trade = self.trade()
        instance.order_filled("BTC/USDT", trade, SimpleNamespace(ft_order_side="sell"), START)
        self.assertEqual(trade.data, {})

    def test_without_a_stored_stop_the_backstop_applies(self) -> None:
        stop = strategy().custom_stoploss("BTC/USDT", self.trade(), START, 100.0, 0.0, False)
        self.assertEqual(stop, -0.10)

    def test_an_unreadable_stop_falls_back_to_the_backstop(self) -> None:
        trade = self.trade("not-a-number")
        stop = strategy().custom_stoploss("BTC/USDT", trade, START, 100.0, 0.0, False)
        self.assertEqual(stop, -0.10)

    def test_a_failing_fill_hook_does_not_raise(self) -> None:
        instance = strategy()
        instance.order_filled("BTC/USDT", None, None, START)  # type: ignore[arg-type]

    # #122: a trade whose approved stop is missing or unreadable is closed, never left on the
    # backstop alone; nothing in this path blocks an exit.

    def exit_for(self, trade: Any) -> object:
        return strategy().custom_exit("BTC/USDT", trade, START, 100.0, 0.0)

    def test_a_valid_stored_stop_does_not_exit(self) -> None:
        self.assertIsNone(self.exit_for(self.trade("98")))

    def test_a_missing_stop_exits(self) -> None:
        self.assertEqual(self.exit_for(self.trade()), EXIT_STOP_MISSING)

    def test_an_unreadable_stop_exits(self) -> None:
        for stored in ("not-a-number", "NaN", "Infinity", "", "0", "-5"):
            with self.subTest(stored=stored):
                self.assertEqual(self.exit_for(self.trade(stored)), EXIT_STOP_MISSING)

    def test_an_error_while_reading_the_stop_exits(self) -> None:
        def broken(key: str) -> str:
            raise RuntimeError("custom data unavailable")

        trade = SimpleNamespace(entry_side="buy", get_custom_data=broken)
        self.assertEqual(self.exit_for(trade), EXIT_STOP_MISSING)

    def test_a_non_positive_stop_never_widens_beyond_the_backstop(self) -> None:
        for stored in ("0", "-5"):
            with self.subTest(stored=stored):
                trade = self.trade(stored)
                stop = strategy().custom_stoploss("BTC/USDT", trade, START, 100.0, 0.0, False)
                self.assertEqual(stop, -0.10)

    def test_a_broken_trade_object_still_exits(self) -> None:
        self.assertEqual(self.exit_for(None), EXIT_STOP_MISSING)

    def test_an_error_in_the_stop_check_still_exits(self) -> None:
        # Fails toward exiting: even if the stored-stop check itself raises.
        with mock.patch.object(TradeSignalStrategy, "_stored_stop", side_effect=RuntimeError):
            self.assertEqual(self.exit_for(self.trade("98")), EXIT_STOP_MISSING)

    def test_an_error_applying_the_stop_falls_back_to_the_backstop(self) -> None:
        with mock.patch.object(base_module, "stoploss_from_absolute", side_effect=RuntimeError):
            stop = strategy().custom_stoploss(
                "BTC/USDT", self.trade("98"), START, 100.0, 0.0, False
            )
        self.assertEqual(stop, -0.10)

    def test_the_exit_flags_are_fixed_on_the_base(self) -> None:
        # Freqtrade calls custom_exit only while use_exit_signal is true; exit_profit_only would
        # hold back a losing exit signal without calling custom_exit.
        self.assertIs(TradeSignalStrategy.use_exit_signal, True)
        self.assertIs(TradeSignalStrategy.exit_profit_only, False)
        self.assertIs(strategy().use_exit_signal, True)


# Real backtests on synthetic candles --------------------------------------------------------------


def synthetic_candles() -> list[list[float]]:
    """Two days of 5-minute candles: a slow wave with sharp dips, each opening at the last close."""
    rows: list[list[float]] = []
    close = 100.0
    for i in range(CANDLES):
        opened = close
        dip = -3.5 if i % 96 == 50 else 0.0  # a dip below a 2% stop twice a day
        close = round(100.0 + 4.0 * math.sin(i / 40.0) + dip, 4)
        high = max(opened, close) * 1.001
        low = min(opened, close) * 0.999
        ts = int((START + timedelta(minutes=5 * i)).timestamp() * 1000)
        rows.append([ts, opened, high, low, close, 10.0])
    return rows


class BacktestTests(unittest.TestCase):
    tmp: tempfile.TemporaryDirectory[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        data = root / "data" / "binance"
        data.mkdir(parents=True)
        (data / "BTC_USDT-5m.json").write_text(json.dumps(synthetic_candles()))
        config = {
            "dry_run": True,
            "dry_run_wallet": EQUITY,
            "trading_mode": "spot",
            "stake_currency": "USDT",
            "stake_amount": "unlimited",
            "max_open_trades": 1,
            "timeframe": "5m",
            "fee": FEE,
            "force_entry_enable": False,
            "position_adjustment_enable": False,
            "dataformat_ohlcv": "json",
            "entry_pricing": {"price_side": "same", "use_order_book": False},
            "exit_pricing": {"price_side": "same", "use_order_book": False},
            "exchange": {
                "name": "binance",
                "key": "",
                "secret": "",
                "ccxt_config": json.loads(DRY_RUN_CONFIG.read_text())["exchange"]["ccxt_config"],
                "pair_whitelist": ["BTC/USDT"],
                "pair_blacklist": [],
            },
            "pairlists": [{"method": "StaticPairList"}],
        }
        (root / "config.json").write_text(json.dumps(config))
        cls.root = root

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def backtest(self, strategy_name: str) -> DataFrame:
        args = {
            "config": [str(self.root / "config.json")],
            "strategy": strategy_name,
            "strategy_path": str(STRATEGIES),
            "datadir": str(self.root / "data" / "binance"),
            "user_data_dir": str(self.root),
            "timerange": "20260101-20260103",
            "export": "none",
        }
        # The compose service sets FREQTRADE__* variables for the dry-run bot; Freqtrade would
        # merge them into this config too, so the backtest builds its config without them.
        isolated = {k: v for k, v in os.environ.items() if not k.startswith("FREQTRADE__")}
        with mock.patch.dict(os.environ, isolated, clear=True):
            config = Configuration(args, RunMode.BACKTEST).get_config()
        backtesting = Backtesting(config)
        backtesting.start()
        trades: DataFrame = backtesting.all_bt_content[strategy_name]["results"]
        return trades

    def test_approved_entries_risk_at_most_the_ceiling_at_their_stop(self) -> None:
        trades = self.backtest("SignalWithStop")
        self.assertGreater(len(trades), 0, "a valid signal with a valid stop must trade")
        equity = EQUITY
        for trade in trades.sort_values("open_date").itertuples():
            stop = trade.open_rate * STOP_FRACTION
            risk = (
                trade.amount * (trade.open_rate - stop)
                + trade.fee_open * trade.amount * trade.open_rate
                + trade.fee_close * trade.amount * stop
            )
            with self.subTest(open_date=str(trade.open_date)):
                self.assertLessEqual(risk, equity * float(RISK_CEILING) * (1 + 1e-9))
            equity += trade.profit_abs
        # #122: a stored, valid stop never triggers the stop-missing exit.
        self.assertFalse((trades.exit_reason == EXIT_STOP_MISSING).any())
        stops = trades[trades.exit_reason.str.contains("stop_loss")]
        self.assertGreater(len(stops), 0, "the synthetic dips must reach some stops")
        for trade in stops.itertuples():
            with self.subTest(stop_exit=str(trade.open_date)):
                # The approved 2% stop fired, not the 10% backstop.
                self.assertGreater(trade.close_rate, trade.open_rate * 0.95)

    def test_entries_without_a_valid_stop_are_never_placed(self) -> None:
        for name in ("SignalWithoutStop", "SignalStopAboveEntry", "SignalStopNaN"):
            with self.subTest(strategy=name):
                self.assertEqual(len(self.backtest(name)), 0)

    def test_a_raising_risk_client_yields_zero_trades(self) -> None:
        with with_client(RaisingClient()):
            self.assertEqual(len(self.backtest("SignalWithStop")), 0)

    def test_a_refusing_risk_client_yields_zero_trades(self) -> None:
        with with_client(RefuseAllRiskClient()):
            self.assertEqual(len(self.backtest("SignalWithStop")), 0)

    def assert_every_trade_exits_at_once(self, trades: DataFrame) -> None:
        self.assertGreater(len(trades), 0, "the approved entries must still happen")
        for trade in trades.itertuples():
            with self.subTest(open_date=str(trade.open_date)):
                self.assertEqual(trade.exit_reason, EXIT_STOP_MISSING)
                # The next candle at the latest, far inside the -10% backstop.
                self.assertLessEqual(trade.close_date - trade.open_date, timedelta(minutes=5))
                self.assertGreater(trade.close_rate, trade.open_rate * 0.95)

    def test_a_trade_whose_stop_was_not_stored_exits_at_once(self) -> None:
        # Simulates order_filled failing to store the stop, or a restart between approval and fill.
        with mock.patch("freqtrade.persistence.LocalTrade.set_custom_data", lambda *a, **k: None):
            self.assert_every_trade_exits_at_once(self.backtest("SignalWithStop"))

    def test_a_trade_whose_stored_stop_is_unreadable_exits_at_once(self) -> None:
        original = LocalTrade.set_custom_data

        def garble(self: Any, key: str, value: Any) -> None:
            original(self, key, "not-a-number" if key == "stop_price" else value)

        with mock.patch.object(LocalTrade, "set_custom_data", garble):
            self.assert_every_trade_exits_at_once(self.backtest("SignalWithStop"))


if __name__ == "__main__":
    unittest.main()
