"""CO-8a section 12 (#12): the hardened M19 probe, tested against a mocked testnet.

No test opens a socket: every request goes to :class:`FakeVenue`, an in-memory model of the
Binance Spot Testnet's answers for BTCUSDT (balances, resting stops, the immediate-trigger
refusal, duplicate client IDs and unknown-order cancels). The script is loaded from its file, as
the owner runs it; no package imports it (ADR-014, ``test_order_boundary``).

One test per numbered fix in section 12, plus the full case runs and the section 10 failure rules.
"""

from __future__ import annotations

import importlib.util
import io
import json
import re
import sys
import urllib.error
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from decimal import ROUND_DOWN, Decimal
from email.message import Message
from pathlib import Path
from types import ModuleType
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import pytest

from engine.execution import hosts

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "spikes" / "m19" / "stop_orders.py"
KEY = "test-key-NOT-REAL-0123456789"
SECRET = "test-secret-NOT-REAL-9876543210"  # noqa: S105 - a fake value for the mocked testnet
ENV = {"BINANCE_TESTNET_API_KEY": KEY, "BINANCE_TESTNET_API_SECRET": SECRET}
MINIMUM = "T1,T4,T2,T3,T6,T7"
EVERY = "T1,T4,T2,T3,T8,T5,T6,T7,T9"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("m19_stop_orders", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up here
    spec.loader.exec_module(module)
    return module


m19 = _load()

Fault = Callable[["FakeVenue", str, str, dict[str, str]], tuple[int, bytes] | None]


def _q(value: Decimal, step: str) -> Decimal:
    s = Decimal(step)
    return (value / s).to_integral_value(rounding=ROUND_DOWN) * s


def _s(value: Decimal) -> str:
    return format(value.normalize(), "f")


class FakeVenue:
    """In-memory testnet: the transport the probe is given instead of urllib."""

    def __init__(self, *, btc_fee_rate: str = "0.001", usdt: str = "100") -> None:
        self.price = Decimal("100000.00")
        self.btc_free = Decimal("0.01000")  # some BTC held before the run, as on a real account
        self.btc_locked = Decimal(0)
        self.usdt_free = Decimal(usdt)
        self.fee_rate = Decimal(btc_fee_rate)
        self.orders: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, str, dict[str, str], dict[str, str]]] = []
        self.faults: list[Fault] = []
        self.next_id = 4_000_000
        self.extra_open: list[dict[str, Any]] = []

    # -- transport ---------------------------------------------------------------------

    def __call__(self, method: str, url: str, headers: Any) -> tuple[int, bytes]:
        parts = urlsplit(url)
        params = dict(parse_qsl(parts.query))
        self.calls.append((method, parts.path, params, dict(headers)))
        for fault in list(self.faults):
            answer = fault(self, method, parts.path, params)
            if answer is not None:
                return answer
        return self.handle(method, parts.path, params)

    def handle(self, method: str, path: str, p: dict[str, str]) -> tuple[int, bytes]:  # noqa: PLR0911 - one return per route
        route = (method, path)
        if route == ("GET", "/api/v3/exchangeInfo"):
            return self.ok({"symbols": [self.symbol_info()]})
        if route == ("GET", "/api/v3/ticker/price"):
            return self.ok({"symbol": "BTCUSDT", "price": _s(self.price)})
        if route == ("GET", "/api/v3/account"):
            return self.ok(self.account())
        if route == ("GET", "/api/v3/openOrders"):
            return self.ok(
                [o for o in self.orders.values() if o["status"] == "NEW"] + self.extra_open
            )
        if route == ("GET", "/api/v3/order"):
            order = self.orders.get(p["origClientOrderId"])
            return self.ok(order) if order else self.err(-2013, "Order does not exist.")
        if route == ("DELETE", "/api/v3/order"):
            return self.cancel(p["origClientOrderId"])
        if route == ("POST", "/api/v3/order"):
            return self.place(p)
        if route == ("POST", "/api/v3/order/cancelReplace"):
            status, body = self.cancel(p["cancelOrigClientOrderId"])
            if status != 200:
                return status, body
            new = {k: v for k, v in p.items() if not k.startswith("cancel")}
            n_status, n_body = self.place(new)
            return self.ok(
                {
                    "cancelResult": "SUCCESS",
                    "newOrderResult": "SUCCESS" if n_status == 200 else "FAILURE",
                    "cancelResponse": json.loads(body),
                    "newOrderResponse": json.loads(n_body),
                }
            )
        raise AssertionError(f"unexpected route {route}")

    @staticmethod
    def ok(body: Any) -> tuple[int, bytes]:
        return 200, json.dumps(body).encode()

    @staticmethod
    def err(code: int, msg: str, status: int = 400) -> tuple[int, bytes]:
        return status, json.dumps({"code": code, "msg": msg}).encode()

    def symbol_info(self) -> dict[str, Any]:
        return {
            "symbol": "BTCUSDT",
            "orderTypes": ["LIMIT", "MARKET", "STOP_LOSS_LIMIT", "TAKE_PROFIT_LIMIT"],
            "filters": [
                {"filterType": "PRICE_FILTER", "tickSize": "0.01000000"},
                {"filterType": "LOT_SIZE", "stepSize": "0.00001000"},
                {"filterType": "NOTIONAL", "minNotional": "5.00000000"},
                {
                    "filterType": "PERCENT_PRICE_BY_SIDE",
                    "bidMultiplierUp": "5",
                    "bidMultiplierDown": "0.2",
                    "askMultiplierUp": "5",
                    "askMultiplierDown": "0.2",
                },
            ],
        }

    def account(self) -> dict[str, Any]:
        return {
            "makerCommission": 10,
            "canTrade": True,
            "uid": 3141592,
            "accountType": "SPOT",
            "permissions": ["SPOT"],
            "balances": [
                {"asset": "BTC", "free": _s(self.btc_free), "locked": _s(self.btc_locked)},
                {"asset": "USDT", "free": _s(self.usdt_free), "locked": "0"},
                {"asset": "ETH", "free": "1.5", "locked": "0"},
            ],
        }

    def new_order(self, p: dict[str, str], status: str, qty: Decimal) -> dict[str, Any]:
        self.next_id += 1
        return {
            "symbol": "BTCUSDT",
            "orderId": self.next_id,
            "orderListId": -1,
            "clientOrderId": p["newClientOrderId"],
            "transactTime": 1_766_000_000_000,
            "price": p.get("price", "0"),
            "stopPrice": p.get("stopPrice", "0"),
            "origQty": _s(qty),
            "executedQty": "0",
            "cummulativeQuoteQty": "0",
            "status": status,
            "timeInForce": p.get("timeInForce", "GTC"),
            "type": p["type"],
            "side": p["side"],
            "selfTradePreventionMode": "EXPIRE_MAKER",
        }

    def place(self, p: dict[str, str]) -> tuple[int, bytes]:
        cid = p["newClientOrderId"]
        if cid in self.orders and self.orders[cid]["status"] == "NEW":
            return self.err(-2010, "Duplicate order sent.")
        if p["type"] == "MARKET" and p["side"] == "BUY":
            gross = _q(Decimal(p["quoteOrderQty"]) / self.price, "0.00001")
            fee = gross * self.fee_rate  # taken in BTC
            self.btc_free += gross - fee
            self.usdt_free -= gross * self.price
            order = self.new_order(p, "FILLED", gross)
            order.update(
                executedQty=_s(gross),
                cummulativeQuoteQty=_s(gross * self.price),
                fills=[
                    {
                        "price": _s(self.price),
                        "qty": _s(gross),
                        "commission": _s(fee),
                        "commissionAsset": "BTC",
                        "tradeId": 777,
                    }
                ],
            )
        elif p["type"] == "MARKET":
            qty = Decimal(p["quantity"])
            if qty > self.btc_free:
                return self.err(-2010, "Account has insufficient balance for requested action.")
            self.btc_free -= qty
            self.usdt_free += qty * self.price * Decimal("0.999")
            order = self.new_order(p, "FILLED", qty)
            order.update(executedQty=_s(qty))
        else:
            qty = Decimal(p["quantity"])
            if Decimal(p["stopPrice"]) >= self.price:
                return self.err(-2010, "Stop price would trigger immediately.")
            if qty > self.btc_free:
                return self.err(-2010, "Account has insufficient balance for requested action.")
            self.btc_free -= qty
            self.btc_locked += qty
            order = self.new_order(p, "NEW", qty)
        self.orders[cid] = order
        return self.ok(order)

    def cancel(self, cid: str) -> tuple[int, bytes]:
        order = self.orders.get(cid)
        if order is None or order["status"] != "NEW":
            return self.err(-2011, "Unknown order sent.")
        order["status"] = "CANCELED"
        qty = Decimal(order["origQty"])
        self.btc_locked -= qty
        self.btc_free += qty
        return self.ok(order)

    def trigger(self, cid: str) -> None:
        """The market falls through the stop: the order fills at its limit price."""
        order = self.orders[cid]
        qty = Decimal(order["origQty"])
        self.btc_locked -= qty
        self.usdt_free += qty * Decimal(order["price"])
        order.update(status="FILLED", executedQty=order["origQty"])

    # -- helpers for the tests ------------------------------------------------------------

    def placements(self) -> list[dict[str, str]]:
        return [p for m, path, p, _ in self.calls if (m, path) == ("POST", "/api/v3/order")]

    def open_m19(self) -> list[str]:
        return [c for c, o in self.orders.items() if o["status"] == "NEW"]


