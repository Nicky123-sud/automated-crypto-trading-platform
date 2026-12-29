"""S4-04 Part A (#62): the pre-trade checks, every refusal path, boundaries and properties.

No owner-approved exposure-cap values exist, so production refuses every entry; these tests set
the gate stub and synthetic caps only to reach the later checks. None of these values is a
proposal for a real cap or stop bound.
"""

from __future__ import annotations

import ast
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from risk_signing import PAPER, TEST_KEY, paper, signing_client
from riskengine import app as service
from riskengine import pipeline
from riskengine.capital import CapitalState
from riskengine.checks import (
    MIN_FEE_RATE,
    Exposure,
    ExposureCaps,
    PreTrade,
    StopBounds,
    steps,
)
from riskengine.contracts import ApprovalRequest
from riskengine.daily_loss import Daily, StartOfDay
from riskengine.gate import GateConfig, GateInputs
from riskengine.gate import evaluate as evaluate_gate
from riskengine.halt import Halt
from riskengine.limits import CEILINGS, Values
from riskengine.pipeline import Capital
from riskengine.reconciliation import Reconciliation

from tradecore.money import MoneyError, SymbolRules

# S4-06 Part A: with every gate threshold unset and no input wired, the production gate refuses
# with each check's reason (riskengine.gate); the old single "permission_gate_not_implemented" is
# gone.
GATE_REFUSES = evaluate_gate(GateConfig(), GateInputs())
GATE = "<the production gate refusal>"

# S4-12: a fresh, clean reconciliation, so these tests reach the checks after it.
RECONCILED = Reconciliation(
    datetime(2026, 12, 15, tzinfo=UTC), "clean", datetime(2026, 12, 15, tzinfo=UTC)
)

