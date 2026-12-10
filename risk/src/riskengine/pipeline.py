"""The decision pipeline (S4-02): refuse everything until the real checks exist.

S4-03 (equity and the capital floor), S4-05 (daily loss), S4-04 and S4-06 (exposure caps) add the
checks one by one. Until then every valid request is refused with ``not_implemented``. The
pipeline never raises to its caller: :func:`decide_safely` turns any exception into a refusal.

S4-07a: the **halt is checked first**. An account or platform halt refuses every entry with the
halt's level; a halt that could not be read (``None``) refuses with ``halt_unknown``.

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
from riskengine.halt import Halt

__all__ = [
    "CAPITAL_UNKNOWN",
    "EQUITY_UNKNOWN",
    "FLOOR_BREACHED",
    "HALT_UNKNOWN",
    "NOT_IMPLEMENTED",
    "NO_STARTING_CAPITAL",
    "PIPELINE_ERROR",
    "Capital",
    "Decision",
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


def _halt_check(halt: Halt | None) -> Decision | None:
    """S4-07a, first: a halt (or an unreadable one) refuses."""
    if halt is None:
        return Decision("refuse", (HALT_UNKNOWN,))
    if halt.halted:
        return Decision("refuse", halt.reasons())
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


def decide(request: ApprovalRequest, halt: Halt | None, capital: Capital | None) -> Decision:
    for check in (_halt_check(halt), _capital_check(capital)):
        if check is not None:
            return check
    return Decision("refuse", (NOT_IMPLEMENTED,))


def decide_safely(request: ApprovalRequest, halt: Halt | None, capital: Capital | None) -> Decision:
    """:func:`decide`, but any exception is a refusal (fail closed)."""
    try:
        return decide(request, halt, capital)
    except Exception:
        return Decision("refuse", (PIPELINE_ERROR,))
