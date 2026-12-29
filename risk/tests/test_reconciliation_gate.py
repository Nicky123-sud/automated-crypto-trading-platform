"""S4-12 Part A: entries wait for a successful reconciliation (ADR-011 R4, R4a, R5c).

The refusal runs right after the halt and before every other check. It only adds refusals: with
everything else ready (synthetic caps and the gate stub open, as in ``test_pre_trade``), a fresh
clean reconciliation is what lets the request through, and anything else refuses it.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from risk_signing import PAPER
from riskengine import pipeline
from riskengine import reconciliation as gate
from riskengine.contracts import ApprovalRequest
from riskengine.halt import Halt
from riskengine.limits import CEILINGS
from riskengine.reconciliation import Reconciliation
from test_pre_trade import NOT_HALTED, body, capital, good_day, ready

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
FRESH = Reconciliation(NOW - timedelta(seconds=30), "clean", NOW)


def decide(reconciliation: Reconciliation | None, halt: Halt | None = NOT_HALTED) -> Any:
    request = ApprovalRequest.model_validate(body())
    return pipeline.decide_safely(
        request,
        halt,
        good_day(),
        capital(),
        ready(),
        environment=PAPER,
        reconciliation=reconciliation,
        limits=CEILINGS,
    )


def test_a_fresh_clean_reconciliation_lets_a_ready_request_through() -> None:
    assert decide(FRESH).decision == "approve"


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        (None, gate.UNKNOWN),  # unreadable: fail closed
        (Reconciliation(None, None, NOW), gate.PENDING),  # never reconciled
        (Reconciliation(None, "stale", NOW), gate.PENDING),  # started, exchange unreadable
        (Reconciliation(NOW - timedelta(seconds=121), "clean", NOW), gate.STALE),
        (Reconciliation(NOW - timedelta(seconds=30), "unexplained", NOW), gate.UNEXPLAINED),
    ],
)
def test_anything_but_a_fresh_success_refuses(state: Reconciliation | None, reason: str) -> None:
    decision = decide(state)
    assert (decision.decision, decision.reasons) == ("refuse", (reason,))
    assert decision.quantity is None and decision.client_order_id is None


@pytest.mark.parametrize(("age", "reason"), [(119, None), (121, gate.STALE)])
def test_119_seconds_is_fresh_and_121_is_stale(age: int, reason: str | None) -> None:
    state = Reconciliation(NOW - timedelta(seconds=age), "clean", NOW)
    assert gate.refusal(state) == reason
    assert decide(state).decision == ("approve" if reason is None else "refuse")


def test_120_seconds_is_still_fresh_and_one_microsecond_more_is_stale() -> None:
    edge = Reconciliation(NOW - timedelta(seconds=120), "clean", NOW)
    assert gate.refusal(edge) is None
    late = Reconciliation(NOW - timedelta(seconds=120, microseconds=1), "explained", NOW)
    assert gate.refusal(late) == gate.STALE


def test_a_halt_is_reported_before_the_reconciliation() -> None:
    decision = decide(None, Halt(True, "L2", False, None))
    assert decision.reasons == ("account_halt:L2",)
    assert decide(None, None).reasons == (pipeline.HALT_UNKNOWN,)


def test_the_reconciliation_refuses_before_the_day_and_capital_checks() -> None:
    request = ApprovalRequest.model_validate(body())
    decision = pipeline.decide_safely(
        request,
        NOT_HALTED,
        None,
        None,
        environment=PAPER,
        reconciliation=None,
        limits=CEILINGS,
    )
    assert decision.reasons == (gate.UNKNOWN,)


@given(age=st.integers(min_value=0, max_value=10_000))
def test_property_only_age_up_to_120_seconds_passes(age: int) -> None:
    state = Reconciliation(NOW - timedelta(seconds=age), "clean", NOW)
    assert (gate.refusal(state) is None) == (age <= 120)


def test_the_reconciliation_argument_is_required() -> None:
    request = ApprovalRequest.model_validate(body())
    with pytest.raises(TypeError):
        pipeline.decide_safely(request, NOT_HALTED, good_day(), capital())  # type: ignore[call-arg]
