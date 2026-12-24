"""S4-12 Part A: classification (ADR-011 R5), the client's read-only views and the schedule (R4).

The database half (recording, L2 for one account, the trace view, the runner end to end) is in
``db/tests/test_reconciliation.py``.
"""

from __future__ import annotations

import ast
import json
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import pytest
from hypothesis import given
from hypothesis import strategies as st

from engine.execution import hosts
from engine.execution.client import (
    ExchangeError,
    OutcomeUnknownError,
    Response,
    TestnetClient,
    TransportError,
)
from engine.reconcile.classify import (
    FEE_TOLERANCE,
    IN_FLIGHT,
    Baseline,
    ExchangeView,
    Fill,
    LiveOrder,
    OurView,
    SeenTrade,
    classify,
    expected_balances,
)
from engine.reconcile.runner import Schedule

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
EARLIER = NOW - timedelta(minutes=1)
STEPS = {
    "BTC/USDT": Decimal("0.00001"),
    "ETH/USDT": Decimal("0.0001"),
    "BNB/USDT": Decimal("0.001"),
}
BALANCES = {
    "BTC": Decimal("1.00000"),
    "ETH": Decimal("2.0000"),
    "BNB": Decimal("3.000"),
    "USDT": Decimal("1000.00000000"),
}


def ours(**changes: Any) -> OurView:
    base = OurView(
        live_orders=(),
        issued_client_ids=frozenset({"OURS1"}),
        order_ids={"9001": "OURS1"},
        recorded_trades=frozenset({("9001", "7001")}),
        fills_since_baseline=(),
        baseline=Baseline(dict(BALANCES), EARLIER),
    )
    return replace(base, **changes)


def seen(**changes: Any) -> ExchangeView:
    base = ExchangeView(
        open_client_ids={},
        trades=(SeenTrade("BTC/USDT", "7001", "9001", EARLIER),),
        balances=dict(BALANCES),
        step_sizes=STEPS,
        read_at=NOW,
    )
    return replace(base, **changes)


def kinds(result: Any) -> list[tuple[str, bool]]:
    return [(d.kind, d.explained) for d in result.differences]


# The scenario table (ticket "Tests"; ADR-011 consequences) -------------------------------------


def test_clean() -> None:
    result = classify(ours(), seen(), NOW)
    assert (result.outcome, kinds(result)) == ("clean", [])


def test_r5b_an_open_order_we_never_issued_is_unexplained() -> None:
    result = classify(ours(), seen(open_client_ids={"NOT-OURS": "ETH/USDT"}), NOW)
    assert (result.outcome, kinds(result)) == ("unexplained", [("unknown_order", False)])


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (timedelta(seconds=0), ("explained", [("in_flight_order", True)])),
        (IN_FLIGHT - timedelta(microseconds=1), ("explained", [("in_flight_order", True)])),
        (IN_FLIGHT, ("unexplained", [("missing_order", False)])),  # 10 s: no longer in flight
        (timedelta(hours=1), ("unexplained", [("missing_order", False)])),
    ],
)
def test_r5a_r5b_our_order_missing_from_the_exchange_by_age(
    age: timedelta, expected: tuple[str, list[tuple[str, bool]]]
) -> None:
    live = (LiveOrder("OURS1", "BTC/USDT", NOW - age),)
    result = classify(ours(live_orders=live), seen(), NOW)
    assert (result.outcome, kinds(result)) == expected


def test_our_live_order_shown_open_is_clean() -> None:
    live = (LiveOrder("OURS1", "BTC/USDT", EARLIER),)
    result = classify(ours(live_orders=live), seen(open_client_ids={"OURS1": "BTC/USDT"}), NOW)
    assert result.outcome == "clean"


def test_r5b_a_fill_we_have_no_order_for_is_unexplained() -> None:
    trades = (SeenTrade("ETH/USDT", "1", "5555", EARLIER),)
    result = classify(ours(), seen(trades=trades), NOW)
    assert kinds(result) == [("fill_without_order", False)]


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (timedelta(seconds=3), [("in_flight_fill", True)]),
        (IN_FLIGHT, [("unrecorded_fill", False)]),
    ],
)
def test_r5a_r5b_a_fill_of_ours_not_yet_recorded_by_age(
    age: timedelta, expected: list[tuple[str, bool]]
) -> None:
    trades = (SeenTrade("BTC/USDT", "7002", "9001", NOW - age),)
    result = classify(ours(), seen(trades=trades), NOW)
    # A young trade also marks its assets in flight; balances are unchanged, so only the fill shows
    assert kinds(result) == expected


