"""Stop-distance position sizing for long spot entries.

quantity = equity x risk_per_trade / (per-unit loss at the stop, including fees),
rounded down to the exchange step size, and never more than equity can buy (no leverage).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from tradecore.money import MoneyError, SymbolRules, to_decimal

__all__ = ["Rejection", "SizingResult", "size_long_position"]


class Rejection(StrEnum):
    BELOW_EXCHANGE_MINIMUM = "below_exchange_minimum"
    ZERO_AFTER_ROUNDING = "zero_after_rounding"


@dataclass(frozen=True, slots=True)
class SizingResult:
    quantity: Decimal
    notional: Decimal
    risk_budget: Decimal
    risk_at_stop: Decimal
    rejection: Rejection | None

    @property
    def accepted(self) -> bool:
        return self.rejection is None


def size_long_position(  # noqa: PLR0913 - every input is a distinct, required money value
    *,
    equity: Decimal,
    risk_per_trade: Decimal,
    entry_price: Decimal,
    stop_price: Decimal,
    fee_rate: Decimal,
    rules: SymbolRules,
) -> SizingResult:
    equity = to_decimal(equity, name="equity")
    risk_per_trade = to_decimal(risk_per_trade, name="risk_per_trade")
    entry_price = to_decimal(entry_price, name="entry_price")
    stop_price = to_decimal(stop_price, name="stop_price")
    fee_rate = to_decimal(fee_rate, name="fee_rate")

    if equity <= 0:
        raise MoneyError("equity must be > 0")
    if not Decimal(0) < risk_per_trade < Decimal(1):
        raise MoneyError("risk_per_trade must be between 0 and 1")
    if entry_price <= 0 or stop_price <= 0:
        raise MoneyError("prices must be > 0")
    if stop_price >= entry_price:
        raise MoneyError("a long entry needs stop_price < entry_price")
    if not Decimal(0) <= fee_rate < Decimal(1):
        raise MoneyError("fee_rate must be in [0, 1)")

    risk_budget = equity * risk_per_trade
    loss_per_unit = (entry_price - stop_price) + fee_rate * (entry_price + stop_price)
    raw_quantity = risk_budget / loss_per_unit
    affordable = equity / (entry_price * (Decimal(1) + fee_rate))
    quantity = rules.round_quantity(min(raw_quantity, affordable))

    rejection: Rejection | None = None
    if quantity <= 0:
        rejection = Rejection.ZERO_AFTER_ROUNDING
    elif not rules.meets_minimums(quantity, entry_price):
        rejection = Rejection.BELOW_EXCHANGE_MINIMUM
    if rejection is not None:
        quantity = Decimal(0) * rules.step_size

    return SizingResult(
        quantity=quantity,
        notional=quantity * entry_price,
        risk_budget=risk_budget,
        risk_at_stop=quantity * loss_per_unit,
        rejection=rejection,
    )