def fail_once(
    method: str,
    path: str,
    answer: Callable[[FakeVenue, dict[str, str]], tuple[int, bytes] | None],
    *,
    when: Callable[[dict[str, str]], bool] = lambda p: True,
) -> Fault:
    """A fault for the first matching request only."""
    fired = {"done": False}

    def fault(v: FakeVenue, m: str, pth: str, p: dict[str, str]) -> tuple[int, bytes] | None:
        if fired["done"] or (m, pth) != (method, path) or not when(p):
            return None
        fired["done"] = True
        return answer(v, p)

    return fault


def case_is(case: str) -> Callable[[dict[str, str]], bool]:
    return lambda p: any(
        p.get(k, "").endswith(f"-{case}")
        for k in ("newClientOrderId", "origClientOrderId", "cancelOrigClientOrderId")
    )


def raise_(exc: BaseException) -> Callable[[FakeVenue, dict[str, str]], tuple[int, bytes]]:
    def answer(v: FakeVenue, p: dict[str, str]) -> tuple[int, bytes]:
        raise exc

    return answer


def run(
    venue: FakeVenue, cases: str = MINIMUM, sleeps: list[int] | None = None
) -> tuple[int, dict[str, Any], str]:
    out, err = io.StringIO(), io.StringIO()
    waits: list[int] = [] if sleeps is None else sleeps
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(m19.sys, "stdout", out)
        mp.setattr(m19.sys, "stderr", err)
        code = m19.main(
            ["probe", "--case", cases], transport=venue, environ=ENV, sleep=waits.append
        )
    return code, json.loads(out.getvalue()), err.getvalue()


def records(report: dict[str, Any], case: str) -> list[dict[str, Any]]:
    return [r for r in report["records"] if r["case"] == case]


def cleanup(report: dict[str, Any]) -> dict[str, Any]:
    return records(report, "CLEANUP")[-1]


@pytest.fixture
def venue() -> Iterator[FakeVenue]:
    yield FakeVenue()


# --- The full runs ------------------------------------------------------------------------


def test_minimum_set_runs_in_order_and_leaves_nothing_open(venue: FakeVenue) -> None:
    btc_before = venue.btc_free
    code, report, err = run(venue, "T7,T6,T3,T2,T4,T1")  # any order given; section 6 order used
    assert (code, err) == (0, "")
    assert report["cases"] == ["T1", "T4", "T2", "T3", "T6", "T7"]
    t4 = records(report, "T4")[0]
    assert (t4["code"], t4["msg"], t4["order_created"]) == (
        -2010,
        "Stop price would trigger immediately.",
        False,
    )
    assert records(report, "T2")[0]["response"]["status"] == "NEW"
    assert records(report, "T3")[0]["locked_equals_q"] is True
    t6 = records(report, "T6")
    assert t6[0]["cancel"]["status"] == "CANCELED"
    assert t6[1]["repeat_cancel"]["code"] == -2011
    assert cleanup(report)["result"] == "clean"
    assert venue.open_m19() == [] and venue.btc_locked == 0
    assert abs(venue.btc_free - btc_before) < Decimal("0.00001")
    assert report["placements"] == 4 and report["findings"] == []


def test_every_case_stays_within_the_caps(venue: FakeVenue) -> None:
    sleeps: list[int] = []
    code, report, _ = run(venue, EVERY, sleeps)
    assert code == 0
    assert report["placements"] <= 8
    t8 = records(report, "T8")[0]
    assert (t8["code"], t8["open_stops"]) == (-2010, 1)
    assert records(report, "T5")[0]["response"]["newOrderResult"] == "SUCCESS"
    assert sleeps == [30] * 30  # T9 watched for 15 minutes, then cancelled
    assert cleanup(report)["result"] == "clean"
    assert venue.open_m19() == []


def test_t9_records_a_triggered_stop() -> None:
    venue = FakeVenue(btc_fee_rate="0")  # no BTC dust from two buys (see R3)
    polls = {"n": 0}

    def fall(v: FakeVenue, m: str, path: str, p: dict[str, str]) -> tuple[int, bytes] | None:
        if (m, path) == ("GET", "/api/v3/order") and p["origClientOrderId"].endswith("-T9s"):
            polls["n"] += 1
            if polls["n"] == 2:
                v.trigger(p["origClientOrderId"])
        return None

    venue.faults.append(fall)
    sleeps: list[int] = []
    code, report, _ = run(venue, EVERY, sleeps)
    assert code == 0
    watched = next(r for r in records(report, "T9") if "watched" in r)
    assert watched["watched"]["status"] == "FILLED"
    assert sleeps == [30, 30]