@pytest.mark.parametrize(
    ("asset", "difference", "expected"),
    [
        ("USDT", FEE_TOLERANCE, ("explained", "balance_rounding", True)),  # at the tolerance
        ("USDT", -FEE_TOLERANCE, ("explained", "balance_rounding", True)),
        ("USDT", Decimal("2E-8"), ("unexplained", "balance_difference", False)),  # above it
        ("BTC", Decimal("0.00001"), ("explained", "balance_rounding", True)),  # one step size
        ("BTC", Decimal("0.00002"), ("unexplained", "balance_difference", False)),
        ("BNB", Decimal("-0.001"), ("explained", "balance_rounding", True)),
        ("BNB", Decimal("-0.0011"), ("unexplained", "balance_difference", False)),
    ],
)
def test_r5a_fee_and_step_rounding_at_and_above_the_tolerance(
    asset: str, difference: Decimal, expected: tuple[str, str, bool]
) -> None:
    balances = dict(BALANCES)
    balances[asset] += difference
    result = classify(ours(), seen(balances=balances), NOW)
    outcome, kind, explained = expected
    assert result.outcome == outcome
    assert [(d.kind, d.subject, d.explained) for d in result.differences] == [
        (kind, asset, explained)
    ]
    assert result.differences[0].detail == {"difference": format(difference, "f")}


def test_r5b_a_missing_balance_is_unexplained() -> None:
    balances = {k: v for k, v in BALANCES.items() if k != "ETH"}  # the exchange shows no ETH
    result = classify(ours(), seen(balances=balances), NOW)
    assert (result.outcome, kinds(result)) == ("unexplained", [("balance_difference", False)])


def test_a_recorded_fill_since_the_baseline_explains_the_balance_move() -> None:
    fill = Fill(
        "BTC/USDT", "buy", Decimal("0.5"), Decimal("50000"), Decimal("0.0005"), "BNB", EARLIER
    )
    balances = dict(BALANCES)
    balances["BTC"] += Decimal("0.5")
    balances["USDT"] -= Decimal("25000")
    balances["BNB"] -= Decimal("0.0005")
    result = classify(ours(fills_since_baseline=(fill,)), seen(balances=balances), NOW)
    assert result.outcome == "clean"


def test_a_large_difference_while_a_trade_is_in_flight_is_explained() -> None:
    young = (SeenTrade("ETH/USDT", "8", "9001", NOW - timedelta(seconds=2)),)
    balances = dict(BALANCES)
    balances["ETH"] += Decimal("1")  # the trade moved the balance; its fill is not recorded yet
    result = classify(
        ours(recorded_trades=frozenset({("9001", "7001"), ("9001", "8")})),
        seen(trades=(*seen().trades, *young), balances=balances),
        NOW,
    )
    assert (result.outcome, kinds(result)) == ("explained", [("balance_in_flight", True)])


def test_the_first_run_confirms_balances_and_compares_none() -> None:
    balances = {"BTC": Decimal("5"), "USDT": Decimal("1")}
    result = classify(ours(baseline=None), seen(balances=balances), NOW)
    assert result.outcome == "clean"
    assert result.balances == {
        "BTC": Decimal("5"),
        "ETH": Decimal(0),
        "BNB": Decimal(0),
        "USDT": Decimal("1"),
    }


def test_restart_mid_order_an_old_order_neither_open_nor_terminal_is_unexplained() -> None:
    """After a restart the runner first applies each live order's exchange state (S4-10); one
    that is still live in our rows but not open on the exchange after 10 s is a difference."""
    live = (LiveOrder("OURS1", "BTC/USDT", NOW - timedelta(minutes=5)),)
    assert classify(ours(live_orders=live), seen(), NOW).outcome == "unexplained"


def test_assets_outside_the_three_pairs_are_not_compared() -> None:
    balances = {**BALANCES, "XRP": Decimal("12345")}
    assert classify(ours(), seen(balances=balances), NOW).outcome == "clean"


