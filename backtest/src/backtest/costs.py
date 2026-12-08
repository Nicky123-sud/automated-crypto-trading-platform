"""The cost-model hook (S3-02); the real fee, spread and slippage model is S3-03.

``NoCost`` exists so the fill rules can be tested on their own. It is named for what it is, every
result produced with it carries ``cost_model == "none"``, and S3-04 refuses it in any report.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal, Protocol

__all__ = ["CostModel", "NoCost", "Side"]

Side = Literal["buy", "sell"]


class CostModel(Protocol):
    """Adjusts a pessimistic fill for trading costs. Prices and fees are Decimal, never float."""

    @property
    def name(self) -> str: ...

    def price(self, side: Side, price: Decimal) -> Decimal:
        """The fill price after spread and slippage (never better for the trader)."""
        ...

    def fee(self, side: Side, price: Decimal, quantity: Decimal) -> Decimal:
        """The fee in the quote asset for this fill."""
        ...


class NoCost:
    """No costs at all. For testing the fill rules only; never for a reported result."""

    @property
    def name(self) -> str:
        return "none"

    def price(self, side: Side, price: Decimal) -> Decimal:
        return price

    def fee(self, side: Side, price: Decimal, quantity: Decimal) -> Decimal:
        return Decimal(0)
