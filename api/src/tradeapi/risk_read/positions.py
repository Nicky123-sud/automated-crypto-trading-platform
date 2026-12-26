"""Open positions from recorded fills: quantity and average cost (A71). Pure, Decimal only.

The same convention as the capital ledger (``engine.ledger.accounting``; a test compares them): a
buy adds ``quantity x price`` and its fee to the cost, a sell takes its share of the cost out.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Final

__all__ = ["Fill", "Position", "PositionError", "open_positions"]

ZERO: Final = Decimal(0)
UNIT: Final = Decimal("1E-18")  # the ledger's smallest amount


class PositionError(ValueError):
    """The fills sell more than they ever bought: the position and its cost are unknown."""


@dataclass(frozen=True)
class Fill:
    pair: str
    side: str
    quantity: Decimal
    price: Decimal
    fee: Decimal  # USDT
    filled_at: datetime


@dataclass(frozen=True)
class Position:
    pair: str
    quantity: Decimal
    cost: Decimal  # USDT, the buy fees included
    opened_at: datetime


def _unit(amount: Decimal) -> Decimal:
    return amount.quantize(UNIT, rounding=ROUND_HALF_EVEN)


def open_positions(fills: Iterable[Fill]) -> list[Position]:
    """What the fills, in the order they were recorded, leave open."""
    with localcontext() as context:
        context.prec = 60
        return _replay(fills)


def _replay(fills: Iterable[Fill]) -> list[Position]:
    held: dict[str, Position] = {}
    for fill in fills:
        now = held.get(fill.pair) or Position(fill.pair, ZERO, ZERO, fill.filled_at)
        if fill.side == "buy":
            quantity = now.quantity + fill.quantity
            cost = now.cost + _unit(fill.quantity * fill.price) + fill.fee
        else:
            quantity = now.quantity - fill.quantity
            if quantity < ZERO:
                raise PositionError(fill.pair)
            left = now.cost if quantity == ZERO else _unit(now.cost * fill.quantity / now.quantity)
            cost = now.cost - left
        if quantity == ZERO:
            held.pop(fill.pair, None)
        else:
            held[fill.pair] = Position(fill.pair, quantity, cost, now.opened_at)
    return sorted(held.values(), key=lambda p: p.pair)
