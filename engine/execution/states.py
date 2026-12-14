"""The order state machine (S4-10): ``new -> submitted -> partially_filled -> filled | cancelled |
rejected | expired``.

The database enforces the same table (``order_transition``, migration 0017); this module is the
client-side copy used before a write and to read the exchange's status. A terminal state never
changes. Moving to the state an order is already in is a no-op (idempotent re-reads).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

__all__ = ["ALLOWED", "TERMINAL", "IllegalTransitionError", "State", "check", "from_binance"]


class State(StrEnum):
    NEW = "new"  # recorded locally, not yet known to be on the exchange
    SUBMITTED = "submitted"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


TERMINAL: Final = frozenset({State.FILLED, State.CANCELLED, State.REJECTED, State.EXPIRED})
ALLOWED: Final[dict[State, frozenset[State]]] = {
    State.NEW: frozenset(
        {
            State.SUBMITTED,
            State.PARTIALLY_FILLED,
            State.FILLED,
            State.CANCELLED,
            State.REJECTED,
            State.EXPIRED,
        }
    ),
    State.SUBMITTED: frozenset(
        {State.PARTIALLY_FILLED, State.FILLED, State.CANCELLED, State.REJECTED, State.EXPIRED}
    ),
    State.PARTIALLY_FILLED: frozenset({State.FILLED, State.CANCELLED, State.EXPIRED}),
    State.FILLED: frozenset(),
    State.CANCELLED: frozenset(),
    State.REJECTED: frozenset(),
    State.EXPIRED: frozenset(),
}

# Binance spot order statuses. PENDING_CANCEL is still live on the exchange; PENDING_NEW is not
# used on spot but would be live too.
_BINANCE: Final = {
    "NEW": State.SUBMITTED,
    "PENDING_NEW": State.SUBMITTED,
    "PARTIALLY_FILLED": State.PARTIALLY_FILLED,
    "FILLED": State.FILLED,
    "PENDING_CANCEL": State.SUBMITTED,
    "CANCELED": State.CANCELLED,
    "REJECTED": State.REJECTED,
    "EXPIRED": State.EXPIRED,
    "EXPIRED_IN_MATCH": State.EXPIRED,
}


class IllegalTransitionError(ValueError):
    """A move the state machine does not allow (a terminal state, or backwards)."""


def check(current: State, target: State) -> bool:
    """True if ``target`` is a real move, False for a no-op; raises for an illegal move."""
    if current == target:
        return False
    if target not in ALLOWED[current]:
        raise IllegalTransitionError(f"{current} -> {target} is not allowed")
    return True


def from_binance(status: str) -> State:
    try:
        return _BINANCE[status]
    except KeyError:
        raise ValueError(f"unknown exchange order status {status!r}") from None
