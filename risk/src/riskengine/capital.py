"""Starting capital and the capital floor (S4-03, #61; FR-23, A4, A45).

- The base floor is ``C0 x (1 - max_drawdown)``; ``max_drawdown`` is at most the approved ceiling
  0.10 (A4; a test proves :data:`MAX_DRAWDOWN` equals ``tradecore.config.APPROVED_CEILINGS``,
  without making the service depend on the library), so the floor is never below ``C0 x 0.90``.
- The upward-only ratchet (A45) is off by default. When the owner enables it,
  ``ratchet_floor = high_water_equity x (1 - ratchet_fraction)`` with ``0 < fraction <= 0.10``.
- The **effective floor** is ``max(base floor, stored floor, ratchet floor)``. The stored floor
  never decreases (this module and the database trigger, migration 0015); disabling the ratchet or
  changing the fraction never lowers a floor already reached.
- An account's own stricter drawdown (TD-67) raises its base floor when a decision is made. It is
  never written to the stored floor, so going back returns to the platform's 10% (A76).

The ratchet adds protection only: it never changes the 0.5%, 2% or 10% limits.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

__all__ = [
    "MAX_DRAWDOWN",
    "RATCHET_MAX",
    "CapitalError",
    "CapitalState",
    "base_floor",
    "effective_floor",
    "observe",
    "observe_equity",
    "ratchet_floor",
    "read_capital",
]

MAX_DRAWDOWN: Final = Decimal("0.10")  # A4 ceiling; a stricter (lower) value may be passed
RATCHET_MAX: Final = Decimal("0.10")
ONE: Final = Decimal(1)
ZERO: Final = Decimal(0)


class CapitalError(ValueError):
    """A value outside what the owner approved (a drawdown above the ceiling, a bad fraction)."""


@dataclass(frozen=True)
class CapitalState:
    starting_capital: Decimal
    floor: Decimal  # stored; never decreases
    high_water_equity: Decimal
    ratchet_enabled: bool = False
    ratchet_fraction: Decimal | None = None
    label: Literal["testnet", "simulated"] = "testnet"

    def __post_init__(self) -> None:
        if self.starting_capital <= ZERO:
            raise CapitalError("starting capital must be above zero")
        if self.ratchet_fraction is not None and not (ZERO < self.ratchet_fraction <= RATCHET_MAX):
            raise CapitalError("the ratchet fraction must be above 0 and at most 0.10 (A45)")
        if self.ratchet_enabled and self.ratchet_fraction is None:
            raise CapitalError("an enabled ratchet needs a fraction")


def base_floor(starting_capital: Decimal, max_drawdown: Decimal = MAX_DRAWDOWN) -> Decimal:
    """``C0 x (1 - max_drawdown)``; a drawdown above the approved ceiling is refused."""
    if not ZERO < max_drawdown <= MAX_DRAWDOWN:
        raise CapitalError(f"max_drawdown must be above 0 and at most {MAX_DRAWDOWN} (A4)")
    return starting_capital * (ONE - max_drawdown)


def ratchet_floor(state: CapitalState) -> Decimal | None:
    if not state.ratchet_enabled or state.ratchet_fraction is None:
        return None
    return state.high_water_equity * (ONE - state.ratchet_fraction)


def effective_floor(state: CapitalState, max_drawdown: Decimal = MAX_DRAWDOWN) -> Decimal:
    candidates = [base_floor(state.starting_capital, max_drawdown), state.floor]
    ratchet = ratchet_floor(state)
    if ratchet is not None:
        candidates.append(ratchet)
    return max(candidates)


def observe(state: CapitalState, equity: Decimal) -> CapitalState:
    """The state after an equity observation: high water and floor only ever go up (the same rule
    as the database's ``capital_observe``)."""
    if equity < ZERO:
        raise CapitalError("equity must not be negative")
    high_water = max(state.high_water_equity, equity)
    after = replace(state, high_water_equity=high_water)
    ratchet = ratchet_floor(after)
    floor = state.floor if ratchet is None else max(state.floor, ratchet)
    return replace(after, floor=floor)


_READ: Final = text(
    "SELECT starting_capital, floor, high_water_equity, ratchet_enabled, ratchet_fraction, label"
    " FROM capital_floor_state WHERE account_id = :a"
)


async def read_capital(conn: AsyncConnection, account_id: UUID) -> CapitalState | None:
    """The account's capital state, or ``None`` when no starting capital is set."""
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )
    row = (await conn.execute(_READ, {"a": account_id})).first()
    if row is None:
        return None
    return CapitalState(
        starting_capital=Decimal(row[0]),
        floor=Decimal(row[1]),
        high_water_equity=Decimal(row[2]),
        ratchet_enabled=bool(row[3]),
        ratchet_fraction=None if row[4] is None else Decimal(row[4]),
        label=row[5],
    )


async def observe_equity(
    conn: AsyncConnection, account_id: UUID, equity: Decimal
) -> Decimal | None:
    """Report an observation to the database (``capital_observe``); the stored floor after it."""
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )
    result = await conn.execute(
        text("SELECT capital_observe(:a, :e)"), {"a": account_id, "e": equity}
    )
    value = result.scalar_one()
    return None if value is None else Decimal(value)