# --- Fix 1: unique client IDs ---------------------------------------------------------------


def test_client_ids_are_unique_per_run_and_case() -> None:
    first, second = FakeVenue(), FakeVenue()
    _, a, _ = run(first)
    _, b, _ = run(second)
    assert a["run"] != b["run"]
    assert set(a["client_ids"]).isdisjoint(b["client_ids"])
    for cid in a["client_ids"]:
        assert re.fullmatch(r"m19-\d{14}[0-9a-f]{4}-(T1|T2|T4|T7)", cid)
        assert len(cid) <= 36
    sent = [p["newClientOrderId"] for p in first.placements()]
    assert len(sent) == len(set(sent)) == 4


def test_run_id_is_utc_time_plus_four_hex() -> None:
    run_id = m19.new_run_id(datetime(2026, 12, 24, 9, 5, 7, tzinfo=UTC))
    assert re.fullmatch(r"20261224090507[0-9a-f]{4}", run_id)


# --- Fix 2: sell back the free-BTC delta, not executedQty -------------------------------------


def test_sell_back_uses_the_free_btc_delta_when_the_fee_is_in_btc(venue: FakeVenue) -> None:
    code, report, _ = run(venue)
    assert code == 0
    buy, sell = venue.placements()[0], venue.placements()[-1]
    assert sell["newClientOrderId"].endswith("-T7")
    executed = Decimal(records(report, "T1")[0]["response"]["executedQty"])
    q = Decimal(records(report, "T1")[0]["q"])
    assert q < executed  # the fee was deducted in BTC
    assert Decimal(sell["quantity"]) == q
    assert buy["quoteOrderQty"] == "20"


# --- Fix 3: cleanup in finally, verified with openOrders ---------------------------------------


@pytest.mark.parametrize("exc", [KeyboardInterrupt(), RuntimeError("boom")])
def test_cleanup_runs_on_any_exit(venue: FakeVenue, exc: BaseException) -> None:
    venue.faults.append(fail_once("GET", "/api/v3/order", raise_(exc), when=case_is("T2")))
    code, report, err = run(venue)
    assert code == 1 and err == ""
    assert records(report, "STOP")[0]["error"] == type(exc).__name__
    assert "boom" not in json.dumps(report)  # an unknown exception's message is never printed
    done = cleanup(report)
    assert done["result"] == "clean"
    assert [c[-3:] for c in done["R1_cancelled"]] == ["-T2"]
    assert done["R2"]["client_id"].endswith("-R2")
    assert venue.open_m19() == [] and venue.btc_locked == 0


def test_cleanup_that_cannot_cancel_exits_2_with_the_client_ids(venue: FakeVenue) -> None:
    def refuse_cancel(
        v: FakeVenue, m: str, path: str, p: dict[str, str]
    ) -> tuple[int, bytes] | None:
        if (m, path) == ("DELETE", "/api/v3/order"):
            return v.err(-1000, "An unknown error occurred.", 500)
        return None

    venue.faults.append(refuse_cancel)
    code, report, err = run(venue)
    assert code == 2
    assert err.startswith("CLEANUP REQUIRED: m19-")
    for cid in report["client_ids"]:
        assert cid in err
    assert cleanup(report)["result"] == "CLEANUP REQUIRED"


def test_an_old_m19_order_left_open_fails_the_cleanup() -> None:
    venue = FakeVenue()
    venue.extra_open = [{"clientOrderId": "m19-20261201000000abcd-T2", "status": "NEW"}]
    calls = {"n": 0}

    def p2_clear(v: FakeVenue, m: str, path: str, p: dict[str, str]) -> tuple[int, bytes] | None:
        if (m, path) == ("GET", "/api/v3/openOrders"):
            calls["n"] += 1
            if calls["n"] == 1:  # P2 sees nothing; the old order shows up afterwards
                return v.ok([])
        return None

    venue.faults.append(p2_clear)
    code, report, err = run(venue, "T1,T7")
    assert code == 2 and "CLEANUP REQUIRED" in err
    assert cleanup(report)["open_m19_orders"] == ["m19-20261201000000abcd-T2"]
    assert cleanup(report)["R1_cancelled"] == []  # another run's order is never cancelled


def test_nothing_placed_needs_no_cleanup(venue: FakeVenue) -> None:
    venue.usdt_free = Decimal("29.99")
    code, report, _ = run(venue)
    assert code == 1
    assert "less than 30 USDT" in records(report, "STOP")[0]["msg"]
    assert cleanup(report)["result"] == "nothing was placed"
    assert venue.placements() == []


def test_open_orders_before_the_run_stop_it(venue: FakeVenue) -> None:
    venue.extra_open = [{"clientOrderId": "web_abc", "status": "NEW"}]
    code, report, _ = run(venue)
    assert code == 1 and venue.placements() == []
    assert "open orders" in records(report, "STOP")[0]["msg"]


# --- Fix 4: stop on any unexpected error; T4's refusal is tolerated --------------------------


def test_an_unexpected_refusal_stops_further_cases(venue: FakeVenue) -> None:
    venue.faults.append(
        fail_once(
            "POST",
            "/api/v3/order",
            lambda v, p: v.err(-1013, "Filter failure: LOT_SIZE"),
            when=case_is("T4"),
        )
    )
    code, report, _ = run(venue)
    assert code == 1
    assert records(report, "STOP")[0]["code"] == -1013
    sent = [p["newClientOrderId"][-2:] for p in venue.placements()]
    assert sent == ["T1", "T4", "R2"]  # T2 never sent; cleanup sold the BTC back
    assert cleanup(report)["result"] == "clean"


def test_t4_accepted_is_cancelled_and_recorded_as_a_finding(venue: FakeVenue) -> None:
    venue.price = Decimal("100000.00")

    def accept(v: FakeVenue, m: str, path: str, p: dict[str, str]) -> tuple[int, bytes] | None:
        if (m, path) == ("POST", "/api/v3/order") and case_is("T4")(p):
            v.price = Decimal("200000.00")  # now the stop is below the market and rests
            answer = v.place(p)
            v.price = Decimal("100000.00")
            return answer
        return None

    venue.faults.append(accept)
    code, report, _ = run(venue)
    assert code == 0
    assert any("T4 accepted" in f for f in report["findings"])
    assert venue.orders[next(c for c in venue.orders if c.endswith("-T4"))]["status"] == "CANCELED"