D = Decimal
NOT_HALTED = Halt(False, None, False, None)
EQUITY = D("10000")
RULES = SymbolRules("BTC/USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))
BOUNDS = StopBounds(D("0.01"), D("0.05"))
OPEN = Exposure({})
ROOMY = ExposureCaps(D("1"), D("1"))  # synthetic: reaches the later checks only


def body(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "request_id": str(uuid.uuid4()),
        "account_id": str(uuid.uuid4()),
        "strategy": "ema_rsi_trend",
        "config_version": "v1.0.0",
        "symbol": "BTC/USDT",
        "side": "buy",
        "entry_price": "64000.00",
        "stop_price": "63000.00",
        "signal_ts": "2026-12-09T00:00:00+00:00",
    }
    fields.update(overrides)
    return fields


def capital(equity: Decimal | None = EQUITY) -> Capital:
    """Starting capital equal to the equity (or 10000 when unknown); the floor 10% below it."""
    base = EQUITY if equity is None else equity
    return Capital(CapitalState(base, base * D("0.9"), base), equity)


def good_day(start: Decimal = EQUITY, *, paused: bool = False) -> Daily:
    taken = datetime(2026, 12, 9, 0, 0, 30, tzinfo=UTC)
    return Daily(taken.date(), StartOfDay(start, taken), paused=paused)


def ready(**changes: Any) -> PreTrade:
    """Every input present and synthetic caps, so a sound request is approved."""
    fields: dict[str, Any] = {
        "risk_per_trade": D("0.005"),
        "stop_bounds": BOUNDS,
        "rules": {"BTC/USDT": RULES},
        "exposure": OPEN,
        "caps": ROOMY,
        "gate_stub_pass": True,
    }
    fields.update(changes)
    return PreTrade(**fields)


def decide(pre: PreTrade | None, equity: Decimal | None = EQUITY, **overrides: Any) -> Any:
    request = ApprovalRequest.model_validate(body(**overrides))
    start = EQUITY if equity is None else equity
    return pipeline.decide_safely(
        request,
        NOT_HALTED,
        good_day(start),
        capital(equity),
        pre,
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )


# Production: nothing is approved -------------------------------------------------------------


def test_production_inputs_refuse_every_entry_at_the_gate() -> None:
    decision = decide(None)
    assert (decision.decision, decision.reasons) == ("refuse", GATE_REFUSES)
    assert decision.quantity is None and decision.client_order_id is None


def test_with_the_gate_stubbed_open_no_cap_values_still_refuse_every_entry() -> None:
    decision = decide(ready(caps=None))
    assert (decision.decision, decision.reasons) == ("refuse", ("exposure_caps_not_configured",))


def test_the_service_never_enables_the_gate_stub_whatever_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The production service builds no PreTrade of its own: the gate refuses every entry."""
    for name in ("GATE_STUB_PASS", "RISK_GATE_STUB", "RISK_TEST_FLAG", "gate_stub_pass"):
        monkeypatch.setenv(name, "1")

    async def halt(*_: object) -> Halt:
        return NOT_HALTED

    async def day(*_: object) -> Daily:
        return good_day()

    async def money(*_: object) -> Capital:
        return capital()

    async def own(*_: object) -> Values:
        return CEILINGS

    async def reconciled(*_: object) -> Reconciliation:
        return RECONCILED

    async def reconciled_active(*_: object) -> bool:
        return True

    monkeypatch.setattr(service, "_halt_of", halt)
    monkeypatch.setattr(service, "_reconciliation_of", reconciled)
    monkeypatch.setattr(service, "_daily_of", day)
    monkeypatch.setattr(service, "_capital_of", money)
    monkeypatch.setattr(service, "_own_values_of", own)
    monkeypatch.setattr(service, "_account_active", reconciled_active)  # TD-38 K-4
    client = signing_client(service.create_app(None, TEST_KEY, environment=paper))
    response = client.post("/v1/approvals", json=body())
    assert response.json()["decision"] == "refuse"
    assert response.json()["reasons"][: len(GATE_REFUSES)] == list(GATE_REFUSES)


def test_no_service_module_can_set_the_gate_stub() -> None:
    """Only the dataclass declares ``gate_stub_pass`` and only the gate reads it."""
    root = Path(service.__file__).parent
    writers = []
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.keyword) and node.arg == "gate_stub_pass":
                writers.append(path.name)
            if isinstance(node, ast.Attribute) and node.attr == "gate_stub_pass":
                assert path.name == "steps.py", path
    assert writers == []


# Every refusal path, in order ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pre", "overrides", "reason"),
    [
        (ready(gate_stub_pass=False), {}, GATE),
        (ready(), {"stop_price": "64000.00"}, "stop_not_below_entry"),
        (ready(), {"stop_price": "64000.01"}, "stop_not_below_entry"),
        (ready(stop_bounds=None), {}, "stop_bounds_not_configured"),
        (ready(), {"stop_price": "63999.00"}, "stop_too_close"),
        (ready(), {"stop_price": "50000.00"}, "stop_too_far"),
        (ready(risk_per_trade=None), {}, "risk_config_unknown"),
        (ready(rules={}), {}, "exchange_filters_unknown"),
        (ready(caps=None), {}, "exposure_caps_not_configured"),
        (ready(exposure=None), {}, "exposure_unknown"),
        (ready(exposure=Exposure({"BTC/USDT": D("10000")})), {}, "exposure_cap_pair"),
        (
            ready(
                caps=ExposureCaps(D("0.5"), D("0.6")), exposure=Exposure({"ETH/USDT": D("5000")})
            ),
            {},
            "exposure_cap_total",
        ),
        (ready(), {"entry_price": "64000.005", "stop_price": "63000.00"}, "price_off_tick"),
        (ready(), {"stop_price": "63000.001"}, "price_off_tick"),
    ],
)
def test_every_refusal_path(pre: PreTrade, overrides: dict[str, Any], reason: str) -> None:
    decision = decide(pre, **overrides)
    expected = GATE_REFUSES if reason == GATE else (reason,)
    assert (decision.decision, decision.reasons) == ("refuse", expected)
    assert decision.quantity is None and decision.client_order_id is None


def test_a_size_that_rounds_to_zero_is_refused() -> None:
    coarse = SymbolRules("BTC/USDT", D("0.01"), D("1"), D("0"), D("0"))
    decision = decide(ready(rules={"BTC/USDT": coarse}))
    assert decision.reasons == ("size_zero_after_rounding",)


def test_a_size_below_the_minimum_notional_is_refused() -> None:
    strict = SymbolRules("BTC/USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5000"))
    assert decide(ready(rules={"BTC/USDT": strict})).reasons == ("below_exchange_minimum",)


def test_the_earlier_checks_still_come_first() -> None:
    request = ApprovalRequest.model_validate(body())
    halted = Halt(True, "L2", False, None)
    assert pipeline.decide(
        request, halted, good_day(), capital(), ready(), limits=CEILINGS
    ).reasons == ("account_halt:L2",)
    paused = pipeline.decide(
        request, NOT_HALTED, good_day(paused=True), capital(), ready(), limits=CEILINGS
    )
    assert paused.reasons == ("daily_loss_limit",)
    floor = Capital(CapitalState(D("1000"), D("900"), D("1000")), D("900"))
    assert pipeline.decide(
        request, NOT_HALTED, good_day(D("900")), floor, ready(), limits=CEILINGS
    ).reasons == ("capital_floor_breached",)


def test_an_invalid_input_inside_a_check_is_a_refusal_never_an_approval() -> None:
    broken = ready()
    object.__setattr__(broken, "fee_rate", 1.5)  # a float smuggled past the constructor
    assert decide(broken).reasons == ("pipeline_error",)


# The approval -----------------------------------------------------------------------------------


def test_a_sound_request_is_approved_with_a_size_risk_and_client_id() -> None:
    account = "00000000-0000-0000-0000-000000000001"
    request = "00000000-0000-0000-0000-000000000002"
    decision = decide(ready(), account_id=account, request_id=request)
    assert decision.decision == "approve" and decision.reasons == ()
    # 0.5% of 10000 = 50 at risk; per unit (64000 - 63000) + 0.001 * 127000 = 1127.
    assert decision.risk_amount <= D("50") and decision.quantity == D("0.04436")
    assert decision.risk_amount == decision.quantity * D("1127")
    # The S4-10 scheme: the same id #219's engine/execution/order_ids.py gives these parts.
    assert decision.client_order_id == "OE32KQ3MEHYUAO4AZVBDR5WM7GP6QCB2"


def test_the_client_id_is_deterministic_and_inside_binances_pattern() -> None:
    first = steps.client_id("a", "r")
    assert first == steps.client_id("a", "r") and first != steps.client_id("a", "r2")
    assert len(first) == 32 and set(first) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")


# Boundaries --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stop_price", "reason"),
    [
        ("99.01", "stop_too_close"),  # one tick inside the 1% minimum
        ("99.00", None),  # exactly 1%
        ("98.99", None),  # one tick beyond
        ("95.01", None),  # one tick inside the 5% maximum
        ("95.00", None),  # exactly 5%
        ("94.99", "stop_too_far"),  # one tick beyond
    ],
)
def test_stop_distance_boundaries_one_tick_either_side(stop_price: str, reason: str | None) -> None:
    assert steps.stop(D("100.00"), D(stop_price), BOUNDS) == reason


@pytest.mark.parametrize(
    ("quantity", "reason"),
    [("0.099", "below_exchange_minimum"), ("0.100", None), ("0.101", None)],
)
def test_minimum_notional_boundary_one_step_either_side(quantity: str, reason: str | None) -> None:
    rules = SymbolRules("BTC/USDT", D("0.01"), D("0.001"), D("0.001"), D("10"))
    assert steps.filters(D("100.00"), D("95.00"), D(quantity), rules) == reason


def test_a_quantity_off_the_step_is_refused() -> None:
    rules = SymbolRules("BTC/USDT", D("0.01"), D("0.001"), D("0.001"), D("10"))
    assert steps.filters(D("100.00"), D("95.00"), D("0.1005"), rules) == "quantity_off_step"


@pytest.mark.parametrize(
    ("open_pair", "reason"),
    [("1499.99", None), ("1500.00", None), ("1500.01", "exposure_cap_pair")],
)
def test_pair_cap_boundary_one_unit_either_side(open_pair: str, reason: str | None) -> None:
    # Cap 20% of 10000 = 2000; the new order adds 500.
    caps, exposure = ExposureCaps(D("0.2"), D("1")), Exposure({"BTC/USDT": D(open_pair)})
    assert steps.exposure("BTC/USDT", D("500"), EQUITY, caps, exposure) == reason


@pytest.mark.parametrize(
    ("open_other", "reason"),
    [("2499.99", None), ("2500.00", None), ("2500.01", "exposure_cap_total")],
)
def test_total_cap_boundary_one_unit_either_side(open_other: str, reason: str | None) -> None:
    # Total cap 30% of 10000 = 3000; the new order adds 500 on another pair.
    caps, exposure = ExposureCaps(D("0.2"), D("0.3")), Exposure({"ETH/USDT": D(open_other)})
    assert steps.exposure("BTC/USDT", D("500"), EQUITY, caps, exposure) == reason


# Typed inputs -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "build",
    [
        lambda: PreTrade(risk_per_trade=D("0.0051")),  # above the approved ceiling
        lambda: PreTrade(risk_per_trade=D("0")),
        lambda: PreTrade(fee_rate=D("0.0009")),  # below the fee floor
        lambda: PreTrade(fee_rate=D("1")),
        lambda: StopBounds(D("0"), D("0.05")),
        lambda: StopBounds(D("0.06"), D("0.05")),
        lambda: StopBounds(D("0.01"), D("1")),
        lambda: ExposureCaps(D("0.3"), D("0.2")),  # a pair cap above the total
        lambda: ExposureCaps(D("0"), D("0.2")),
        lambda: ExposureCaps(D("0.2"), D("1.01")),
        lambda: Exposure({"BTC/USDT": D("-1")}),
        lambda: PreTrade(risk_per_trade=0.005),  # type: ignore[arg-type]  # a float
        lambda: ExposureCaps(0.2, D("0.3")),  # type: ignore[arg-type]  # a float
    ],
)
def test_invalid_inputs_are_refused_at_construction(build: Any) -> None:
    with pytest.raises(MoneyError):
        build()


def test_the_fee_floor_is_the_strategy_bases_default() -> None:
    assert D("0.001") == MIN_FEE_RATE


# Properties (10,000 examples each) --------------------------------------------------------------

PRICES = st.decimals(min_value=D("1.00"), max_value=D("100000.00"), places=2)
EQUITIES = st.decimals(min_value=D("100.00"), max_value=D("10000000.00"), places=2)
DISTANCES = st.decimals(min_value=D("0.0100"), max_value=D("0.0500"), places=4)
FEES = st.decimals(min_value=D("0.0010"), max_value=D("0.0100"), places=4)
RISKS = st.decimals(min_value=D("0.0001"), max_value=D("0.0050"), places=4)


def _request(entry: Decimal, distance: Decimal) -> ApprovalRequest | None:
    stop_price = (entry * (1 - distance)).quantize(D("0.01"))
    if stop_price <= 0 or stop_price >= entry:
        return None
    return ApprovalRequest.model_validate(body(entry_price=str(entry), stop_price=str(stop_price)))


@settings(max_examples=10_000, deadline=None)
@given(EQUITIES, PRICES, DISTANCES, FEES, RISKS)
def test_approved_risk_never_exceeds_half_a_percent_of_equity_including_fees(
    equity: Decimal, entry: Decimal, distance: Decimal, fee: Decimal, risk: Decimal
) -> None:
    request = _request(entry, distance)
    if request is None:
        return
    pre = ready(risk_per_trade=risk, fee_rate=fee, stop_bounds=StopBounds(D("0.009"), D("0.051")))
    decision = pipeline.decide(
        request, NOT_HALTED, good_day(equity), capital(equity), pre, limits=CEILINGS
    )
    if decision.decision != "approve":
        # Rounding the stop to the tick can move a cheap pair's distance outside the bounds.
        allowed = {
            "below_exchange_minimum",
            "size_zero_after_rounding",
            "stop_too_close",
            "stop_too_far",
        }
        assert decision.reasons[0] in allowed
        return
    assert decision.quantity is not None and decision.risk_amount is not None
    stop_price = D(request.stop_price)
    per_unit = (entry - stop_price) + fee * (entry + stop_price)
    assert decision.risk_amount == decision.quantity * per_unit  # fees included
    assert decision.risk_amount <= D("0.005") * equity
    assert decision.quantity * entry * (1 + fee) <= equity  # never more than equity buys


@settings(max_examples=10_000, deadline=None)
@given(EQUITIES, PRICES, DISTANCES, st.sampled_from(["unknown", "floor", "paused", "no_caps"]))
def test_no_approval_when_equity_floor_day_or_caps_refuse(
    equity: Decimal, entry: Decimal, distance: Decimal, case: str
) -> None:
    request = _request(entry, distance)
    if request is None:
        return
    pre = ready(stop_bounds=StopBounds(D("0.009"), D("0.051")))
    day, money = good_day(equity), capital(equity)
    if case == "unknown":
        money = capital(None)
    elif case == "floor":
        money = Capital(CapitalState(equity, equity * D("0.9"), equity), equity * D("0.9"))
    elif case == "paused":
        day = good_day(equity, paused=True)
    else:
        pre = ready(caps=None, stop_bounds=StopBounds(D("0.009"), D("0.051")))
    decision = pipeline.decide_safely(
        request,
        NOT_HALTED,
        day,
        money,
        pre,
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )
    assert decision.decision == "refuse" and decision.quantity is None
