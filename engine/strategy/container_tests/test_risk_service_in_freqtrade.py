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
import threading
import unittest
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

from freqtrade.enums import RunMode
from pandas import DataFrame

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
        Service.answers = {"/v1/approvals": APPROVE, "/v1/halt-check": CLEAR}
        Service.seen = []
        Service.sign_answers = True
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
            runmode=runmode, get_analyzed_dataframe=lambda pair, timeframe: (frame(), None)
        )
        instance._fills_reported = True  # as after a first loop with nothing left to report
        instance.wallets = SimpleNamespace(get_total_stake_amount=lambda: 1000.0)  # type: ignore[assignment]
        return instance

    def stake(self, instance: SignalWithStop) -> float:
        return instance.custom_stake_amount(
            "BTC/USDT", START, 100.0, 100.0, 5.0, 1e9, 1.0, None, "long"
        )

    def confirm(self, instance: SignalWithStop, amount: float) -> bool:
        return instance.confirm_trade_entry(
            "BTC/USDT", "limit", amount, 100.0, "GTC", START, None, "long"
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
        self.assertEqual(trade.data["practice_reported"], ["e1", "s1", "x1"])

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
            Service.answers["/v1/practice/orders"] = (200, {"recorded": True})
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
        Service.answers["/v1/practice/orders"] = (200, {"recorded": True})
        instance = self.strategy()
        self.assertTrue(self.confirm(instance, self.stake(instance) / 100))
        trade = self.trade(self.order("e1", ft_is_open=True))
        trade.data.clear()  # as Freqtrade creates it
        with self.trades(trade):
            instance.bot_loop_start(START)
            self.assertEqual(trade.data["client_order_id"], CLIENT_ID)
            self.assertEqual(trade.data["stop_price"], "98.0")
            self.assertEqual(self.open_reports()[0][0]["client_order_id"], CLIENT_ID)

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
