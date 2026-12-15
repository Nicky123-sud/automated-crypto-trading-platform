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
        trade = SimpleNamespace(entry_side="buy", get_custom_data=data.get)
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

    def test_other_modes_never_ask_the_service(self) -> None:
        for mode in (RunMode.LIVE, RunMode.PLOT, RunMode.OTHER):
            with self.subTest(mode=mode):
                self.assertIsInstance(self.strategy(mode)._risk_client(), RefuseAllRiskClient)


if __name__ == "__main__":
    unittest.main()
