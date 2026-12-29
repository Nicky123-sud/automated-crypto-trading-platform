"""S4-05 (#63): the daily loss limit, the L1 pause and the start-of-day rule, without a database.

Frozen clocks only; Decimal only. The database side (the pause table, its functions, a restart,
the expiry) is in ``test_risk_service_db.py`` and ``db/tests/test_daily_loss.py``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from risk_signing import PAPER
from riskengine import daily_loss, pipeline
from riskengine.capital import CapitalState
from riskengine.contracts import ApprovalRequest
from riskengine.daily_loss import (
    DAILY_LOSS_LIMIT,
    START_OF_DAY_TOLERANCE,
    Daily,
    StartOfDay,
    lateness,
    midnight,
)
from riskengine.gate import GateConfig, GateInputs
from riskengine.gate import evaluate as evaluate_gate
from riskengine.halt import Halt
from riskengine.limits import CEILINGS
from riskengine.pipeline import Capital
from riskengine.reconciliation import Reconciliation

from tradecore.config import APPROVED_CEILINGS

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

DAY = date(2026, 12, 10)
ON_TIME = datetime(2026, 12, 10, 0, 0, 30, tzinfo=UTC)
NOT_HALTED = Halt(False, None, False, None)
REQUEST = ApprovalRequest.model_validate(
    {
        "request_id": "8a0e1a52-4f6c-4b7c-9d33-1d2c3b4a5f60",
        "account_id": "0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d",
        "strategy": "ema_rsi_trend",
        "config_version": "v1.0.0",
        "symbol": "BTC/USDT",
        "side": "buy",
        "entry_price": "64000.10",
        "stop_price": "63000.00",
        "signal_ts": "2026-12-10T09:00:00+00:00",
    }
)


def capital(equity: D | None) -> Capital:
    """C0 100, floor 90: below every equity used here but zero, so only S4-05 decides."""
    return Capital(CapitalState(D("100"), D("90"), D("100")), equity)


START = D("10000")


def day(start: D | None = START, *, taken: datetime = ON_TIME, paused: bool = False) -> Daily:
    return Daily(taken.date(), None if start is None else StartOfDay(start, taken), paused)


def decide(
    daily: Daily | None, equity: D | None, halt: Halt | None = NOT_HALTED
) -> pipeline.Decision:
    decision = pipeline.decide_safely(
        REQUEST,
        halt,
        daily,
        capital(equity),
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )
    assert decision.decision == "refuse" and decision.quantity is None
    return decision


# The limit ---------------------------------------------------------------------------------------


def test_the_limit_is_the_approved_ceiling() -> None:
    assert D("0.02") == DAILY_LOSS_LIMIT == APPROVED_CEILINGS["daily_loss_limit"]


@pytest.mark.parametrize(
    ("equity", "paused"),
    [
        (D("9801"), False),  # 1.99%: just under
        (D("9800.000000000000000001"), False),  # a hair under 2%
        (D("9800"), True),  # exactly 2.00%: at the limit, inclusive
        (D("9799.99"), True),  # just over
        (D("9799"), True),  # 2.01%
        (D("0"), True),
    ],
)
def test_the_boundary(equity: D, paused: bool) -> None:
    decision = decide(day(), equity)
    if paused:
        assert decision.reasons == ("daily_loss_limit",)
        assert decision.pause is not None and decision.pause.reason == "daily_loss_limit"
        assert decision.pause.loss == (D("10000") - equity) / D("10000")
        assert decision.pause.day == DAY
    else:
        assert decision.reasons == GATE_REFUSES and decision.pause is None


def test_a_gain_is_not_a_loss() -> None:
    assert daily_loss.daily_loss(D("10000"), D("12000")) == D("-0.2")
    assert decide(day(), D("12000")).reasons == GATE_REFUSES


def test_the_loss_needs_a_positive_start() -> None:
    with pytest.raises(ValueError, match="positive"):
        daily_loss.daily_loss(D("0"), D("1"))


@given(
    start=st.decimals(min_value=D("0.01"), max_value=D("10000000"), places=2),
    equity=st.decimals(min_value=D("0"), max_value=D("20000000"), places=2),
)
def test_a_pause_is_asked_for_exactly_when_the_loss_reaches_2_percent(start: D, equity: D) -> None:
    decision = decide(day(start), equity)
    reached = (start - equity) / start >= D("0.02")
    assert (decision.pause is not None) is reached
    assert (decision.reasons == ("daily_loss_limit",)) is reached


# Unknown equity and unreadable state -------------------------------------------------------------


def test_unknown_equity_pauses_the_day() -> None:
    """Ticket decision 2: unknown equity counts as breached."""
    decision = decide(day(), None)
    assert decision.reasons == ("daily_loss_limit",)
    assert decision.pause is not None and decision.pause.reason == "equity_unknown"
    assert decision.pause.equity is None and decision.pause.loss is None


def test_an_unreadable_day_refuses_without_a_pause() -> None:
    decision = decide(None, D("10000"))
    assert decision.reasons == ("daily_loss_unknown",) and decision.pause is None


def test_unreadable_capital_refuses_without_a_pause() -> None:
    """A read failure is not a measured loss: the capital check refuses, and nothing is paused."""
    decision = pipeline.decide_safely(
        REQUEST,
        NOT_HALTED,
        day(),
        None,
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )
    assert decision.reasons == ("capital_unknown",) and decision.pause is None


# A recorded pause ---------------------------------------------------------------------------------


def test_a_paused_day_refuses_even_after_a_recovery() -> None:
    decision = decide(day(paused=True), D("20000"))
    assert decision.reasons == ("daily_loss_limit",)
    assert decision.pause is None  # already recorded


def test_the_halt_still_comes_first() -> None:
    assert decide(day(paused=True), D("1"), Halt(True, "L2", False, None)).reasons == (
        "account_halt:L2",
    )
    assert decide(day(paused=True), D("1"), None).reasons == ("halt_unknown",)


def test_the_daily_check_comes_before_the_capital_floor() -> None:
    """Right after the halt (the ticket): a breach of both is reported as the daily loss."""
    below_floor = Capital(CapitalState(D("10000"), D("9000"), D("10000")), D("8000"))
    decision = pipeline.decide_safely(
        REQUEST,
        NOT_HALTED,
        day(),
        below_floor,
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )
    assert decision.reasons == ("daily_loss_limit",)


# The start of day (owner's acceptance criterion, batch 8b) ---------------------------------------


@pytest.mark.parametrize(
    ("taken", "refused"),
    [
        (datetime(2026, 12, 10, 0, 0, 0, tzinfo=UTC), False),  # at 00:00:00 exactly
        (datetime(2026, 12, 10, 0, 4, 59, tzinfo=UTC), False),
        (datetime(2026, 12, 10, 0, 5, 0, tzinfo=UTC), False),  # exactly at the tolerance
        (datetime(2026, 12, 10, 0, 5, 1, tzinfo=UTC), True),  # one second past it
        (datetime(2026, 12, 10, 0, 5, 0, 1, tzinfo=UTC), True),  # one microsecond past it
        (datetime(2026, 12, 10, 3, 0, 0, tzinfo=UTC), True),  # service down over midnight
    ],
)
def test_the_start_of_day_tolerance(taken: datetime, refused: bool) -> None:
    decision = decide(day(taken=taken), D("10000"))
    if refused:
        assert decision.reasons == ("start_of_day_unknown",) and decision.pause is None
        assert decision.details["start_of_day_lateness_s"] == str(
            int((taken - midnight(DAY)).total_seconds())
        )
    else:
        assert decision.reasons == GATE_REFUSES


def test_the_tolerance_is_five_minutes_at_most() -> None:
    assert timedelta(0) < START_OF_DAY_TOLERANCE <= timedelta(minutes=5)


def test_a_missing_start_of_day_refuses_every_entry() -> None:
    decision = decide(day(None), D("10000"))
    assert decision.reasons == ("start_of_day_unknown",) and decision.pause is None


def test_a_late_start_never_computes_a_loss() -> None:
    """Even a 50% fall is refused as start_of_day_unknown: no pause from an unreliable start."""
    late = day(taken=datetime(2026, 12, 10, 0, 6, tzinfo=UTC))
    assert decide(late, D("5000")).pause is None


def test_a_zero_start_of_day_is_not_on_time() -> None:
    assert decide(day(D("0")), D("10000")).reasons == ("start_of_day_unknown",)


def test_the_next_days_valid_start_restores_entries() -> None:
    """Down over midnight: day 1 refuses all day; day 2 with an on-time snapshot decides again."""
    day1 = day(taken=datetime(2026, 12, 10, 0, 40, tzinfo=UTC))
    day2 = day(taken=datetime(2026, 12, 11, 0, 0, 20, tzinfo=UTC))
    assert decide(day1, D("10000")).reasons == ("start_of_day_unknown",)
    assert decide(day2, D("10000")).reasons == GATE_REFUSES


# The UTC day (A44) -------------------------------------------------------------------------------


def test_midnight_and_lateness_are_utc() -> None:
    assert midnight(DAY) == datetime(2026, 12, 10, tzinfo=UTC)
    nairobi = datetime(2026, 12, 10, 3, 2, tzinfo=UTC).astimezone()  # any offset
    assert lateness(nairobi) == timedelta(hours=3, minutes=2)
    assert lateness(datetime(2026, 12, 10, 23, 59, 59, 999999, tzinfo=UTC)) == timedelta(
        hours=23, minutes=59, seconds=59, microseconds=999999
    )


def test_a_naive_moment_is_refused() -> None:
    with pytest.raises(ValueError):
        lateness(datetime(2026, 12, 10, 0, 1))  # noqa: DTZ001 - the point of the test


def test_exits_never_ask_for_an_approval() -> None:
    """The L1 pause lives only in the approval pipeline, and contract v1 approves entries only:
    an exit (a sell) is not even a valid request, so the pause can never refuse one. (The
    database test shows the pause never touches the persistent halt the engine reads.)"""
    assert ApprovalRequest.model_fields["side"].annotation.__args__ == ("buy",)  # type: ignore[union-attr]


def test_the_capital_check_alone_still_refuses_unknown_equity() -> None:
    """Defence in depth: S4-05 meets missing equity first; S4-03's own check still refuses it."""
    alone = pipeline._capital_check(capital(None), CEILINGS.max_drawdown)
    assert isinstance(alone, pipeline.Decision) and alone.reasons == ("equity_unknown",)
