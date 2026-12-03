"""Decimal-only money and quantity helpers, and exchange precision rules.

Floats are never accepted: every public function rejects ``float`` input, NaN and infinity.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation

__all__ = [
    "MoneyError",
    "SymbolRules",
    "ceil_to_increment",
    "floor_to_increment",
    "to_decimal",
]


class MoneyError(ValueError):
    """Raised for any invalid monetary or quantity input."""


def to_decimal(value: Decimal | int | str, *, name: str = "value") -> Decimal:
    """Convert to a finite Decimal. Floats and booleans are refused, not converted."""
    if isinstance(value, bool) or not isinstance(value, Decimal | int | str):
        raise MoneyError(f"{name} must be Decimal, int or str, got {type(value).__name__}")
    try:
        result = value if isinstance(value, Decimal) else Decimal(value)
    except InvalidOperation as exc:
        raise MoneyError(f"{name} is not a number: {value!r}") from exc
    if not result.is_finite():
        raise MoneyError(f"{name} must be finite, got {result}")
    return result


def _positive(value: Decimal, name: str) -> Decimal:
    value = to_decimal(value, name=name)
    if value <= 0:
        raise MoneyError(f"{name} must be > 0, got {value}")
    return value


def floor_to_increment(value: Decimal, increment: Decimal) -> Decimal:
    """Largest multiple of ``increment`` that is <= ``value``."""
    value = to_decimal(value, name="value")
    increment = _positive(increment, "increment")
    steps = (value / increment).to_integral_value(rounding=ROUND_FLOOR)
    return (steps * increment).quantize(increment)


def ceil_to_increment(value: Decimal, increment: Decimal) -> Decimal:
    """Smallest multiple of ``increment`` that is >= ``value``."""
    value = to_decimal(value, name="value")
    increment = _positive(increment, "increment")
    steps = (value / increment).to_integral_value(rounding=ROUND_CEILING)
    return (steps * increment).quantize(increment)


@dataclass(frozen=True, slots=True)
class SymbolRules:
    """Exchange precision rules for one spot symbol (tick size, step size, minimums)."""

    symbol: str
    tick_size: Decimal
    step_size: Decimal
    min_qty: Decimal
    min_notional: Decimal

    def __post_init__(self) -> None:
        _positive(self.tick_size, "tick_size")
        _positive(self.step_size, "step_size")
        for name in ("min_qty", "min_notional"):
            if to_decimal(getattr(self, name), name=name) < 0:
                raise MoneyError(f"{name} must be >= 0")

    def round_quantity(self, quantity: Decimal) -> Decimal:
        """Quantities always round down, so we never order more than was sized."""
        return floor_to_increment(quantity, self.step_size)

    def round_price_down(self, price: Decimal) -> Decimal:
        return floor_to_increment(_positive(price, "price"), self.tick_size)

    def round_price_up(self, price: Decimal) -> Decimal:
        return ceil_to_increment(_positive(price, "price"), self.tick_size)

    def meets_minimums(self, quantity: Decimal, price: Decimal) -> bool:
        quantity = to_decimal(quantity, name="quantity")
        price = to_decimal(price, name="price")
        return quantity >= self.min_qty and quantity * price >= self.min_notional