def test_t2_refused_sells_back_and_stops(venue: FakeVenue) -> None:
    venue.faults.append(
        fail_once(
            "POST",
            "/api/v3/order",
            lambda v, p: v.err(-2010, "Stop loss orders are not supported for this symbol."),
            when=case_is("T2"),
        )
    )
    code, report, _ = run(venue)
    assert code == 1
    assert "T2 refused" in records(report, "STOP")[0]["msg"]
    assert records(report, "T7")[0]["sold"]["client_id"].endswith("-T7")
    assert records(report, "T3") == [] and records(report, "T6") == []
    assert cleanup(report)["result"] == "clean"


@pytest.mark.parametrize(
    ("status", "code", "msg"),
    [
        (400, -2010, "Account has insufficient balance for requested action."),
        (400, -2010, "Duplicate order sent."),
        (400, -1013, "Filter failure: PRICE_FILTER"),
        (400, -1021, "Timestamp for this request is outside of the recvWindow."),
        (429, -1003, "Too many requests."),
    ],
)
def test_t2_errors_that_say_nothing_about_stops_are_not_a_refusal(
    venue: FakeVenue, status: int, code: int, msg: str
) -> None:
    venue.faults.append(
        fail_once(
            "POST", "/api/v3/order", lambda v, p: v.err(code, msg, status), when=case_is("T2")
        )
    )
    result, report, _ = run(venue)
    stop = records(report, "STOP")[0]
    assert result == 1 and (stop["code"], stop["msg"]) == (code, msg)
    assert "T2 refused" not in json.dumps(report)  # never recorded as evidence for ADR-010
    assert records(report, "T2") == [] and records(report, "T7") == []
    assert cleanup(report)["result"] == "clean" and venue.open_m19() == []


@pytest.mark.parametrize(
    ("status", "code"), [(429, -1003), (418, -1003), (400, -1021), (401, -2015)]
)
def test_rate_limit_clock_skew_and_key_errors_stop_before_any_order(
    venue: FakeVenue, status: int, code: int
) -> None:
    venue.faults.append(
        fail_once("GET", "/api/v3/account", lambda v, p: v.err(code, "stop", status))
    )
    result, report, _ = run(venue)
    assert result == 1 and venue.placements() == []
    assert records(report, "STOP")[0]["http_status"] == status


# --- Fix 5: case IDs, dependencies and the read-only check ---------------------------------


@pytest.mark.parametrize(
    ("cases", "message"),
    [
        ("T1,T7,T10", "unknown case ID(s): T10"),
        ("t1,T7", "unknown case ID(s): t1"),
        ("", "at least one case"),
        ("T4,T7", "T4 needs T1"),
        ("T1,T2,T3,T6", "needs T7"),
        ("T1,T2,T7", "T2 needs T6"),
        ("T1,T7,T9,T2,T6,T5", ""),
        ("T1,T9", "T1 needs T7"),
    ],
)
def test_case_ids_are_checked(cases: str, message: str) -> None:
    if not message:
        assert m19.parse_cases(cases) == ("T1", "T2", "T5", "T6", "T7", "T9")
        return
    with pytest.raises(m19.UsageError, match=re.escape(message)):
        m19.parse_cases(cases)


def test_refused_case_ids_exit_1_before_any_request(capsys: pytest.CaptureFixture[str]) -> None:
    venue = FakeVenue()
    code = m19.main(["probe", "--case", "T1,T99"], transport=venue, environ=ENV)
    assert code == 1 and venue.calls == []
    assert "unknown case ID(s): T99" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["probe"], ["nope"], [], ["probe", "--case", "T1", "-x"]])
