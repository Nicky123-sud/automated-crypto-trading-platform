"""An account's own stricter limits in the decision (TD-67, A76). No database."""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from risk_signing import PAPER
from riskengine import pipeline
from riskengine.app import _Inputs
from riskengine.capital import CapitalState
from riskengine.contracts import ApprovalRequest
from riskengine.limits import CAPPED_LABELS, CEILINGS, Limits, Values, pre_trade, strictest
from riskengine.pipeline import ACCOUNT_LIMITS_UNKNOWN, Capital, Decision
from test_pre_trade import EQUITY, NOT_HALTED, OPEN, RECONCILED, ROOMY, body, good_day, ready

from tradecore.config import APPROVED_CEILINGS
from tradecore.money import MoneyError

D = Decimal
OWN = Values(D("0.002"), D("0.01"), D("0.03"))
STATE = CapitalState(EQUITY, EQUITY * D("0.9"), EQUITY)
VALUES = st.builds(
    Values,
    st.decimals("0.000001", "0.005", places=6),
    st.decimals("0.000001", "0.02", places=6),
    st.decimals("0.000001", "0.1", places=6),
)


def decide(
    limits: Values | None,
    *,
    start: Decimal = EQUITY,
    now: Decimal = EQUITY,
    state: CapitalState = STATE,
) -> Decision:
    pre = ready() if limits is None else ready(risk_per_trade=limits.risk_per_trade)
    return pipeline.decide_safely(
        ApprovalRequest.model_validate(body()),
        NOT_HALTED,
        good_day(start),
        Capital(state, now),
        pre,
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=limits,
    )


def test_the_ceilings_are_the_approved_limits() -> None:
    assert Values(D("0.005"), D("0.02"), D("0.10")) == CEILINGS
    for name, value in APPROVED_CEILINGS.items():
        assert getattr(CEILINGS, name, value) == value


@pytest.mark.parametrize("name", ["risk_per_trade", "daily_loss_limit", "max_drawdown"])
@pytest.mark.parametrize("value", ["0", "-0.001", "above", "NaN"])
def test_a_value_outside_the_approved_range_cannot_exist(name: str, value: str) -> None:
    wrong = APPROVED_CEILINGS[name] + D("0.000001") if value == "above" else D(value)
    with pytest.raises((MoneyError, ArithmeticError)):
        replace(CEILINGS, **{name: wrong})


@given(VALUES, VALUES)
def test_property_the_value_used_is_never_above_the_platform_or_the_account(
    platform: Values, own: Values
) -> None:
    used = _Inputs(limits=Limits(platform, ROOMY)).values(own)
    assert used is not None and used == strictest(own, platform)
    for name in ("risk_per_trade", "daily_loss_limit", "max_drawdown"):
        assert getattr(used, name) == min(getattr(platform, name), getattr(own, name))


def test_unreadable_limits_of_the_account_refuse_with_their_own_reason() -> None:
    assert _Inputs(limits=Limits(CEILINGS, ROOMY)).values(None) is None
    assert decide(CEILINGS).decision == "approve"
    found = decide(None)
    assert (found.decision, found.reasons) == ("refuse", (ACCOUNT_LIMITS_UNKNOWN,))


def test_a_loss_that_counts_for_everyone_still_pauses_the_day_without_the_limits() -> None:
    found = decide(None, now=D("9800"))
    assert found.reasons == ("daily_loss_limit",)
    assert found.pause is not None and found.pause.limit == D("0.02")


def test_an_unreadable_config_file_refuses_whatever_the_account_chose() -> None:
    assert _Inputs(limits=None).values(OWN) == OWN
    assert pre_trade(None, STATE).risk_per_trade is None
    decision = pipeline.decide_safely(
        ApprovalRequest.model_validate(body()),
        NOT_HALTED,
        good_day(),
        Capital(STATE, EQUITY),
        ready(risk_per_trade=None),
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=OWN,
    )
    assert decision.reasons == ("risk_config_unknown",)


def test_a_stricter_risk_per_trade_makes_the_entry_smaller() -> None:
    whole, smaller = decide(CEILINGS), decide(OWN)
    assert whole.quantity is not None and smaller.quantity is not None
    assert smaller.quantity < whole.quantity
    assert smaller.risk_amount is not None and smaller.risk_amount <= EQUITY * D("0.002")


@pytest.mark.parametrize(
    ("now", "refused"), [("9900.01", False), ("9900", True), ("9899.99", True)]
)
def test_the_accounts_own_daily_loss_at_its_exact_edge(now: str, refused: bool) -> None:
    assert decide(CEILINGS, now=D(now)).decision == "approve"
    found = decide(OWN, now=D(now))
    assert (found.reasons == ("daily_loss_limit",)) is refused
    if refused:
        assert found.details["limit"] == "0.01"
        assert found.pause is not None and found.pause.limit == D("0.01")
    else:
        assert found.decision == "approve"


@pytest.mark.parametrize(
    ("now", "refused"), [("9700.01", False), ("9700", True), ("9699.99", True)]
)
def test_the_accounts_own_drawdown_at_its_exact_edge(now: str, refused: bool) -> None:
    assert decide(CEILINGS, start=D(now), now=D(now)).decision == "approve"
    found = decide(OWN, start=D(now), now=D(now))
    assert (found.reasons == ("capital_floor_breached",)) is refused
    if refused:
        assert (found.details["floor"], found.details["max_drawdown"]) == ("9700.00", "0.03")


def test_going_back_never_lowers_a_floor_the_ratchet_raised() -> None:
    raised = CapitalState(EQUITY, D("9900"), D("11000"), True, D("0.10"))
    for limits in (OWN, CEILINGS):
        found = decide(limits, start=D("9900"), now=D("9900"), state=raised)
        assert found.reasons == ("capital_floor_breached",)
        assert D(found.details["floor"]) == D("9900")


@pytest.mark.parametrize("label", sorted(CAPPED_LABELS))
def test_the_accounts_choice_never_changes_the_exposure_caps(label: Any) -> None:
    state = replace(STATE, label=label)
    pre = pre_trade(Limits(OWN, ROOMY), state, exposure=OPEN)
    assert (pre.risk_per_trade, pre.caps) == (D("0.002"), ROOMY)


@given(st.integers(0, 10**6), VALUES)
def test_property_a_stricter_choice_never_approves_what_the_platform_refuses(
    seed: int, own: Values
) -> None:
    pick = random.Random(seed)  # noqa: S311 - test data
    start, now = (D(pick.randint(8500, 11000)) for _ in range(2))
    platform = decide(CEILINGS, start=start, now=now)
    chosen = decide(strictest(CEILINGS, own), start=start, now=now)
    if platform.decision == "refuse":
        assert chosen.decision == "refuse"
    elif chosen.decision == "approve":
        assert chosen.quantity is not None and platform.quantity is not None
        assert chosen.quantity <= platform.quantity


def test_the_limits_argument_is_required() -> None:
    request = ApprovalRequest.model_validate(body())
    now = Capital(STATE, EQUITY, datetime.now(UTC))
    with pytest.raises(TypeError):
        pipeline.decide(request, NOT_HALTED, good_day(), now, ready())  # type: ignore[call-arg]
