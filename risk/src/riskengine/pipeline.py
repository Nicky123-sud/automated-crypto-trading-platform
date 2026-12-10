"""The decision pipeline (S4-02): refuse everything until the real checks exist.

S4-03 (equity and the capital floor), S4-05 (daily loss), S4-04 and S4-06 (exposure caps) add the
checks one by one. Until then every valid request is refused with ``not_implemented``. The
pipeline never raises to its caller: :func:`decide_safely` turns any exception into a refusal.

S4-07a: the **halt is checked first**. An account or platform halt refuses every entry with the
halt's level; a halt that could not be read (``None``) refuses with ``halt_unknown``.

S4-05: then the day (right after the halt). A pause already recorded for the UTC day refuses
with ``daily_loss_limit``; a start-of-day snapshot that is missing, later than its tolerance or
not positive refuses with ``start_of_day_unknown`` (never a loss from an unreliable start); a
state that could not be read refuses with ``daily_loss_unknown``. Unknown equity, or a loss of 2%
or more since the start of the day, refuses with ``daily_loss_limit`` and asks the service to
record the pause (``Decision.pause``), which then holds until the next 00:00 UTC.

S4-03: then the capital state. Capital that could not be read refuses with ``capital_unknown``; no
starting capital (C0) with ``no_starting_capital``; unknown equity (no fresh snapshot, a stale mark)
with ``equity_unknown``; equity at or below the effective floor with ``capital_floor_breached``.
Acting on a breach (halting, the exit ladder) is S4-05 and S4-08. Every remaining request is still
refused with ``not_implemented`` until S4-04 exists.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final, Literal

from riskengine.capital import CapitalState, effective_floor
from riskengine.contracts import ApprovalRequest
from riskengine.daily_loss import DAILY_LOSS_LIMIT, Daily, Pause, daily_loss
from riskengine.halt import Halt

__all__ = [
    "CAPITAL_UNKNOWN",
    "DAILY_LOSS_LIMIT_HIT",
    "DAILY_LOSS_UNKNOWN",
    "EQUITY_UNKNOWN",
    "FLOOR_BREACHED",
    "HALT_UNKNOWN",
    "NOT_IMPLEMENTED",
    "NO_STARTING_CAPITAL",
    "PIPELINE_ERROR",
    "START_OF_DAY_UNKNOWN",
    "Capital",
    "Decision",
    "Pause",
    "decide",
    "decide_safely",
]

NOT_IMPLEMENTED: Final = "not_implemented"
PIPELINE_ERROR: Final = "pipeline_error"
HALT_UNKNOWN: Final = "halt_unknown"
CAPITAL_UNKNOWN: Final = "capital_unknown"
NO_STARTING_CAPITAL: Final = "no_starting_capital"
EQUITY_UNKNOWN: Final = "equity_unknown"
FLOOR_BREACHED: Final = "capital_floor_breached"
DAILY_LOSS_LIMIT_HIT: Final = "daily_loss_limit"
DAILY_LOSS_UNKNOWN: Final = "daily_loss_unknown"
START_OF_DAY_UNKNOWN: Final = "start_of_day_unknown"


@dataclass(frozen=True)
class Capital:
    """What the pipeline knows about an account's capital: its state (``None``: no C0) and its
    current equity (``None``: unknown)."""

    state: CapitalState | None
    equity: Decimal | None


@dataclass(frozen=True)
class Decision:
    decision: Literal["approve", "refuse"]
    reasons: tuple[str, ...]
    quantity: Decimal | None = None
    client_order_id: str | None = None
    risk_amount: Decimal | None = None
    details: dict[str, str] = field(default_factory=dict)
    pause: Pause | None = None


def _halt_check(halt: Halt | None) -> Decision | None:
    """S4-07a, first: a halt (or an unreadable one) refuses."""
    if halt is None:
        return Decision("refuse", (HALT_UNKNOWN,))
    if halt.halted:
        return Decision("refuse", halt.reasons())
    return None


def _day_check(daily: Daily | None) -> Decision | None:
    """S4-05: the day is readable, not paused, and starts from an on-time snapshot."""
    if daily is None:
        return Decision("refuse", (DAILY_LOSS_UNKNOWN,))
    if daily.paused:
        return Decision("refuse", (DAILY_LOSS_LIMIT_HIT,), details={"day": daily.day.isoformat()})
    start = daily.start
    if start is None or not start.on_time:
        details = {"day": daily.day.isoformat()}
        if start is not None:
            details["start_of_day_lateness_s"] = str(int(start.lateness.total_seconds()))
        return Decision("refuse", (START_OF_DAY_UNKNOWN,), details=details)
    return None


def _daily_check(daily: Daily | None, capital: Capital | None) -> Decision | None:
    """S4-05, right after the halt: the pause, a reliable start of day, then the loss."""
    found = _day_check(daily)
    if found is not None or daily is None or daily.start is None:
        return found
    start = daily.start
    if capital is None:
        return None  # unreadable, not missing: the capital check refuses (capital_unknown)
    equity = capital.equity
    if equity is None:
        # Unknown equity counts as breached (ticket decision 2): pause for the day.
        unknown = Pause(daily.day, "equity_unknown", start.equity, None, None)
        return Decision("refuse", (DAILY_LOSS_LIMIT_HIT,), pause=unknown)
    loss = daily_loss(start.equity, equity)
    if loss >= DAILY_LOSS_LIMIT:
        hit = Pause(daily.day, "daily_loss_limit", start.equity, equity, loss)
        details = {"daily_loss": str(loss), "limit": str(DAILY_LOSS_LIMIT)}
        return Decision("refuse", (DAILY_LOSS_LIMIT_HIT,), details=details, pause=hit)
    return None


def _capital_check(capital: Capital | None) -> Decision | None:
    """S4-03: C0, equity and the floor must all be known, and equity above the floor."""
    if capital is None:
        return Decision("refuse", (CAPITAL_UNKNOWN,))
    if capital.state is None:
        return Decision("refuse", (NO_STARTING_CAPITAL,))
    if capital.equity is None:
        return Decision("refuse", (EQUITY_UNKNOWN,))
    floor = effective_floor(capital.state)
    if capital.equity <= floor:
        details = {"equity": str(capital.equity), "floor": str(floor)}
        return Decision("refuse", (FLOOR_BREACHED,), details=details)
    return None


def decide(
    request: ApprovalRequest, halt: Halt | None, daily: Daily | None, capital: Capital | None
) -> Decision:
    """Halt first (S4-07a), then the day (S4-05), then capital (S4-03); each check runs only if
    every earlier one passed."""
    found = _halt_check(halt)
    if found is None:
        found = _daily_check(daily, capital)
    if found is None:
        found = _capital_check(capital)
    return Decision("refuse", (NOT_IMPLEMENTED,)) if found is None else found


def decide_safely(
    request: ApprovalRequest, halt: Halt | None, daily: Daily | None, capital: Capital | None
) -> Decision:
    """:func:`decide`, but any exception is a refusal (fail closed)."""
    try:
        return decide(request, halt, daily, capital)
    except Exception:
        return Decision("refuse", (PIPELINE_ERROR,))