def test_usage_errors_exit_1_never_2(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert m19.main(argv, transport=FakeVenue(), environ=ENV) == 1
    capsys.readouterr()


def test_probe_needs_the_testnet_key(capsys: pytest.CaptureFixture[str]) -> None:
    venue = FakeVenue()
    assert m19.main(["probe", "--case", MINIMUM], transport=venue, environ={}) == 1
    assert venue.calls == []
    assert "BINANCE_TESTNET_API_KEY" in capsys.readouterr().err


def test_check_is_read_only_and_reports_deltas(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    venue = FakeVenue()
    _, report, _ = run(venue)
    baseline = tmp_path / "m19-probe.json"
    baseline.write_text(json.dumps(report), encoding="utf-8")
    venue.calls.clear()
    code = m19.main(["check", "--baseline", str(baseline)], transport=venue, environ=ENV)
    out = json.loads(capsys.readouterr().out)
    assert code == 0
    assert {m for m, *_ in venue.calls} == {"GET"}
    assert out["open_m19_orders"] == 0 and out["usdt_free_at_least_30"] is True
    assert Decimal(out["deltas_vs_p2"]["BTC_free"]).copy_abs() < Decimal("0.00001")
    assert set(out["balances"]) == {"BTC_free", "BTC_locked", "USDT_free", "USDT_locked"}


def test_a_read_only_client_refuses_every_write() -> None:
    venue = FakeVenue()
    client = m19.Client(venue, KEY, SECRET, read_only=True)
    with pytest.raises(m19.GuardError, match="read-only"):
        client.call(
            "DELETE",
            "/api/v3/order",
            {"symbol": "BTCUSDT", "origClientOrderId": "m19-20261224000000abcd-T2"},
        )
    assert venue.calls == []


def test_info_needs_no_key_and_sends_none(capsys: pytest.CaptureFixture[str]) -> None:
    venue = FakeVenue()
    assert m19.main(["info"], transport=venue, environ={}) == 0
    info = json.loads(capsys.readouterr().out)
    assert "STOP_LOSS_LIMIT" in info["BTCUSDT"]["orderTypes"]
    assert [(m, p, h) for m, p, _, h in venue.calls] == [("GET", "/api/v3/exchangeInfo", {})]


# --- Fix 6: the host constant and the allowlist ---------------------------------------------


def test_the_allowlist_is_the_engines() -> None:
    assert m19.ALLOWED_HOSTS == hosts.ALLOWED_HOSTS == frozenset({"testnet.binance.vision"})
    assert m19.BASE == hosts.TESTNET_BASE


@pytest.mark.parametrize(
    "base",
    [
        "https://api.binance.com",
        "https://api1.binance.com",
        "https://api4.binance.com",
        "https://fapi.binance.com",
        "https://dapi.binance.com",
        "https://testnet.binancefuture.com",
        "http://testnet.binance.vision",
        "https://testnet.binance.vision:8443",
        "https://user@testnet.binance.vision",
        "https://testnet.binance.vision.evil.example",
    ],
)
def test_any_other_host_is_refused_before_a_socket_opens(
    monkeypatch: pytest.MonkeyPatch, base: str
) -> None:
    monkeypatch.setattr(m19, "BASE", base)
    venue = FakeVenue()
    client = m19.Client(venue, KEY, SECRET)
    with pytest.raises(m19.GuardError, match="only the Binance Spot Testnet"):
        client.call("GET", "/api/v3/account")
    with pytest.raises(m19.GuardError):
        m19.urllib_transport("GET", f"{base}/api/v3/account", {})
    assert venue.calls == []


def test_the_signature_and_key_go_only_to_signed_calls(venue: FakeVenue) -> None:
    run(venue)
    for method, path, params, headers in venue.calls:
        if (method, path) in m19.PUBLIC_ROUTES:
            assert headers == {} and "signature" not in params
        else:
            assert headers == {"X-MBX-APIKEY": KEY}
            assert {"timestamp", "recvWindow", "signature"} <= set(params)


# --- Fix 7: redirects are never followed ----------------------------------------------------


def test_a_redirect_stops_the_run_and_is_not_followed(venue: FakeVenue) -> None:
    venue.faults.append(
        fail_once("POST", "/api/v3/order", lambda v, p: (302, b""), when=case_is("T1"))
    )
    code, report, _ = run(venue)
    assert code == 1
    assert records(report, "STOP")[0]["error"] == "RedirectError"
    assert len(venue.placements()) == 1  # sent once, never re-sent elsewhere


def test_the_default_opener_never_follows_a_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    handlers = [h for h in m19._OPENER.handlers if isinstance(h, m19._RefuseRedirect)]
    assert len(handlers) == 1
    assert handlers[0].redirect_request() is None
    headers = Message()
    headers["Location"] = "https://api.binance.com/api/v3/account"

    def answer_302(request: Any, timeout: int) -> Any:
        raise urllib.error.HTTPError(request.full_url, 302, "Found", headers, io.BytesIO(b""))

    monkeypatch.setattr(m19._OPENER, "open", answer_302)
    status, _ = m19.urllib_transport("GET", "https://testnet.binance.vision/api/v3/account", {})
    assert status == 302
    with pytest.raises(m19.RedirectError):
        m19.Client(m19.urllib_transport, KEY, SECRET).call("GET", "/api/v3/account")


# --- Fix 8: method, path and parameter allowlists -------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "params"),
    [
        ("GET", "/sapi/v1/capital/config/getall", {}),
        ("POST", "/sapi/v1/capital/withdraw/apply", {}),
        ("POST", "/sapi/v1/asset/transfer", {}),
        ("POST", "/sapi/v1/margin/order", {}),
        ("POST", "/api/v3/order/oco", {}),
        ("POST", "/api/v3/orderList/oto", {}),
        ("GET", "/api/v3/myTrades", {"symbol": "BTCUSDT"}),
        ("PUT", "/api/v3/order", {}),
        ("DELETE", "/api/v3/openOrders", {"symbol": "BTCUSDT"}),
        ("POST", "/api/v3/order/test", {}),
    ],
)
def test_only_the_eight_routes_are_allowed(method: str, path: str, params: dict[str, str]) -> None:
    venue = FakeVenue()
    with pytest.raises(m19.GuardError, match="not an allowed route"):
        m19.Client(venue, KEY, SECRET).call(method, path, params)
    assert venue.calls == []


def test_the_route_list_is_exactly_section_11() -> None:
    assert set(m19.ROUTES) == {
        ("GET", "/api/v3/exchangeInfo"),
        ("GET", "/api/v3/ticker/price"),
        ("GET", "/api/v3/account"),
        ("GET", "/api/v3/openOrders"),
        ("GET", "/api/v3/order"),
        ("POST", "/api/v3/order"),
        ("DELETE", "/api/v3/order"),
        ("POST", "/api/v3/order/cancelReplace"),
    }


CID = "m19-20261224000000abcd-T2"
STOP = {
    "symbol": "BTCUSDT",
    "side": "SELL",
    "type": "STOP_LOSS_LIMIT",
    "timeInForce": "GTC",
    "quantity": "0.0002",
    "stopPrice": "99500",
    "price": "99400",
    "newClientOrderId": CID,
}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"sideEffectType": "MARGIN_BUY"}, "not allowed"),
        ({"isIsolated": "TRUE"}, "not allowed"),
        ({"icebergQty": "0.0001"}, "not allowed"),
        ({"trailingDelta": "100"}, "not allowed"),
        ({"side": "BUY"}, "side and type"),
        ({"type": "LIMIT"}, "side and type"),
        ({"type": "TAKE_PROFIT_LIMIT"}, "side and type"),
        ({"symbol": "ETHUSDT"}, "only BTCUSDT"),
        ({"timeInForce": "IOC"}, "GTC"),
        ({"newClientOrderId": "web_123"}, "client ID"),
        ({"newClientOrderId": "m19-20261224000000abcd-T3"}, "client ID"),
    ],
)
def test_order_parameters_are_allowlisted_per_type(change: dict[str, str], message: str) -> None:
    venue = FakeVenue()
    with pytest.raises(m19.GuardError, match=message):
        m19.Client(venue, KEY, SECRET).call("POST", "/api/v3/order", {**STOP, **change})
    assert venue.calls == []


def test_cancel_replace_must_be_stop_on_failure_to_a_stop() -> None:
    venue = FakeVenue()
    client = m19.Client(venue, KEY, SECRET)
    base = {
        **STOP,
        "newClientOrderId": "m19-20261224000000abcd-T5",
        "cancelReplaceMode": "STOP_ON_FAILURE",
        "cancelOrigClientOrderId": CID,
    }
    for change in ({"cancelReplaceMode": "ALLOW_FAILURE"}, {"type": "LIMIT"}, {"side": "BUY"}):
        with pytest.raises(m19.GuardError, match="STOP_ON_FAILURE"):
            client.call("POST", "/api/v3/order/cancelReplace", {**base, **change})
    assert venue.calls == []


# --- Fix 9: caps ----------------------------------------------------------------------------


@pytest.mark.parametrize("qty", ["21", "20.01", "19", "200"])
def test_the_buy_is_always_20_usdt(qty: str) -> None:
    buy = {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "type": "MARKET",
        "quoteOrderQty": qty,
        "newClientOrderId": "m19-20261224000000abcd-T1",
    }
    with pytest.raises(m19.GuardError, match="quoteOrderQty must be 20"):
        m19.Client(FakeVenue(), KEY, SECRET).call("POST", "/api/v3/order", buy)


def test_a_market_buy_by_quantity_is_refused() -> None:
    buy = {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "type": "MARKET",
        "quantity": "1",
        "newClientOrderId": "m19-20261224000000abcd-T1",
    }
    with pytest.raises(m19.GuardError, match="quantity"):
        m19.Client(FakeVenue(), KEY, SECRET).call("POST", "/api/v3/order", buy)


def test_the_ninth_placement_is_refused_before_sending() -> None:
    sent = {"n": 0}

    def refuse(method: str, url: str, headers: Any) -> tuple[int, bytes]:
        sent["n"] += 1
        return 400, b'{"code": -2010, "msg": "refused"}'

    client = m19.Client(refuse, KEY, SECRET)
    for _ in range(8):
        with pytest.raises(m19.VenueError):
            client.call("POST", "/api/v3/order", STOP)
    with pytest.raises(m19.GuardError, match="at most 8"):
        client.call("POST", "/api/v3/order", STOP)
    assert sent["n"] == 8 and client.placements == 8


