"""S4-09 / TD-21 inside the pinned Freqtrade image: the base asks a (mocked) risk service in
dry-run, takes the stake from the approval, and re-checks the halt before every entry.

The risk service is a small HTTP server on 127.0.0.1 in this test process; it checks each
request's TD-17 signature with the same formula and answers from a script, each answer signed as
the service signs it (F1, ``X-Risk-Response-Signature``). No exchange and no real service is
involved. Run with the other container tests (TESTING_STRATEGY).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import threading
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

from freqtrade.enums import RunMode
from freqtrade.persistence import KeyValueStore, Order, Trade, enable_database_use, init_db
from pandas import DataFrame, Timestamp

from engine.strategy import base as base_module
from engine.strategy.container_tests.strategies.fixture_strategies import SignalWithStop
from engine.strategy.risk_client import RefuseAllRiskClient
from engine.strategy.risk_http import HttpRiskClient

KEY = "s" * 40
ACCOUNT = str(uuid.uuid4())
APPROVAL_ID = str(uuid.uuid4())
CLIENT_ID = "x-approval-0001"
START = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


class Service(BaseHTTPRequestHandler):
    """Scripted answers per path; every request is recorded with its signature check."""

    answers: ClassVar[dict[str, tuple[int, dict[str, Any]]]] = {}
    seen: ClassVar[list[tuple[str, bool, dict[str, Any]]]] = []
    sign_answers: ClassVar[bool] = True

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        stamp = self.headers.get("X-Risk-Timestamp", "")
        message = f"POST\n{self.path}\n{stamp}\n".encode() + body
        good = hmac.compare_digest(
            hmac.new(KEY.encode(), message, hashlib.sha256).hexdigest(),
            self.headers.get("X-Risk-Signature", ""),
        )
        Service.seen.append((self.path, good, json.loads(body)))
        status, answer = Service.answers[self.path] if good else (401, {"halted": True})
        sent = json.loads(body)
        if self.path == "/v1/halt-check" and "request_id" in sent:
            answer = {**answer, "request_id": sent["request_id"]}  # TD-36: the service echoes it
        raw = json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        if Service.sign_answers:  # F1: "RESPONSE", path, request signature, body; "\n" between
            request_sig = self.headers.get("X-Risk-Signature", "")
            message = b"\n".join((b"RESPONSE", self.path.encode(), request_sig.encode(), raw))
            signature = hmac.new(KEY.encode(), message, hashlib.sha256).hexdigest()
            self.send_header("X-Risk-Response-Signature", signature)
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_: object) -> None:
        return None


APPROVE = (
    200,
    {
        "contract_version": "v1",
        "decision": "approve",
        "reasons": [],
        "quantity": "0.5",
        "client_order_id": CLIENT_ID,
        "risk_amount": "1",
        "entry_price": "100.00000000",
        "approval_id": APPROVAL_ID,
    },
)
CLEAR = (200, {"halted": False, "reasons": []})


def frame() -> DataFrame:
    return DataFrame([{"close": 100.0, "enter_long": 1, "stop_price": 98.0}])


class RiskServiceTests(unittest.TestCase):
    server: ClassVar[ThreadingHTTPServer]

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()

    def setUp(self) -> None:
        heard = (200, {"recorded": True, "result": "recorded"})
        Service.answers = {
            "/v1/approvals": APPROVE,
            "/v1/halt-check": CLEAR,
            "/v1/practice/heartbeat": heard,
            "/v1/practice/unused-approvals": heard,
        }
        Service.seen = []
        Service.sign_answers = True
        enable_database_use()  # the backtest tests switch it off for the whole process
        init_db("sqlite://")  # the bot's own database, where an approval is kept (TD-42)
        port = self.server.server_address[1]
        self.env = mock.patch.dict(
            os.environ,
            {
                base_module.RISK_URL_ENV: f"http://127.0.0.1:{port}",
                base_module.RISK_KEY_ENV: KEY,
                base_module.ACCOUNT_ENV: ACCOUNT,
                base_module.CONFIG_VERSION_ENV: "v1.0.0",
            },
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def strategy(self, runmode: RunMode = RunMode.DRY_RUN) -> SignalWithStop:
        instance = SignalWithStop({"stake_currency": "USDT", "dry_run": True})
        instance.dp = SimpleNamespace(  # type: ignore[assignment]
            runmode=runmode,
            get_analyzed_dataframe=lambda pair, timeframe: (frame(), None),
            current_whitelist=list,  # no signal to record, except in the S4-26 tests
        )
        instance._fills_reported = True  # as after a first loop with nothing left to report
        instance.wallets = SimpleNamespace(get_total_stake_amount=lambda: 1000.0)  # type: ignore[assignment]
        return instance

    def stake(self, instance: SignalWithStop) -> float:
        return instance.custom_stake_amount(
            "BTC/USDT", START, 100.0, 100.0, 5.0, 1e9, 1.0, None, "long"
        )

    def confirm(self, instance: SignalWithStop, amount: float, rate: float = 100.0) -> bool:
        return instance.confirm_trade_entry(
            "BTC/USDT", "limit", amount, rate, "GTC", START, None, "long"
        )

    def test_dry_run_uses_the_risk_service_and_the_stake_is_the_approved_quantity(self) -> None:
        instance = self.strategy()
        self.assertIsInstance(instance._risk_client(), HttpRiskClient)
        stake = self.stake(instance)
        expected = Decimal("0.5") * Decimal(100) * base_module.STAKE_MARGIN
        self.assertEqual(Decimal(str(stake)), expected)
        sent = Service.seen[0][2]
        self.assertEqual(
            (sent["account_id"], sent["strategy"], sent["symbol"], sent["entry_price"]),
            (ACCOUNT, "signal_with_stop", "BTC/USDT", "100.00000000"),
        )
        self.assertTrue(all(good for _, good, _ in Service.seen))

    def test_an_approved_entry_is_confirmed_after_a_clear_halt_and_traced_on_the_trade(
        self,
    ) -> None:
        instance = self.strategy()
        stake = self.stake(instance)
        self.assertIs(self.confirm(instance, stake / 100.0), True)
        self.assertEqual([p for p, _, _ in Service.seen], ["/v1/approvals", "/v1/halt-check"])
        data: dict[str, Any] = {}
        trade = SimpleNamespace(
            entry_side="buy", get_custom_data=data.get, set_custom_data=data.__setitem__
        )
        instance.order_filled("BTC/USDT", trade, SimpleNamespace(ft_order_side="buy"), START)  # type: ignore[arg-type]
        self.assertEqual(
            (data["approval_id"], data["client_order_id"], data["stop_price"]),
            (APPROVAL_ID, CLIENT_ID, "98.0"),
        )

    def test_td21_an_approval_then_a_halt_sends_no_entry(self) -> None:
        for halt in (
            (200, {"halted": True, "reasons": ["account_halt:L2"]}),
            (200, {"halted": True, "reasons": ["platform_halt:L2"]}),
            (503, {"halted": True, "reasons": ["halt_unknown"]}),
        ):
            with self.subTest(halt=halt):
                instance = self.strategy()
                stake = self.stake(instance)
                self.assertGreater(stake, 0)
                Service.answers["/v1/halt-check"] = halt
                self.assertIs(self.confirm(instance, stake / 100.0), False)
                Service.answers["/v1/halt-check"] = CLEAR

    def test_a_refusal_gives_no_stake_and_no_confirmation(self) -> None:
        Service.answers["/v1/approvals"] = (200, {**APPROVE[1], "decision": "refuse"})
        instance = self.strategy()
        self.assertEqual(self.stake(instance), 0.0)
        self.assertIs(self.confirm(instance, 0.001), False)
        self.assertEqual([p for p, _, _ in Service.seen], ["/v1/approvals"])

    # TD-75: an approval the bot will not use ----------------------------------------------

    def given_back(self) -> list[str]:
        path = "/v1/practice/unused-approvals"
        return [sent["request_id"] for p, _, sent in Service.seen if p == path]

    def test_an_entry_freqtrade_dropped_is_given_back_in_the_next_loop(self) -> None:
        instance = self.strategy()
        stake = self.stake(instance)  # and Freqtrade never asks to confirm it
        asked = Service.seen[0][2]["request_id"]
        instance.bot_loop_start(START)
        instance.bot_loop_start(START)
        self.assertEqual(self.given_back(), [asked])
        self.assertIs(self.confirm(instance, stake / 100.0), False)

    def test_a_confirmed_entry_is_not_given_back(self) -> None:
        instance = self.strategy()
        self.assertIs(self.confirm(instance, self.stake(instance) / 100.0), True)
        instance.bot_loop_start(START)
        self.assertEqual(self.given_back(), [])

    def test_an_entry_whose_approval_cannot_be_kept_is_given_back(self) -> None:
        instance = self.strategy()
        amount = self.stake(instance) / 100.0
        asked = Service.seen[0][2]["request_id"]
        with mock.patch.object(type(instance), "_save_entry", side_effect=OSError("disk")):
            self.assertIs(self.confirm(instance, amount), False)
        self.assertEqual(instance._pending_approvals(), {})
        instance.bot_loop_start(START)
        self.assertEqual(self.given_back(), [asked])

    def test_an_undelivered_give_back_is_said_once_and_never_reaches_freqtrade(self) -> None:
        instance = self.strategy()
        self.stake(instance)
        Service.answers["/v1/practice/unused-approvals"] = (503, {"recorded": False})
        with self.assertLogs(base_module.log, "WARNING") as logs:
            instance.bot_loop_start(START)
            instance.bot_loop_start(START)
            with mock.patch.object(HttpRiskClient, "return_unused", side_effect=ValueError("x")):
                instance.bot_loop_start(START)
        said = [line for line in logs.output if "unused_approvals_unreported" in line]
        self.assertEqual([line.split()[-1] for line in said], ["count=1", "error=ValueError"])
        self.assertEqual(len(self.given_back()), 2)  # sent every loop, said once

    def test_a_backtest_gives_nothing_back(self) -> None:
        instance = self.strategy(RunMode.BACKTEST)
        self.stake(instance)
        instance.bot_loop_start(START)
        self.assertEqual(Service.seen, [])

    def test_f1_an_unsigned_answer_gives_no_stake_and_no_confirmation(self) -> None:
        Service.sign_answers = False
        instance = self.strategy()
        self.assertEqual(self.stake(instance), 0.0)
        Service.sign_answers = True
        stake = self.stake(instance)
        self.assertGreater(stake, 0)
        Service.sign_answers = False  # the approval verified; the clear halt answer does not
        self.assertIs(self.confirm(instance, stake / 100.0), False)

    def test_f2_proxy_settings_are_ignored(self) -> None:
        proxy = "http://127.0.0.1:9"  # nothing listens: a request sent there would fail
        names = ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY")
        with mock.patch.dict(os.environ, dict.fromkeys(names, proxy)):
            os.environ.pop("NO_PROXY", None)
            os.environ.pop("no_proxy", None)
            instance = self.strategy()
            self.assertGreater(self.stake(instance), 0)
        self.assertEqual([p for p, _, _ in Service.seen], ["/v1/approvals"])

    def test_an_unreachable_service_gives_no_stake(self) -> None:
        with mock.patch.dict(os.environ, {base_module.RISK_URL_ENV: "http://127.0.0.1:9"}):
            instance = self.strategy()
            self.assertEqual(self.stake(instance), 0.0)

    def test_an_amount_above_the_approval_is_refused(self) -> None:
        instance = self.strategy()
        self.stake(instance)
        self.assertIs(self.confirm(instance, 0.6), False)

    def test_a_rate_above_the_approved_price_is_refused_and_logged(self) -> None:
        """TD-37: equal passes, one tick above does not, and nothing is asked again."""
        instance = self.strategy()
        amount = self.stake(instance) / 100.0
        with self.assertLogs(base_module.log, "INFO") as logs:
            self.assertIs(self.confirm(instance, amount, 100.01), False)
        self.assertIn("rate_above_approved_price", logs.output[-1])
        self.stake(instance)
        self.assertIs(self.confirm(instance, amount, 100.0), True)

    def test_exits_never_call_the_service_even_while_halted(self) -> None:
        Service.answers["/v1/halt-check"] = (200, {"halted": True, "reasons": ["account_halt:L2"]})
        instance = self.strategy()
        data: dict[str, Any] = {"stop_price": "98.0"}
        trade = SimpleNamespace(entry_side="buy", stop_loss=98.0, get_custom_data=data.get)
        self.assertIsNone(instance.custom_exit("BTC/USDT", trade, START, 90.0, -0.1))  # type: ignore[arg-type]
        self.assertIsInstance(
            instance.custom_stoploss("BTC/USDT", trade, START, 90.0, -0.1, False),  # type: ignore[arg-type]
            float,
        )
        self.assertEqual(Service.seen, [])

    def test_missing_settings_refuse_all(self) -> None:
        for name in (
            base_module.RISK_URL_ENV,
            base_module.RISK_KEY_ENV,
            base_module.ACCOUNT_ENV,
            base_module.CONFIG_VERSION_ENV,
        ):
            with self.subTest(missing=name), mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop(name)
                self.assertIsInstance(self.strategy()._risk_client(), RefuseAllRiskClient)
        with mock.patch.dict(os.environ, {base_module.RISK_KEY_ENV: "short"}):
            self.assertIsInstance(self.strategy()._risk_client(), RefuseAllRiskClient)
        with mock.patch.dict(os.environ, {base_module.ACCOUNT_ENV: "not-a-uuid"}):
            self.assertIsInstance(self.strategy()._risk_client(), RefuseAllRiskClient)
        for name in (
            base_module.RISK_URL_ENV,
            base_module.ACCOUNT_ENV,
            base_module.CONFIG_VERSION_ENV,
        ):
            # compose passes an unset value as an empty string
            with self.subTest(empty=name), mock.patch.dict(os.environ, {name: ""}):
                self.assertIsInstance(self.strategy()._risk_client(), RefuseAllRiskClient)

    # ADR-017: fills go to the practice account's own books ------------------------------

    def trade(self, *orders: SimpleNamespace, **data: Any) -> SimpleNamespace:
        store: dict[str, Any] = {"client_order_id": CLIENT_ID, **data}
        return SimpleNamespace(
            pair="BTC/USDT",
            entry_side="buy",
            orders=list(orders),
            data=store,
            get_custom_data=store.get,
            set_custom_data=store.__setitem__,
        )

    def order(self, ref: str, side: str = "buy", **changes: Any) -> SimpleNamespace:
        fields: dict[str, Any] = {
            "order_id": ref,
            "side": side,
            "ft_order_side": side,
            "ft_is_open": False,
            "order_type": "limit",
            "safe_amount": 0.0123,
            "safe_placement_price": 100.2,
            "order_date_utc": START,
            "safe_filled": 0.0123,
            "safe_price": 100.1,
            "order_filled_utc": START,
        }
        return SimpleNamespace(**{**fields, **changes})

    def reports(self) -> list[dict[str, Any]]:
        return [sent for path, _, sent in Service.seen if path == "/v1/practice/fills"]

    def test_entry_and_exit_fills_are_each_reported_once(self) -> None:
        Service.answers["/v1/practice/fills"] = (200, {"recorded": True, "result": "recorded"})
        instance = self.strategy()
        trade = self.trade(self.order("e1"), self.order("open", ft_is_open=True))
        instance.order_filled("BTC/USDT", trade, trade.orders[0], START)  # type: ignore[arg-type]
        trade.orders.append(self.order("x1", "sell", order_filled_utc=None))
        instance.order_filled("BTC/USDT", trade, trade.orders[-1], START)  # type: ignore[arg-type]
        sent = self.reports()
        self.assertEqual(
            [(s["order"]["order_ref"], s["order"]["side"]) for s in sent],
            [("e1", "buy"), ("x1", "sell")],
        )
        self.assertEqual([s["order"]["client_order_id"] for s in sent], [CLIENT_ID, None])
        self.assertEqual((sent[0]["quantity"], sent[0]["price"]), ("0.01230000", "100.10000000"))
        self.assertEqual(trade.data["practice_reported"], ["e1", "x1"])

    def test_a_stop_replaced_before_it_was_listed_is_reported_with_the_exit(self) -> None:
        """TD-51: placed and cancelled within one loop, so no list of open orders holds it."""
        fills, closed = "/v1/practice/fills", "/v1/practice/closed-orders"
        Service.answers[fills] = (200, {"recorded": True, "result": "recorded"})
        Service.answers[closed] = (503, {"recorded": False, "reasons": ["x"]})
        instance = self.strategy()
        trade = self.trade(
            self.order("e1"),
            self.order("e2", safe_filled=0.0),  # an unfilled entry is not reported
            self.order("s1", "sell", ft_order_side="stoploss", safe_filled=0.0),
            self.order("x1", "sell", order_type="market"),
        )
        instance.order_filled("BTC/USDT", trade, trade.orders[-1], START)  # type: ignore[arg-type]
        self.assertEqual(self.stake(instance), 0.0)  # as with an undelivered fill
        Service.answers[closed] = (200, {"recorded": True, "result": "recorded"})
        with self.trades(trade):
            instance.bot_loop_start(START)
            instance.bot_loop_start(START)
        self.assertGreater(self.stake(instance), 0)
        sent = [s["order"] for path, _, s in Service.seen if path == closed]
        self.assertEqual([(o["order_ref"], o["order_type"]) for o in sent], [("s1", "stop")] * 2)
        self.assertEqual([r["order"]["order_ref"] for r in self.reports()], ["e1", "x1"])
        self.assertEqual(trade.data["practice_reported"], ["e1", "x1"])
        self.assertEqual(trade.data["practice_closed"], ["s1"])

    def test_a_refused_stop_never_holds_back_the_sale_that_replaced_it(self) -> None:
        """TD-45 (L-2, L-3): fills go first, and an order reported as unfilled may still fill."""
        fills, closed = "/v1/practice/fills", "/v1/practice/closed-orders"
        Service.answers[fills] = (200, {"recorded": True, "result": "recorded"})
        Service.answers[closed] = (409, {"recorded": False, "reasons": ["conflict"]})
        instance = self.strategy()
        stop = self.order("s1", "sell", ft_order_side="stoploss", safe_filled=0.0)
        trade = self.trade(self.order("e1"), stop, self.order("x1", "sell", order_type="market"))
        instance.order_filled("BTC/USDT", trade, trade.orders[-1], START)  # type: ignore[arg-type]
        self.assertEqual([r["order"]["order_ref"] for r in self.reports()], ["e1", "x1"])
        Service.answers[closed] = (200, {"recorded": True, "result": "recorded"})
        with self.trades(trade):
            instance.bot_loop_start(START)
            stop.safe_filled = 0.0123
            instance.order_filled("BTC/USDT", trade, stop, START)  # type: ignore[arg-type]
        self.assertEqual([r["order"]["order_ref"] for r in self.reports()], ["e1", "x1", "s1"])

    def test_an_undelivered_fill_stops_entries_until_the_next_loop_delivers_it(self) -> None:
        Service.answers["/v1/practice/fills"] = (503, {"recorded": False, "reasons": ["x"]})
        instance = self.strategy()
        trade = self.trade(self.order("e1"))
        instance.order_filled("BTC/USDT", trade, trade.orders[0], START)  # type: ignore[arg-type]
        self.assertEqual(self.stake(instance), 0.0)
        with self.trades(trade):
            instance.bot_loop_start(START)
            self.assertEqual(self.stake(instance), 0.0)
            self.assertEqual(self.open_reports(), [])  # its order would look cancelled
            Service.answers["/v1/practice/fills"] = (200, {"recorded": True, "result": "recorded"})
            instance.bot_loop_start(START)
        self.assertGreater(self.stake(instance), 0)
        self.assertNotIn("/v1/approvals", [p for p, _, _ in Service.seen][:3])

    def test_after_a_restart_no_entry_is_asked_for_before_the_trades_were_checked(self) -> None:
        instance = self.strategy()
        del instance._fills_reported
        self.assertEqual(self.stake(instance), 0.0)
        with mock.patch(
            "freqtrade.persistence.Trade.get_trades_proxy", side_effect=RuntimeError("db")
        ):
            instance.bot_loop_start(START)
        self.assertEqual(self.stake(instance), 0.0)
        with self.trades():
            instance.bot_loop_start(START)
        self.assertGreater(self.stake(instance), 0)

    # S6-16: the sign of life ------------------------------------------------------------

    def test_the_loop_says_it_is_alive_at_most_every_15_seconds(self) -> None:
        path = "/v1/practice/heartbeat"
        sent = lambda: [body for p, _, body in Service.seen if p == path]  # noqa: E731
        Service.answers[path] = (503, {"recorded": False, "reasons": ["x"]})
        instance = self.strategy()
        with (
            self.trades(),
            mock.patch("engine.strategy.base.time.monotonic") as clock,
            self.assertLogs("engine.strategy", "WARNING") as logs,
        ):
            for at, times in ((100.0, 1), (114.9, 1), (115.0, 2), (130.0, 3)):
                clock.return_value = at
                instance.bot_loop_start(START)
                self.assertEqual(len(sent()), times, at)
        self.assertEqual(sum("heartbeat_unanswered" in line for line in logs.output), 1)
        self.assertEqual(set(sent()[0]), {"account_id"})

    # S4-22: the bot's open orders -------------------------------------------------------

    def trades(self, *trades: SimpleNamespace) -> Any:
        return mock.patch.multiple(
            "freqtrade.persistence.Trade",
            get_trades_proxy=lambda: list(trades),
            get_open_trades=lambda: list(trades),
        )

    def open_reports(self) -> list[list[dict[str, Any]]]:
        return [s["open_orders"] for p, _, s in Service.seen if p == "/v1/practice/orders"]

    def test_the_open_orders_are_reported_only_when_they_change(self) -> None:
        Service.answers["/v1/practice/orders"] = (503, {"recorded": False, "reasons": ["x"]})
        instance = self.strategy()
        stop = self.order("s1", "sell", ft_order_side="stoploss", ft_is_open=True)
        exit_order = self.order("x1", "sell", order_type="market", ft_is_open=True)
        trade = self.trade(self.order("e1", ft_is_open=True), stop, exit_order)
        with self.trades(trade):
            instance.bot_loop_start(START)
            Service.answers["/v1/practice/orders"] = (200, {"recorded": True, "result": "recorded"})
            instance.bot_loop_start(START)  # not delivered before: sent again
            instance.bot_loop_start(START)  # unchanged: not sent
        with self.trades():
            instance.bot_loop_start(START)
        reports = self.open_reports()
        self.assertEqual([len(r) for r in reports], [3, 3, 0])
        self.assertEqual(
            [
                (o["order_ref"], o["order_type"], o["price"], o["client_order_id"])
                for o in reports[1]
            ],
            [
                ("e1", "limit", "100.20000000", CLIENT_ID),
                ("s1", "stop", "100.20000000", None),
                ("x1", "market", None, None),
            ],
        )

    def test_an_open_entry_keeps_its_approval_across_a_restart(self) -> None:
        Service.answers["/v1/practice/orders"] = (200, {"recorded": True, "result": "recorded"})
        instance = self.strategy()
        self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
        trade = self.trade(self.order("e1", ft_is_open=True))
        trade.data.clear()  # as Freqtrade creates it
        with self.trades(trade):
            instance.bot_loop_start(START)
            self.assertEqual(trade.data["client_order_id"], CLIENT_ID)
            self.assertEqual(trade.data["stop_price"], "98.0")
            self.assertEqual(self.open_reports()[0][0]["client_order_id"], CLIENT_ID)

    def test_an_ignored_list_is_sent_again_until_it_is_taken(self) -> None:
        """TD-45: the bot's clock stepped back, so the books hold a newer list."""
        path = "/v1/practice/orders"
        Service.answers[path] = (200, {"recorded": True, "result": "duplicate"})
        instance = self.strategy()
        with (
            self.trades(self.trade(self.order("e1", ft_is_open=True))),
            self.assertLogs(base_module.log, "WARNING") as logs,
        ):
            for _ in range(3):
                instance.bot_loop_start(START)
            Service.answers[path] = (200, {"recorded": True, "result": "recorded"})
            instance.bot_loop_start(START)
            instance.bot_loop_start(START)
        sent = [s for p, _, s in Service.seen if p == path]
        self.assertEqual([len(s["open_orders"]) for s in sent], [1] * 4)
        self.assertEqual(len({s["listed_at"] for s in sent}), 4)  # each with a new time
        self.assertEqual(len(logs.output), 1)

    def test_an_unchanged_list_is_sent_again_every_minute(self) -> None:
        """S4-17: a stop counts as confirmed only while the bot keeps listing it."""
        path = "/v1/practice/orders"
        Service.answers[path] = (200, {"recorded": True, "result": "recorded"})
        instance = self.strategy()
        stop = self.order("s1", ft_is_open=True, ft_order_side="stoploss")
        counts = []
        with (
            self.trades(self.trade(stop)),
            mock.patch.object(base_module.time, "monotonic") as clock,
        ):
            for now in (1000.0, 1059.0, 1060.0, 1061.0):
                clock.return_value = now
                instance.bot_loop_start(START)
                counts.append(sum(p == path for p, _, _ in Service.seen))
        self.assertEqual(counts, [1, 1, 2, 2])
        self.assertEqual([len(r) for r in self.open_reports()], [1, 1])

    # S4-26: every signal once, with what became of it ------------------------------------

    CANDLE = datetime(2026, 12, 14, 11, 55, tzinfo=UTC)
    SIGNALS = "/v1/practice/signals"

    def signalling(self, candle: datetime = CANDLE, **columns: Any) -> SignalWithStop:
        """A bot whose last analysed candle signals, with the service taking every report."""
        for path in (self.SIGNALS, "/v1/practice/orders"):
            Service.answers[path] = (200, {"recorded": True, "result": "recorded"})
        instance = self.strategy()
        instance.config["max_open_trades"] = 3
        self.next_candle(instance, candle, **columns)
        return instance

    def next_candle(self, instance: SignalWithStop, candle: datetime, **columns: Any) -> None:
        data = frame().assign(date=Timestamp(candle), **columns)
        instance.dp.get_analyzed_dataframe = lambda pair, timeframe: (data, None)  # type: ignore[method-assign,union-attr]
        instance.dp.current_whitelist = lambda: ["BTC/USDT"]  # type: ignore[method-assign,union-attr]

    def recorded(self) -> list[tuple[str, str | None]]:
        return [(s["outcome"], s["reason"]) for p, _, s in Service.seen if p == self.SIGNALS]

    def loop(self, instance: SignalWithStop, *trades: SimpleNamespace) -> None:
        with self.trades(*trades):
            instance.bot_loop_start(START)

    def test_an_approved_signal_is_recorded_once_with_its_request(self) -> None:
        instance = self.signalling()
        self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
        for _ in range(3):
            self.loop(instance)
        self.assertEqual(self.recorded(), [("approved", None)])
        asked = next(s for p, _, s in Service.seen if p == "/v1/approvals")
        sent = next(s for p, _, s in Service.seen if p == self.SIGNALS)
        self.assertEqual(sent["request_id"], asked["request_id"])
        self.assertEqual(
            (sent["symbol"], sent["timeframe"], sent["entry_price"], sent["stop_price"]),
            ("BTC/USDT", instance.timeframe, "100.00000000", "98.00000000"),
        )
        self.assertEqual(datetime.fromisoformat(sent["candle_at"]), self.CANDLE)
        self.next_candle(instance, START)
        self.stake(instance)
        self.loop(instance)  # sized, but Freqtrade never asked to confirm it
        self.assertEqual(self.recorded()[1:], [("refused", "not_ordered")])

    def test_a_signal_refused_again_and_again_is_recorded_once_for_each_answer(self) -> None:
        refuse = (200, {**APPROVE[1], "decision": "refuse"})
        Service.answers["/v1/approvals"] = refuse
        instance = self.signalling()
        for _ in range(3):
            self.assertEqual(self.stake(instance), 0.0)
            self.loop(instance)
        self.loop(instance)  # not asked in this loop: the refusal stands
        self.assertEqual(self.recorded(), [("refused", "risk_refused")])
        Service.answers["/v1/approvals"] = APPROVE
        self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
        self.loop(instance)
        Service.answers["/v1/approvals"] = refuse
        self.stake(instance)
        self.loop(instance)  # a later refusal never replaces the approval
        self.assertEqual(self.recorded()[1:], [("approved", None)])
        self.assertTrue(all(s["request_id"] for p, _, s in Service.seen if p == self.SIGNALS))

    def test_a_halt_before_and_after_the_approval_is_the_recorded_reason(self) -> None:
        instance = self.signalling()
        stake = self.stake(instance)
        Service.answers["/v1/halt-check"] = (200, {"halted": True, "reasons": ["account_halt:L2"]})
        self.assertFalse(self.confirm(instance, stake / 100))
        self.loop(instance)
        self.assertEqual(self.recorded(), [("refused", "halted_before_send")])

    def test_a_signal_freqtrade_did_not_act_on_says_why(self) -> None:
        held = self.trade()
        held.open_date_utc = self.CANDLE - timedelta(days=2)
        mine = self.trade()
        mine.open_date_utc = START + timedelta(days=30)
        other = SimpleNamespace(pair="ETH/USDT", orders=[])
        cases: list[tuple[str, list[SimpleNamespace], dict[str, Any], bool]] = [
            ("trade_open", [held], {}, False),
            ("outcome_unknown", [mine], {}, False),
            ("exit_signal", [], {"exit_long": 1}, False),
            ("pair_paused", [], {}, True),
            ("no_free_slot", [other] * 3, {}, False),
            ("no_answer", [], {}, False),
        ]
        for reason, trades, columns, locked in cases:
            with self.subTest(reason=reason):
                Service.seen = []
                instance = self.signalling(**columns)
                with mock.patch.object(type(instance), "is_pair_locked", return_value=locked):
                    self.loop(instance, *trades)
                self.assertEqual(self.recorded(), [("not_asked", reason)])

    def test_no_signal_records_nothing_and_a_missing_stop_is_said(self) -> None:
        instance = self.signalling(enter_long=0)
        self.loop(instance)
        instance.dp.get_analyzed_dataframe = lambda pair, timeframe: (DataFrame(), None)  # type: ignore[method-assign,union-attr]
        self.loop(instance)  # nothing analysed yet, as right after a start
        self.assertEqual(self.recorded(), [])
        self.next_candle(instance, START, stop_price=float("nan"))
        self.assertEqual(self.stake(instance), 0.0)
        self.loop(instance)
        self.assertEqual(self.recorded(), [("refused", "entry_error")])
        self.assertIsNone(Service.seen[-1][2]["stop_price"])

    def test_a_record_that_fails_is_counted_and_sent_again_and_changes_no_decision(self) -> None:
        instance = self.signalling()
        Service.answers[self.SIGNALS] = (503, {"recorded": False, "reasons": ["internal_error"]})
        with self.assertLogs(base_module.log, "WARNING") as logs:
            self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
            self.loop(instance)
            self.loop(instance)
            self.next_candle(instance, START)
            self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
            self.loop(instance)
        self.assertEqual(instance._signals_failed, 3)
        self.assertEqual(len([x for x in logs.output if "signals_unrecorded" in x]), 1)
        Service.answers[self.SIGNALS] = (200, {"recorded": True, "result": "recorded"})
        Service.seen = []
        self.loop(instance)
        self.loop(instance)
        self.assertEqual(self.recorded(), [("approved", None)] * 2)

    def test_an_error_while_recording_never_reaches_freqtrade(self) -> None:
        instance = self.signalling()
        instance.dp.current_whitelist = mock.Mock(side_effect=RuntimeError("x"))  # type: ignore[method-assign,union-attr]
        with self.assertLogs(base_module.log, "WARNING"):
            self.loop(instance)
        self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
        self.assertEqual(instance._signals_failed, 1)

    def test_the_last_loop_is_recorded_when_the_bot_stops(self) -> None:
        instance = self.signalling(enter_long=0)
        with mock.patch.object(base_module.atexit, "register") as register:
            self.loop(instance)
            self.loop(instance)
        ((at_exit,), _) = register.call_args_list[0]
        self.assertEqual(register.call_count, 1)
        self.next_candle(instance, START)
        self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
        at_exit()
        self.assertEqual(self.recorded(), [("approved", None)])

    def test_only_so_many_records_wait(self) -> None:
        instance = self.signalling()
        Service.answers[self.SIGNALS] = (503, {"recorded": False, "reasons": ["internal_error"]})
        with (
            mock.patch.object(base_module, "MAX_SIGNALS_WAITING", 2),
            self.assertLogs(base_module.log, "WARNING"),
        ):
            for hours in range(4):
                self.next_candle(instance, self.CANDLE + timedelta(hours=hours))
                self.loop(instance)
        self.assertEqual(len(instance._signals_waiting), 2)

    # TD-42: a restart at any moment of an entry, with the bot's real database ------------

    def place(self, placed: datetime | None = None, *, is_open: bool = True) -> None:
        """What Freqtrade stores right after ``confirm_trade_entry`` and before any callback."""
        at = placed or datetime.now(UTC)
        order = Order(
            order_id="e1", ft_pair="BTC/USDT", ft_order_side="buy", side="buy", symbol="BTC/USDT",
            ft_amount=0.4, ft_price=100.0, amount=0.4, price=100.0, order_type="limit",
            ft_is_open=is_open, status="open" if is_open else "closed",
            filled=0.0 if is_open else 0.4, average=100.0, order_date=at, order_filled_date=at,
        )  # fmt: skip
        trade = Trade(
            pair="BTC/USDT", stake_amount=40.0, amount=0.4, open_rate=100.0, open_date=at,
            fee_open=0.001, fee_close=0.001, is_open=True, exchange="binance",
        )  # fmt: skip
        trade.orders.append(order)
        Trade.session.add(trade)
        Trade.commit()

    def restarted(self, url: str) -> SignalWithStop:
        Trade.session.remove()
        init_db(url)
        instance = self.strategy()
        del instance._fills_reported
        return instance

    def test_a_restart_right_after_the_order_keeps_the_approval_and_the_stop(self) -> None:
        for path in ("/v1/practice/orders", "/v1/practice/fills"):
            Service.answers[path] = (200, {"recorded": True, "result": "recorded"})
        for is_open in (True, False):  # still open, or filled before any callback ran
            with self.subTest(is_open=is_open), tempfile.TemporaryDirectory() as folder:
                Service.seen = []
                url = f"sqlite:///{folder}/bot.sqlite"
                init_db(url)
                instance = self.strategy()
                self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
                self.place(is_open=is_open)
                instance = self.restarted(url)
                instance.bot_loop_start(START)
                sent = self.open_reports()[0][0] if is_open else self.reports()[0]["order"]
                self.assertEqual((sent["order_ref"], sent["client_order_id"]), ("e1", CLIENT_ID))
                trade = Trade.get_open_trades()[0]
                self.assertEqual(trade.get_custom_data("approval_id"), APPROVAL_ID)
                self.assertEqual(instance._stored_stop(trade), Decimal(98))
                self.assertIsNone(instance.custom_exit("BTC/USDT", trade, START, 100.0, 0.0))
                instance.bot_loop_start(START)
                self.assertEqual(len(self.reports()), 0 if is_open else 1)

    def test_a_saved_approval_is_never_given_to_an_older_order(self) -> None:
        Service.answers["/v1/practice/orders"] = (200, {"recorded": True, "result": "recorded"})
        instance = self.strategy()
        self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
        self.place(datetime.now(UTC) - timedelta(minutes=5))
        instance = self.strategy()  # nothing in memory, as after a restart
        instance.bot_loop_start(START)
        self.assertIsNone(self.open_reports()[0][0]["client_order_id"])
        self.assertIsNone(Trade.get_open_trades()[0].get_custom_data("stop_price"))

    def test_no_entry_if_its_approval_cannot_be_saved(self) -> None:
        instance = self.strategy()
        amount = self.stake(instance) / 100
        with mock.patch.object(KeyValueStore, "store_value", side_effect=RuntimeError("db")):
            self.assertIs(self.confirm(instance, amount), False)

    def test_a_halt_cancels_an_unfilled_entry_and_nothing_else(self) -> None:
        def cancels(instance: SignalWithStop, side: str) -> bool:
            order = self.order("o", side, ft_is_open=True, status="open")
            trade = self.trade(order)
            trade.exit_side = "sell"
            return instance.ft_check_timed_out(trade, order, START)  # type: ignore[arg-type]

        self.assertFalse(cancels(self.strategy(), "buy"))
        for answer in ((200, {"halted": True, "reasons": ["account_halt:L2"]}), (503, {})):
            with self.subTest(answer=answer):
                Service.answers["/v1/halt-check"] = answer
                self.assertTrue(cancels(self.strategy(), "buy"))
                self.assertFalse(cancels(self.strategy(), "sell"))
                self.assertFalse(cancels(self.strategy(RunMode.BACKTEST), "buy"))

    def test_backtests_report_nothing(self) -> None:
        instance = self.strategy(RunMode.BACKTEST)
        trade = self.trade(self.order("e1"))
        instance.order_filled("BTC/USDT", trade, trade.orders[0], START)  # type: ignore[arg-type]
        instance.bot_loop_start(START)
        self.assertEqual(Service.seen, [])

    def test_the_stop_is_rounded_down_to_the_price_tick(self) -> None:
        instance = self.strategy()
        instance.dp.market = lambda pair: {"precision": {"price": 0.01}}  # type: ignore[attr-defined]
        self.assertEqual(instance._on_tick("BTC/USDT", Decimal("98.0199")), Decimal("98.01"))
        self.assertGreater(self.stake(instance), 0)
        self.assertEqual(Service.seen[-1][2]["stop_price"], "98.00000000")

    def test_other_modes_never_ask_the_service(self) -> None:
        for mode in (RunMode.LIVE, RunMode.PLOT, RunMode.OTHER):
            with self.subTest(mode=mode):
                self.assertIsInstance(self.strategy(mode)._risk_client(), RefuseAllRiskClient)


if __name__ == "__main__":
    unittest.main()