def test_expected_balances_known_answer() -> None:
    fills = (
        Fill(
            "BTC/USDT", "buy", Decimal("0.1"), Decimal("50000"), Decimal("0.0001"), "BTC", EARLIER
        ),
        Fill(
            "ETH/USDT", "sell", Decimal("1"), Decimal("3000.5"), Decimal("3.0005"), "USDT", EARLIER
        ),
    )
    got = expected_balances(Baseline(dict(BALANCES), EARLIER), fills)
    assert got == {
        "BTC": Decimal("1.09990"),
        "ETH": Decimal("1.0000"),
        "BNB": Decimal("3.000"),
        "USDT": Decimal("1000.00000000")
        - Decimal("5000.0")
        + Decimal("3000.5")
        - Decimal("3.0005"),
    }


@given(
    st.decimals(min_value=Decimal("-10"), max_value=Decimal("10"), places=8, allow_nan=False),
)
def test_property_decimal_only_and_the_tolerance_decides(difference: Decimal) -> None:
    balances = dict(BALANCES)
    balances["USDT"] += difference
    result = classify(ours(), seen(balances=balances), NOW)
    assert all(isinstance(v, Decimal) for v in result.balances.values())
    if difference == 0:
        assert result.outcome == "clean"
    elif abs(difference) <= FEE_TOLERANCE:
        assert result.outcome == "explained"
    else:
        assert result.outcome == "unexplained"


def test_differences_carry_no_identifier() -> None:
    result = classify(ours(), seen(open_client_ids={"NOT-OURS": "ETH/USDT"}), NOW)
    record = json.dumps([d.as_record() for d in result.differences])
    assert "NOT-OURS" not in record and "9001" not in record


# R3 and A0: the reconciler never reads Freqtrade's database and never reaches a placing module --


RECONCILE = Path(__file__).resolve().parents[1] / "reconcile"


def _imports() -> set[str]:
    names: set[str] = set()
    for path in RECONCILE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module)
                names |= {f"{node.module}.{a.name}" for a in node.names}
    return names


def test_r3_and_a0_the_reconciler_imports_no_placer_and_no_freqtrade_database() -> None:
    names = _imports()
    assert not any(n.startswith("engine.execution.lifecycle") for n in names)
    assert not any(n.split(".")[0] in {"freqtrade", "sqlite3"} for n in names)
    source = "".join(p.read_text(encoding="utf-8") for p in RECONCILE.rglob("*.py"))
    assert ".place(" not in source and ".amend_quantity(" not in source
    assert ".cancel(" not in source


# The client's read-only views ------------------------------------------------------------------


@dataclass
class ReadExchange:
    answers: dict[str, Any] = field(default_factory=dict)
    script: list[str] = field(default_factory=list)
    requests: list[tuple[str, str, dict[str, str]]] = field(default_factory=list)

    def __call__(self, method: str, url: str, headers: Mapping[str, str], timeout: int) -> Response:
        hosts.require_allowed(url)
        parts = urlsplit(url)
        params = dict(parse_qsl(parts.query))
        self.requests.append((method, parts.path, params))
        assert method == "GET"  # the reconciler only reads
        if self.script and self.script.pop(0) == "timeout":
            raise TransportError("TimeoutError")
        return Response(200, {}, json.dumps(self.answers[parts.path]).encode())


def reader(exchange: ReadExchange, **kwargs: Any) -> TestnetClient:
    return TestnetClient(
        "test-key",
        "test-secret",
        transport=exchange,
        clock_ms=lambda: 1_700_000_000_000,
        sleep_ms=lambda _ms: None,
        **kwargs,
    )


def test_balances_are_free_plus_locked_exactly() -> None:
    exchange = ReadExchange(
        answers={
            "/api/v3/account": {
                "balances": [
                    {"asset": "BTC", "free": "0.10000000", "locked": "0.00100000"},
                    {"asset": "USDT", "free": "100.1", "locked": "0"},
                ]
            }
        }
    )
    assert reader(exchange).balances() == {"BTC": Decimal("0.101"), "USDT": Decimal("100.1")}
    assert "signature" in exchange.requests[0][2]