def test_the_second_cancel_replace_is_refused() -> None:
    client = m19.Client(lambda m, u, h: (200, b"{}"), KEY, SECRET)
    params = {
        **STOP,
        "newClientOrderId": "m19-20261224000000abcd-T5",
        "cancelReplaceMode": "STOP_ON_FAILURE",
        "cancelOrigClientOrderId": CID,
    }
    client.call("POST", "/api/v3/order/cancelReplace", params)
    with pytest.raises(m19.GuardError, match="at most 1 cancel-replace"):
        client.call("POST", "/api/v3/order/cancelReplace", params)


# --- Fix 10: redacted output and the uncertain-status rule ----------------------------------


def test_output_never_holds_an_order_id_account_fields_or_the_key(venue: FakeVenue) -> None:
    code, report, _ = run(venue, EVERY)
    text = json.dumps(report)
    assert code == 0
    for forbidden in (
        KEY,
        SECRET,
        "signature",
        "orderId",
        "orderListId",
        "transactTime",
        "tradeId",
        "uid",
        "3141592",
        "makerCommission",
        "permissions",
        "accountType",
        "ETH",
        "selfTradePreventionMode",
    ):
        assert forbidden not in text, forbidden
    for order in venue.orders.values():
        assert f'"{order["orderId"]}"' not in text and f" {order['orderId']}," not in text
    t1 = records(report, "T1")[0]["response"]
    assert set(t1) <= m19.SAFE_KEYS
    assert set(t1["fills"][0]) == {"price", "qty", "commission", "commissionAsset"}


def test_redact_drops_unknown_fields_at_any_depth() -> None:
    raw = {
        "status": "NEW",
        "orderId": 5,
        "data": {"newOrderResponse": {"orderId": 6, "price": "1", "x": {"orderId": 7}}},
        "fills": [{"qty": "1", "tradeId": 8}],
    }
    assert m19.redact(raw) == {
        "status": "NEW",
        "data": {"newOrderResponse": {"price": "1"}},
        "fills": [{"qty": "1"}],
    }


def test_a_timeout_on_a_placement_is_never_resent_and_is_resolved_by_query(
    venue: FakeVenue,
) -> None:
    def placed_then_timeout(v: FakeVenue, p: dict[str, str]) -> tuple[int, bytes]:
        v.place(p)  # the venue took the order; the answer never arrived
        raise TimeoutError("timed out")

    venue.faults.append(fail_once("POST", "/api/v3/order", placed_then_timeout, when=case_is("T1")))
    sleeps: list[int] = []
    code, report, _ = run(venue, sleeps=sleeps)
    assert code == 0
    assert [p["newClientOrderId"][-2:] for p in venue.placements()].count("T1") == 1
    t1 = records(report, "T1")
    assert t1[0]["uncertain"] == {"error": "TransportError", "msg": "no answer (TimeoutError)"}
    assert t1[1]["uncertain_resolved"] == "found"
    assert sleeps == [3]


@pytest.mark.parametrize(
    "answer",
    [
        raise_(TimeoutError("timed out")),
        raise_(ConnectionResetError("reset")),
        lambda v, p: v.err(-1000, "An unknown error occurred.", 503),
        lambda v, p: v.err(-1007, "Timeout waiting for response; execution status unknown.", 408),
    ],
)
def test_a_placement_still_unknown_after_10_s_stops_the_run(
    venue: FakeVenue, answer: Callable[[FakeVenue, dict[str, str]], tuple[int, bytes]]
) -> None:
    venue.faults.append(fail_once("POST", "/api/v3/order", answer, when=case_is("T1")))
    sleeps: list[int] = []
    code, report, _ = run(venue, sleeps=sleeps)
    assert code == 1
    assert len(venue.placements()) == 1  # never re-sent
    assert sleeps == [3, 3, 4]
    assert "not re-sent" in records(report, "STOP")[0]["msg"]
    assert cleanup(report)["result"] == "clean"


# --- Fix 11: the section 11.3 grep ----------------------------------------------------------


def test_the_probe_holds_no_wallet_or_leverage_words() -> None:
    pattern = re.compile(r"sapi|withdraw|margin|futures|fapi|transfer|api\.binance\.com", re.I)
    files = [p for p in (REPO / "spikes" / "m19").rglob("*") if p.is_file()]
    assert SCRIPT in files
    for path in files:
        if path.suffix == ".pyc":
            continue
        hits = pattern.findall(path.read_text(encoding="utf-8"))
        assert hits == [], f"{path.name}: {hits}"


# --- Values ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "step", "expected"),
    [
        ("99512.345", "0.01", "99512.34"),
        ("0.000199999", "0.00001", "0.00019"),
        ("123", "10", "120"),
        ("0.00000999", "0.00001", "0"),
    ],
)
def test_round_down_and_format(value: str, step: str, expected: str) -> None:
    assert m19.fmt(m19.round_down(Decimal(value), Decimal(step))) == expected


def test_p0_stops_when_20_usdt_is_not_above_min_notional(venue: FakeVenue) -> None:
    original = venue.symbol_info

    def strict() -> dict[str, Any]:
        info = original()
        info["filters"][2]["minNotional"] = "20"
        return info

    venue.symbol_info = strict  # type: ignore[method-assign]
    code, report, _ = run(venue)
    assert code == 1 and venue.placements() == []
    assert "minNotional" in records(report, "STOP")[0]["msg"]


def test_p0_stops_when_prices_fall_outside_percent_price_by_side(venue: FakeVenue) -> None:
    original = venue.symbol_info

    def narrow() -> dict[str, Any]:
        info = original()
        info["filters"][3]["askMultiplierUp"] = "1.001"
        return info

    venue.symbol_info = narrow  # type: ignore[method-assign]
    code, report, _ = run(venue)
    assert code == 1 and venue.placements() == []
    assert "PERCENT_PRICE_BY_SIDE" in records(report, "STOP")[0]["msg"]


# --- Review of 25 Dec 2026: key characters, exact refusals, answer shapes, T5, sell-back cap ---

CR_KEY = KEY + "\r\n"


