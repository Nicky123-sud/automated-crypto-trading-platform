"""From recorded fills to ledger postings: average cost, realised P&L and fees (S4-13 Part A).

Pure: no database, no exchange, no clock. ``Decimal`` only. The convention is the one proposed in
``docs/product/afrikafx/05-accounting-and-profit-allocation.md`` section 5.3 (a proposal; the owner
approves it by merging this ticket's PR):

- **Average cost** per base asset, spot and long only. A buy adds ``quantity x price`` plus its
  fee in USDT to the cost. A fee taken in the **base asset** changes the quantity instead: less is
  received on a buy, more leaves on a sell.
- **Realised P&L** of a sell: ``quantity x price - fee in USDT - cost of the quantity that left``.
  It is net of the sell's fee and of the buy fees inside the cost. A buy realises nothing.
- **Fee**: one row per fill with a fee, in the asset it was paid in, for reporting. It is already
  inside the P&L or the cost (``included_in_pnl``), so it is never subtracted twice.
- A fee in a **third asset** (BNB on another pair) needs its USDT value at the fill time. Without
  a rate nothing is guessed: :class:`UnvaluedFeeError` stops the postings (fail closed).
- A sell of more than the fills ever bought has no known cost: :class:`UnknownCostError` stops
  the postings. No P&L is invented for coins that came from elsewhere.

The replay is deterministic: the same fills in ``fills.id`` order always give the same postings,
so a rerun posts nothing twice and a posted row can be checked against its recomputed value.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Final, Literal

__all__ = [
    "QUOTE",
    "UNIT",
    "FillRow",
    "LedgerBlockedError",
    "Position",
    "Posting",
    "Replay",
    "UnknownCostError",
    "UnvaluedFeeError",
    "no_rate",
    "replay",
]

QUOTE: Final = "USDT"
UNIT: Final = Decimal("1E-18")  # capital_ledger.amount is NUMERIC(38, 18)
_PRECISION: Final = 60  # enough for every NUMERIC(38, 18) product; the result is rounded once
ZERO: Final = Decimal(0)

Rate = Callable[[str, datetime], Decimal | None]


class LedgerBlockedError(Exception):
    """The postings stop at a fill whose effect is not known; ``reason`` is a fixed word."""

    reason: str = "blocked"

    def __init__(self, fill_id: int) -> None:
        super().__init__(f"{self.reason}: fill {fill_id}")
        self.fill_id = fill_id


class UnknownCostError(LedgerBlockedError):
    reason = "unknown_cost"


class UnvaluedFeeError(LedgerBlockedError):
    reason = "unvalued_fee"


@dataclass(frozen=True)
class FillRow:
    id: int
    pair: str
    side: Literal["buy", "sell"]
    quantity: Decimal
    price: Decimal
    fee: Decimal
    fee_asset: str
    filled_at: datetime


@dataclass(frozen=True)
class Position:
    """What the fills left of one base asset, and what it cost in USDT."""

    quantity: Decimal = ZERO
    cost: Decimal = ZERO


@dataclass(frozen=True)
class Posting:
    entry_type: Literal["realised_pnl", "fee"]
    amount: Decimal  # signed: what it did to the account
    currency: str
    reference: str  # unique per account and type: the idempotency key
    details: Mapping[str, object]


@dataclass(frozen=True)
class Replay:
    postings: tuple[Posting, ...] = ()
    positions: Mapping[str, Position] = field(default_factory=dict)

    @property
    def open_cost(self) -> Decimal:
        return sum((p.cost for p in self.positions.values()), ZERO)

    def quantity(self, asset: str) -> Decimal:
        return self.positions.get(asset, Position()).quantity


def no_rate(_asset: str, _at: datetime) -> Decimal | None:
    """The default: no source of a third asset's price is approved, so none is assumed."""
    return None


def _unit(value: Decimal) -> Decimal:
    return value.quantize(UNIT, rounding=ROUND_HALF_EVEN)


def _fee_in_usdt(fill: FillRow, base: str, rate: Rate) -> Decimal:
    """The fee to charge in USDT; zero for a base-asset fee, which is taken as quantity."""
    if fill.fee == 0 or fill.fee_asset == base:
        return ZERO
    if fill.fee_asset == QUOTE:
        return fill.fee
    mark = rate(fill.fee_asset, fill.filled_at)
    if mark is None or not mark.is_finite() or mark <= 0:
        raise UnvaluedFeeError(fill.id)
    return _unit(fill.fee * mark)


def _leave(position: Position, quantity: Decimal, fill_id: int) -> tuple[Position, Decimal]:
    """Take ``quantity`` out at average cost: the remaining position and the cost that left.
    Taking everything takes the whole cost, so no rounding is ever left behind."""
    if quantity > position.quantity:
        raise UnknownCostError(fill_id)
    if quantity == position.quantity:
        return Position(), position.cost
    cost = _unit(position.cost * quantity / position.quantity)
    return Position(position.quantity - quantity, position.cost - cost), cost


def replay(fills: Iterable[FillRow], *, rate: Rate = no_rate) -> Replay:
    """Every posting and the open positions after ``fills`` (one account, in ``fills.id`` order)."""
    postings: list[Posting] = []
    positions: dict[str, Position] = {}
    with localcontext() as context:
        context.prec = _PRECISION
        for fill in fills:
            base, quote = fill.pair.split("/")
            if quote != QUOTE:
                raise ValueError("every approved pair is quoted in USDT (A30)")
            fee_usdt = _fee_in_usdt(fill, base, rate)
            in_base = fill.fee if fill.fee_asset == base else ZERO
            notional = _unit(fill.quantity * fill.price)
            held = positions.get(base, Position())
            common: dict[str, object] = {"fill_id": fill.id, "pair": fill.pair}
            if fill.side == "buy":
                bought = Position(held.quantity + fill.quantity, held.cost + notional + fee_usdt)
                # Less was received: the whole cost stays on the smaller quantity.
                if in_base > bought.quantity:
                    raise UnknownCostError(fill.id)
                positions[base] = Position(bought.quantity - in_base, bought.cost)
            else:
                positions[base], cost = _leave(held, fill.quantity + in_base, fill.id)
                postings.append(
                    Posting(
                        "realised_pnl",
                        _unit(notional - fee_usdt - cost),
                        QUOTE,
                        f"fill:{fill.id}",
                        {**common, "cost": format(cost, "f")},
                    )
                )
            if fill.fee > 0:
                postings.append(
                    Posting(
                        "fee",
                        -_unit(fill.fee),
                        fill.fee_asset,
                        f"fill:{fill.id}",
                        {
                            **common,
                            "included_in_pnl": True,
                            "usdt_value": format(
                                _unit(fill.fee * fill.price) if in_base else fee_usdt, "f"
                            ),
                        },
                    )
                )
    return Replay(tuple(postings), positions)