def test_a_doubly_reported_asset_is_refused() -> None:
    twice = [{"asset": "BTC", "free": "1", "locked": "0"}] * 2
    exchange = ReadExchange(answers={"/api/v3/account": {"balances": twice}})
    with pytest.raises(Exception, match="reported twice"):
        reader(exchange).balances()


def test_step_sizes_come_from_lot_size_unsigned() -> None:
    def symbol(name: str, step: str) -> dict[str, Any]:
        return {"symbol": name, "filters": [{"filterType": "LOT_SIZE", "stepSize": step}]}

    exchange = ReadExchange(
        answers={
            "/api/v3/exchangeInfo": {
                "symbols": [
                    symbol("BTCUSDT", "0.00001000"),
                    symbol("ETHUSDT", "0.00010000"),
                    symbol("BNBUSDT", "0.00100000"),
                ]
            }
        }
    )
    assert reader(exchange).step_sizes() == STEPS
    assert "signature" not in exchange.requests[0][2]  # a public endpoint: no key material


def test_trades_keep_millisecond_time_and_the_order_id() -> None:
    exchange = ReadExchange(
        answers={"/api/v3/myTrades": [{"id": 7, "orderId": 9001, "time": 1765800000123}]}
    )
    (trade,) = reader(exchange).trades("BTC/USDT", NOW)
    assert (trade.trade_id, trade.exchange_order_id) == ("7", "9001")
    assert trade.at == datetime(2025, 12, 15, 12, 0, 0, 123000, tzinfo=UTC)
    assert exchange.requests[0][2]["startTime"] == str(int(NOW.timestamp()) * 1000)


def test_an_unanswered_read_is_outcome_unknown_never_empty() -> None:
    exchange = ReadExchange(answers={"/api/v3/openOrders": []}, script=["timeout"] * 4)
    with pytest.raises(OutcomeUnknownError):
        reader(exchange).open_orders("BTC/USDT")


# R4: the schedule ---------------------------------------------------------------------------


def test_r4_runs_on_start_on_every_tick_and_at_once_on_a_fill() -> None:
    stop = threading.Event()
    done: list[str] = []
    schedule = Schedule(done.append)
    schedule.on_fill()  # a fill event before the first tick

    def wait(_timeout: float | None = None) -> bool:
        return schedule._fill.is_set()

    schedule._fill.wait = wait  # type: ignore[method-assign, assignment]
    schedule.serve(stop, ticks=2)
    assert done == ["start", "fill", "timer"]


def test_a_failing_run_does_not_stop_the_schedule() -> None:
    calls: list[str] = []

    def failing(trigger: str) -> None:
        calls.append(trigger)
        raise OutcomeUnknownError("exchange down")

    schedule = Schedule(failing)

    def never(_timeout: float | None = None) -> bool:
        return False

    schedule._fill.wait = never  # type: ignore[method-assign, assignment]
    schedule.serve(threading.Event(), ticks=2)
    assert calls == ["start", "timer", "timer"]


def test_r3_a_failed_run_logs_its_error_type(caplog: pytest.LogCaptureFixture) -> None:
    def failing(_trigger: str) -> None:
        raise OutcomeUnknownError("exchange down")

    schedule = Schedule(failing)

    def never(_timeout: float | None = None) -> bool:
        return False

    schedule._fill.wait = never  # type: ignore[method-assign, assignment]
    with caplog.at_level("WARNING", logger="engine.reconcile"):
        schedule.serve(threading.Event(), ticks=0)
    assert "error_type=OutcomeUnknownError" in caplog.text
    assert "trigger=start" in caplog.text


def test_the_free_balance_leaves_out_what_open_orders_hold() -> None:
    row = {"asset": "USDT", "free": "100.10", "locked": "50"}
    exchange = ReadExchange(answers={"/api/v3/account": {"balances": [row]}})
    assert reader(exchange).free_balance("USDT") == Decimal("100.10")
    assert reader(exchange).free_balance("BNB") == 0
    assert {method for method, *_ in exchange.requests} == {"GET"}


@pytest.mark.parametrize("answer", [[], {}, {"balances": [{"asset": "USDT", "free": "1"}] * 2}])
def test_an_unclear_free_balance_is_refused(answer: object) -> None:
    exchange = ReadExchange(answers={"/api/v3/account": answer})
    with pytest.raises(ExchangeError):
        reader(exchange).free_balance("USDT")