@pytest.mark.parametrize("name", ["BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_SECRET"])
@pytest.mark.parametrize("bad", ["\r", "\n", "\r\n", " ", "\t", "\x00", "é"])
@pytest.mark.parametrize("command", [["check"], ["probe", "--case", MINIMUM]])
def test_a_key_with_a_line_break_is_refused_and_never_printed(
    name: str, bad: str, command: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    venue = FakeVenue()
    env = {**ENV, name: ENV[name] + bad}
    assert m19.main(command, transport=venue, environ=env) == 1
    out = capsys.readouterr()
    assert venue.calls == []  # refused before any request
    assert name in out.err and "not shown" in out.err
    for text in (out.out, out.err):
        assert KEY not in text and SECRET not in text


def test_the_client_refuses_a_key_with_a_line_break() -> None:
    with pytest.raises(m19.UsageError) as caught:
        m19.Client(FakeVenue(), CR_KEY, SECRET)
    assert KEY not in str(caught.value)


@pytest.mark.parametrize("command", [["check"], ["probe", "--case", MINIMUM]])
def test_an_error_that_quotes_the_key_is_never_printed(
    command: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    def leaky(method: str, url: str, headers: Any) -> tuple[int, bytes]:
        if "X-MBX-APIKEY" in headers:
            raise ValueError(f"Invalid header value {headers['X-MBX-APIKEY']!r}")
        return FakeVenue()(method, url, headers)

    code = m19.main(command, transport=leaky, environ=ENV, sleep=lambda s: None)
    out = capsys.readouterr()
    assert code == 1
    for text in (out.out, out.err):
        assert KEY not in text and SECRET not in text


IMMEDIATE_TRIGGER = ["Order would trigger immediately.", "Stop price would trigger immediately."]


@pytest.mark.parametrize("msg", IMMEDIATE_TRIGGER)
def test_t4_accepts_both_immediate_trigger_texts(venue: FakeVenue, msg: str) -> None:
    venue.faults.append(
        fail_once("POST", "/api/v3/order", lambda v, p: v.err(-2010, msg), when=case_is("T4"))
    )
    code, report, _ = run(venue)
    assert code == 0 and records(report, "STOP") == []
    t4 = records(report, "T4")[0]
    assert (t4["code"], t4["msg"], t4["order_created"]) == (-2010, msg, False)
    assert cleanup(report)["result"] == "clean"


@pytest.mark.parametrize("msg", IMMEDIATE_TRIGGER)
def test_is_stop_refusal_excludes_both_immediate_trigger_texts(msg: str) -> None:
    assert not m19.is_stop_refusal(m19.VenueError(400, -2010, msg))
    other = "Stop loss orders are not supported for this symbol."
    assert m19.is_stop_refusal(m19.VenueError(400, -2010, other))


@pytest.mark.parametrize("msg", IMMEDIATE_TRIGGER)
@pytest.mark.parametrize(("status", "code"), [(400, -2011), (400, -1013), (500, -2010)])
def test_t4_needs_http_400_and_code_2010_with_either_text(
    venue: FakeVenue, status: int, code: int, msg: str
) -> None:
    venue.faults.append(
        fail_once(
            "POST", "/api/v3/order", lambda v, p: v.err(code, msg, status), when=case_is("T4")
        )
    )
    result, report, _ = run(venue)
    assert result == 1 and len(records(report, "STOP")) == 1
    # Never recorded as the expected refusal (a 5xx is recorded as uncertain instead).
    assert not any("order_created" in r for r in records(report, "T4"))
    assert not any(p["newClientOrderId"].endswith("-T2") for p in venue.placements())
    assert cleanup(report)["result"] == "clean"


@pytest.mark.parametrize(
    "msg", ["Account has insufficient balance for requested action.", "Duplicate order sent."]
)
def test_t4_tolerates_only_the_immediate_trigger_message(venue: FakeVenue, msg: str) -> None:
    venue.faults.append(
        fail_once("POST", "/api/v3/order", lambda v, p: v.err(-2010, msg), when=case_is("T4"))
    )
    code, report, _ = run(venue)
    assert code == 1 and records(report, "T4") == []
    assert records(report, "STOP")[0]["msg"] == msg
    assert not any(p["newClientOrderId"].endswith("-T2") for p in venue.placements())
    assert cleanup(report)["result"] == "clean"


@pytest.mark.parametrize(
    ("code", "msg"),
    [
        (-2010, "Account has insufficient balance for requested action."),
        (-2010, "Stop price would trigger immediately."),
        (-2011, "Duplicate order sent."),
    ],
)
def test_t8_tolerates_only_the_duplicate_message(venue: FakeVenue, code: int, msg: str) -> None:
    def refuse_the_repeat(v: FakeVenue, m: str, path: str, p: dict[str, str]) -> Any:
        if (
            (m, path) == ("POST", "/api/v3/order")
            and p.get("newClientOrderId", "").endswith("-T2")
            and v.open_m19()
        ):
            return v.err(code, msg)
        return None

    venue.faults.append(refuse_the_repeat)
    result, report, _ = run(venue, EVERY)
    assert result == 1 and records(report, "T8") == []
    assert records(report, "STOP")[0]["msg"] == msg
    assert cleanup(report)["result"] == "clean" and venue.open_m19() == []


def test_t6_first_cancel_refused_while_the_stop_still_rests_stops_the_run(
    venue: FakeVenue,
) -> None:
    venue.faults.append(
        fail_once(
            "DELETE",
            "/api/v3/order",
            lambda v, p: v.err(-2011, "Unknown order sent."),
            when=case_is("T2"),
        )
    )
    code, report, _ = run(venue)
    assert code == 1
    assert "status is NEW" in records(report, "STOP")[0]["msg"]
    assert report["findings"] == []  # never recorded as "triggered"
    assert cleanup(report)["R1_cancelled"] and venue.open_m19() == []
    assert cleanup(report)["result"] == "clean"


def test_t6_first_cancel_refused_after_a_trigger_is_a_finding(venue: FakeVenue) -> None:
    def trigger_first(v: FakeVenue, p: dict[str, str]) -> tuple[int, bytes]:
        v.trigger(p["origClientOrderId"])
        return v.cancel(p["origClientOrderId"])

    venue.faults.append(fail_once("DELETE", "/api/v3/order", trigger_first, when=case_is("T2")))
    code, report, _ = run(venue)
    assert code == 0
    assert "T6: the stop had triggered before the cancel" in report["findings"]
    assert records(report, "T6")[0]["order"]["status"] == "FILLED"


@pytest.mark.parametrize(
    ("code", "msg"),
    [
        (-2011, "Order was not canceled due to cancel restrictions."),
        (-1021, "Timestamp for this request is outside of the recvWindow."),
    ],
)
def test_t6_first_cancel_tolerates_no_other_error(venue: FakeVenue, code: int, msg: str) -> None:
    venue.faults.append(
        fail_once("DELETE", "/api/v3/order", lambda v, p: v.err(code, msg), when=case_is("T2"))
    )
    result, report, _ = run(venue)
    assert result == 1 and records(report, "STOP")[0]["msg"] == msg
    assert cleanup(report)["result"] == "clean" and venue.open_m19() == []


@pytest.mark.parametrize(
    ("code", "msg"),
    [
        (-2011, "Order was not canceled due to cancel restrictions."),
        (-1021, "Timestamp for this request is outside of the recvWindow."),
        (-1003, "Too many requests."),
    ],
)
def test_t6_repeat_cancel_tolerates_only_unknown_order(
    venue: FakeVenue, code: int, msg: str
) -> None:
    def second_delete(v: FakeVenue, m: str, path: str, p: dict[str, str]) -> Any:
        cid = p.get("origClientOrderId", "")
        if (m, path) == ("DELETE", "/api/v3/order") and v.orders.get(cid, {}).get(
            "status"
        ) == "CANCELED":
            return v.err(code, msg)
        return None

    venue.faults.append(second_delete)
    result, report, _ = run(venue)
    assert result == 1 and records(report, "STOP")[0]["msg"] == msg
    assert all("repeat_cancel" not in r for r in records(report, "T6"))
    assert cleanup(report)["result"] == "clean"


@pytest.mark.parametrize("body", [{}, {"orders": []}, "[]", [1, 2], [None], None])
def test_a_200_from_open_orders_that_is_not_a_list_is_never_no_orders(
    venue: FakeVenue, body: Any
) -> None:
    venue.faults.append(fail_once("GET", "/api/v3/openOrders", lambda v, p: v.ok(body)))
    code, report, _ = run(venue)
    assert code == 1 and venue.placements() == []
    assert "openOrders did not answer with a list" in records(report, "STOP")[0]["msg"]


def test_a_200_from_open_orders_that_is_not_a_list_fails_the_cleanup(venue: FakeVenue) -> None:
    def from_the_cleanup(v: FakeVenue, m: str, path: str, p: dict[str, str]) -> Any:
        if (m, path) == ("GET", "/api/v3/openOrders") and v.orders:
            return v.ok({})
        return None

    venue.faults.append(from_the_cleanup)
    code, report, err = run(venue, "T1,T7")
    assert code == 2 and cleanup(report)["result"] == "CLEANUP REQUIRED"
    assert "CLEANUP REQUIRED: m19-" in err


def test_check_never_reads_a_non_list_as_no_orders(capsys: pytest.CaptureFixture[str]) -> None:
    venue = FakeVenue()
    venue.faults.append(fail_once("GET", "/api/v3/openOrders", lambda v, p: v.ok({})))
    assert m19.main(["check"], transport=venue, environ=ENV) == 1
    out = capsys.readouterr()
    assert out.out == "" and "openOrders did not answer with a list" in out.err


@pytest.mark.parametrize("body", [[], {"balances": {}}, {"balances": [1]}, {}])
def test_an_account_answer_without_a_balances_list_stops(venue: FakeVenue, body: Any) -> None:
    venue.faults.append(fail_once("GET", "/api/v3/account", lambda v, p: v.ok(body)))
    code, report, _ = run(venue)
    assert code == 1 and venue.placements() == []
    assert "balances list" in records(report, "STOP")[0]["msg"]


def _cancel_replace_lost(*, venue_did_it: bool) -> Fault:
    def answer(v: FakeVenue, p: dict[str, str]) -> tuple[int, bytes]:
        if venue_did_it:
            v.handle("POST", "/api/v3/order/cancelReplace", p)
        raise TimeoutError("timed out")

    return fail_once("POST", "/api/v3/order/cancelReplace", answer)


def test_t5_keeps_tracking_the_new_stop_after_a_lost_answer(venue: FakeVenue) -> None:
    venue.faults.append(_cancel_replace_lost(venue_did_it=True))
    code, report, _ = run(venue, EVERY)
    assert code == 0 and report["findings"] == []
    t5 = records(report, "T5")
    assert t5[1]["uncertain_resolved"] == "found"
    # T6 cancels the T5 stop, not T2's (already cancelled by the cancel-replace).
    t6 = records(report, "T6")[0]
    assert t6["client_id"].endswith("-T5") and t6["cancel"]["status"] == "CANCELED"
    assert cleanup(report)["result"] == "clean" and venue.open_m19() == []


def test_t5_lost_answer_with_no_new_stop_tracks_t2_and_cleans_up(venue: FakeVenue) -> None:
    venue.faults.append(_cancel_replace_lost(venue_did_it=False))
    code, report, _ = run(venue, EVERY)
    assert code == 1 and "not re-sent" in records(report, "STOP")[0]["msg"]
    tracked = [r for r in records(report, "T5") if "tracked" in r]
    assert tracked[0]["tracked"].endswith("-T2") and tracked[0]["order"]["status"] == "NEW"
    assert [c[-2:] for c in cleanup(report)["R1_cancelled"]] == ["T2"]
    assert cleanup(report)["result"] == "clean" and venue.open_m19() == []


def test_t5_new_stop_found_already_filled_is_not_tracked_as_open(venue: FakeVenue) -> None:
    def did_it_then_filled(v: FakeVenue, p: dict[str, str]) -> tuple[int, bytes]:
        v.handle("POST", "/api/v3/order/cancelReplace", p)
        v.trigger(p["newClientOrderId"])
        raise TimeoutError("timed out")

    venue.faults.append(fail_once("POST", "/api/v3/order/cancelReplace", did_it_then_filled))
    code, report, _ = run(venue, EVERY)
    assert code == 1 and "T5: the new stop is FILLED" in records(report, "STOP")[0]["msg"]
    assert records(report, "T6") == []


def _sells(venue: FakeVenue) -> list[Decimal]:
    return [
        Decimal(p["quantity"])
        for p in venue.placements()
        if (p["side"], p["type"]) == ("SELL", "MARKET")
    ]


def _buys(venue: FakeVenue) -> Decimal:
    return sum(
        (Decimal(o["executedQty"]) for o in venue.orders.values() if o["side"] == "BUY"),
        Decimal(0),
    )


def test_the_sell_back_never_sells_btc_the_run_did_not_buy(venue: FakeVenue) -> None:
    def deposit(v: FakeVenue, p: dict[str, str]) -> None:
        v.btc_free += Decimal("0.005")  # BTC arriving from elsewhere during the run

    venue.faults.append(fail_once("POST", "/api/v3/order", deposit, when=case_is("T2")))
    code, report, err = run(venue)
    assert code == 2 and "CLEANUP REQUIRED" in err
    sold = records(report, "T7")[0]["sold"]
    assert Decimal(sold["capped_from"]) > Decimal(sold["cap"])
    assert sum(_sells(venue), Decimal(0)) <= _buys(venue)
    assert venue.btc_free >= Decimal("0.01000") + Decimal("0.005") - Decimal("0.00001")


@pytest.mark.parametrize("cases", [MINIMUM, EVERY])
def test_every_sale_together_stays_within_what_was_bought(venue: FakeVenue, cases: str) -> None:
    code, _, _ = run(venue, cases)
    assert code == 0
    assert sum(_sells(venue), Decimal(0)) <= _buys(venue)


def test_a_sale_with_a_lost_answer_is_counted_and_never_sold_again(venue: FakeVenue) -> None:
    def sold_then_timeout(v: FakeVenue, p: dict[str, str]) -> tuple[int, bytes]:
        v.place(p)
        raise TimeoutError("timed out")

    venue.faults.append(fail_once("POST", "/api/v3/order", sold_then_timeout, when=case_is("T7")))
    code, report, _ = run(venue)
    assert code == 0 and len(_sells(venue)) == 1
    assert "skipped" in cleanup(report)["R2"]
