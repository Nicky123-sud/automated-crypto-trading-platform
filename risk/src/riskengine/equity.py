"""Equity from balances and marks, Decimal only (S4-03, #61; FR-22).

``equity = free + locked quote + sum(base quantity x mark)`` in USDT. The mark is the **best bid**
(conservative for a long position). A mark that is missing, not positive, older than
:data:`MARK_MAX_AGE` (S2-07's stale threshold) or later than ``now`` makes equity **unknown**
(``None``), and unknown equity refuses every entry. A balance in an asset that is not one of the
approved pairs' base assets (A30) is valued at zero: lower equity is the conservative side for the
floor and the daily loss limit.

Every time is an aware datetime in UTC (A44); a naive one is refused with :class:`EquityError`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Final

__all__ = [
    "BASES",
    "MARK_MAX_AGE",
    "QUOTE",
    "Balance",
    "EquityError",
    "Mark",
    "compute_equity",
    "utc",
]

QUOTE: Final = "USDT"
BASES: Final = {"BTC": "BTC/USDT", "ETH": "ETH/USDT", "BNB": "BNB/USDT"}  # A30, ADR-013
MARK_MAX_AGE: Final = timedelta(seconds=30)  # S2-07: a price older than 30 s is stale
ZERO: Final = Decimal(0)


class EquityError(ValueError):
    """The inputs cannot be valued: a naive time, a negative or non-Decimal amount, a duplicate."""


def utc(moment: datetime) -> datetime:
    """``moment`` in UTC; a naive datetime is refused (A44: every timestamp is UTC)."""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise EquityError("naive datetime refused: every time is an aware UTC datetime")
    return moment.astimezone(UTC)


def _amount(name: str, value: object) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise EquityError(f"{name} must be a finite Decimal")
    if value < 0:
        raise EquityError(f"{name} must not be negative")
    return value


@dataclass(frozen=True)
class Balance:
    asset: str
    free: Decimal
    locked: Decimal

    def __post_init__(self) -> None:
        _amount(f"{self.asset} free", self.free)
        _amount(f"{self.asset} locked", self.locked)

    @property
    def total(self) -> Decimal:
        return self.free + self.locked


@dataclass(frozen=True)
class Mark:
    symbol: str
    bid: Decimal
    at: datetime

    def __post_init__(self) -> None:
        _amount(f"{self.symbol} bid", self.bid)
        utc(self.at)


def compute_equity(
    balances: Iterable[Balance], marks: Mapping[str, Mark], now: datetime
) -> Decimal | None:
    """Equity in USDT, or ``None`` (unknown) if a held base asset has no fresh, positive mark."""
    now = utc(now)
    seen: set[str] = set()
    total = ZERO
    for balance in balances:
        if balance.asset in seen:
            raise EquityError(f"{balance.asset} is listed twice")
        seen.add(balance.asset)
        if balance.asset == QUOTE:
            total += balance.total
            continue
        symbol = BASES.get(balance.asset)
        if symbol is None or balance.total == ZERO:
            continue  # not an approved base asset (valued at zero), or nothing held
        mark = marks.get(symbol)
        if mark is None or mark.symbol != symbol or mark.bid <= ZERO:
            return None
        age = now - utc(mark.at)
        if age < timedelta(0) or age > MARK_MAX_AGE:
            return None
        total += balance.total * mark.bid
    return total
