"""Trading costs for simulated fills (S3-02 hook; S3-03 model, ADR-005).

Each fill is charged a ``CostBreakdown`` in the quote currency: the exchange fee, half the spread
and size-dependent slippage. Costs are reported beside the pessimistic fill price, never folded
into it, so every component stays visible.

- ``NoCost``: no costs. For testing the fill rules only; S3-04 refuses it in any report.
- ``RealisticCosts``: fees from a versioned table (Binance public spot base tier, **Provisional
  until O2**), half-spread from recorded order books (median by UTC hour, else the symbol's
  all-hours median; no data for a symbol at all fails construction), and slippage
  ``k * atr * (size / volume) ** alpha`` per unit of size, with ``k`` and ``alpha`` from a
  calibration file. Zero or missing volume or ATR refuses the fill (``None`` → ``no_data``): never
  zero slippage. ``multiplier`` 2 doubles every component exactly (the doubled-cost stress test).

Decimal only. Fractional powers use ``Decimal`` arithmetic with a fixed context precision of 28.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Final, Literal, Protocol

from tradecore.money import MoneyError, to_decimal

__all__ = [
    "KNOWN_FEE_TABLES",
    "CostBreakdown",
    "CostModel",
    "FeeTable",
    "FillContext",
    "NoCost",
    "OrderKind",
    "RealisticCosts",
    "Side",
    "SlippageParams",
    "SpreadTable",
    "load_fee_table",
]

Side = Literal["buy", "sell"]
OrderKind = Literal["limit", "market", "stop"]
KNOWN_FEE_TABLES: Final = frozenset({"binance_spot_v1"})
PRECISION: Final = 28
ZERO: Final = Decimal(0)


@dataclass(frozen=True, slots=True)
class FillContext:
    """What the cost model needs about one fill."""

    symbol: str
    side: Side
    kind: OrderKind  # a filled limit pays maker; market and stop fills pay taker
    price: Decimal
    quantity: Decimal
    at: datetime
    volume: Decimal | None  # base asset traded in the fill's **minute** (TD-46)
    atr: Decimal | None  # 14-minute average true range at that minute (quote per unit)


@dataclass(frozen=True, slots=True)
class CostBreakdown:
    fee: Decimal
    half_spread: Decimal
    slippage: Decimal
    total: Decimal

    @classmethod
    def of(cls, fee: Decimal, half_spread: Decimal, slippage: Decimal) -> CostBreakdown:
        return cls(fee, half_spread, slippage, fee + half_spread + slippage)


NO_COSTS: Final = CostBreakdown.of(ZERO, ZERO, ZERO)


class CostModel(Protocol):
    """Charges one fill; ``None`` means the inputs are missing and the fill is ``no_data``."""

    @property
    def name(self) -> str: ...

    def costs(self, fill: FillContext) -> CostBreakdown | None: ...


class NoCost:
    """No costs at all. For testing the fill rules only; never for a reported result."""

    @property
    def name(self) -> str:
        return "none"

    def costs(self, fill: FillContext) -> CostBreakdown | None:
        return NO_COSTS


# Fees ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FeeTable:
    version: str
    maker: Decimal  # fraction of notional, e.g. 0.001 = 0.1%
    taker: Decimal
    source: str
    checked: str
    status: str

    def rate(self, kind: OrderKind) -> Decimal:
        return self.maker if kind == "limit" else self.taker


def _nonnegative(value: object, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, Decimal | int | str):
        raise MoneyError(f"{name} must be a decimal number, not {type(value).__name__}")
    result = to_decimal(value, name=name)
    if result < 0:
        raise MoneyError(f"{name} must be >= 0")
    return result


def load_fee_table(path: Path) -> FeeTable:
    """Read a fee table; numbers become Decimal straight from the TOML text (no float)."""
    with path.open("rb") as handle:
        data = tomllib.load(handle, parse_float=Decimal)
    version = data.get("version")
    if version not in KNOWN_FEE_TABLES:
        raise MoneyError(f"unknown fee table version {version!r}")
    return FeeTable(
        version=str(version),
        maker=_nonnegative(data.get("maker"), "maker"),
        taker=_nonnegative(data.get("taker"), "taker"),
        source=str(data.get("source", "")),
        checked=str(data.get("checked", "")),
        status=str(data.get("status", "")),
    )


# Spread -------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SpreadTable:
    """Median half-spread as a fraction of the price, per symbol and UTC hour of day."""

    by_symbol: Mapping[str, Mapping[int, Decimal]]
    _overall: dict[str, Decimal] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        for symbol, hours in self.by_symbol.items():
            if not hours:
                raise MoneyError(f"no spread data for {symbol}")
            for hour, value in hours.items():
                if not 0 <= hour <= 23:  # hours of the day
                    raise MoneyError(f"hour {hour} is out of range")
                _nonnegative(value, "half_spread")
            ordered = sorted(hours.values())
            middle = len(ordered) // 2
            median = (
                ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
            )
            self._overall[symbol] = median

    def fraction(self, symbol: str, at: datetime) -> Decimal | None:
        hours = self.by_symbol.get(symbol)
        if hours is None:
            return None
        return hours.get(at.hour, self._overall[symbol])


# Slippage -----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SlippageParams:
    k: Decimal
    alpha: Decimal
    version: str

    def __post_init__(self) -> None:
        _nonnegative(self.k, "k")
        if _nonnegative(self.alpha, "alpha") <= 0:
            raise MoneyError("alpha must be > 0")

    def per_unit(self, size: Decimal, volume: Decimal, atr: Decimal) -> Decimal:
        """``k * atr * (size / volume) ** alpha``: price impact per unit, in quote currency."""
        with localcontext() as context:
            context.prec = PRECISION
            return self.k * atr * (size / volume) ** self.alpha


# The model ----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RealisticCosts:
    fees: FeeTable
    spreads: SpreadTable
    slippage: SlippageParams
    multiplier: int = 1

    def __post_init__(self) -> None:
        if self.multiplier not in {1, 2}:
            raise MoneyError("multiplier must be 1 or 2")

    @property
    def name(self) -> str:
        return f"{self.fees.version}+{self.slippage.version}+x{self.multiplier}"

    def costs(self, fill: FillContext) -> CostBreakdown | None:
        volume, atr = fill.volume, fill.atr
        if volume is None or atr is None or volume <= 0 or atr <= 0:
            return None  # never zero slippage on missing data: the fill is no_data
        spread = self.spreads.fraction(fill.symbol, fill.at)
        if spread is None:
            return None
        notional = fill.price * fill.quantity
        m = Decimal(self.multiplier)
        fee = notional * self.fees.rate(fill.kind) * m
        half_spread = notional * spread * m
        slip = self.slippage.per_unit(fill.quantity, volume, atr) * fill.quantity * m
        return CostBreakdown.of(fee, half_spread, slip)

    def round_trip_cost(  # noqa: PLR0913 - the inputs of one entry and its exit
        self,
        symbol: str,
        size: Decimal,
        at: datetime,
        *,
        price: Decimal,
        volume: Decimal,
        atr: Decimal,
    ) -> CostBreakdown | None:
        """Entry plus exit at the same size, both charged as taker (the conservative case),
        for the permission gate (S4-06). ``volume`` and ``atr`` are 1-minute values (TD-46)."""
        legs = [
            self.costs(FillContext(symbol, side, "market", price, size, at, volume, atr))
            for side in ("buy", "sell")
        ]
        if legs[0] is None or legs[1] is None:
            return None
        return CostBreakdown.of(
            legs[0].fee + legs[1].fee,
            legs[0].half_spread + legs[1].half_spread,
            legs[0].slippage + legs[1].slippage,
        )
