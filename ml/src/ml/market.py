"""What was known about one pair at one moment (S5-02, #75).

A feature never sees the history itself. It sees a :class:`View`: the closed candles and the newest
order book at ``as_of``. Candles are looked up by the exact time they must have opened at, counted
back from ``as_of``, so a later candle is never read and a missing one is noticed instead of
stepped over.

- A candle counts only once it is closed: ``open_time + size <= as_of``.
- Larger candles are built from :data:`BASE` candles, and only from a full set of them. The candle
  that is still being built at ``as_of`` does not exist yet.
- A book counts from its exchange time, and only while it is younger than :data:`BOOK_MAX_AGE`.
- Anything missing makes the answer ``None``. Nothing is filled in or carried forward.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Final

from backtest.candles import TIMEFRAMES
from backtest.fills import Candle

from tradecore.money import MoneyError, to_decimal

__all__ = ["BASE", "BOOK_MAX_AGE", "Book", "Books", "Candles", "Level", "View"]

BASE: Final = "1m"  # every larger candle is built from these
BOOK_MAX_AGE: Final = timedelta(seconds=30)  # as old as the permission gate allows (ADR-019)
EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)

Level = tuple[Decimal, Decimal]  # price, quantity


def _aware(at: datetime, name: str) -> datetime:
    if at.tzinfo is None:
        raise ValueError(f"{name} needs a time zone (A44)")
    return at.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class Candles:
    """One pair's :data:`BASE` candles, found by their open time."""

    by_time: Mapping[datetime, Candle]

    @classmethod
    def of(cls, candles: Iterable[Candle]) -> Candles:
        by_time: dict[datetime, Candle] = {}
        for candle in candles:
            if by_time.setdefault(candle.open_time, candle) != candle:
                raise ValueError(f"two different candles open at {candle.open_time.isoformat()}")
        return cls(by_time)


@dataclass(frozen=True, slots=True)
class Book:
    """One recorded order book, best price first on both sides."""

    exchange_ts: datetime
    update_id: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    def __post_init__(self) -> None:
        _aware(self.exchange_ts, "exchange_ts")
        for side, falling in ((self.bids, True), (self.asks, False)):
            if not side:
                raise MoneyError("a side of the book is empty")
            for price, quantity in side:
                if to_decimal(price, name="price") <= 0 or to_decimal(quantity, name="size") <= 0:
                    raise MoneyError("a level of the book is not positive")
            prices = [price for price, _ in side]
            if prices != sorted(set(prices), reverse=falling):
                raise MoneyError("the book is not in order")
        if self.bids[0][0] >= self.asks[0][0]:
            raise MoneyError("the book is crossed")


@dataclass(frozen=True, slots=True)
class Books:
    """One pair's order books, in exchange time."""

    books: tuple[Book, ...]
    times: tuple[datetime, ...]

    @classmethod
    def of(cls, books: Iterable[Book]) -> Books:
        ordered = tuple(sorted(books, key=lambda b: (b.exchange_ts, b.update_id)))
        return cls(ordered, tuple(b.exchange_ts for b in ordered))

    def newest(self, as_of: datetime) -> Book | None:
        """The last book at or before ``as_of``, unless it is too old to describe that moment."""
        position = bisect_right(self.times, as_of)
        if position == 0:
            return None
        found = self.books[position - 1]
        return found if as_of - found.exchange_ts <= BOOK_MAX_AGE else None


@dataclass(slots=True)
class View:
    """The market as it was known at ``as_of``. This is all a feature is given."""

    _candles: Candles
    _books: Books
    as_of: datetime
    _built: dict[tuple[str, datetime], Candle | None] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self.as_of = _aware(self.as_of, "as_of")

    @property
    def book(self) -> Book | None:
        return self._books.newest(self.as_of)

    def closed(self, size: str, count: int) -> list[Candle] | None:
        """The ``count`` newest closed candles of ``size``, oldest first, or ``None`` if any part
        of them is missing."""
        if count < 1:
            raise ValueError("ask for at least one candle")
        step = TIMEFRAMES[size]
        end = self.as_of - (self.as_of - EPOCH) % step  # the last moment a candle closed
        found: list[Candle] = []
        for back in range(count, 0, -1):
            candle = self._candle(size, end - back * step)
            if candle is None:
                return None
            found.append(candle)
        return found

    def _candle(self, size: str, opened: datetime) -> Candle | None:
        key = (size, opened)
        if key not in self._built:
            self._built[key] = self._build(opened, TIMEFRAMES[size])
        return self._built[key]

    def _build(self, opened: datetime, step: timedelta) -> Candle | None:
        base = TIMEFRAMES[BASE]
        parts: list[Candle] = []
        for index in range(step // base):
            part = self._candles.by_time.get(opened + index * base)
            if part is None:
                return None
            parts.append(part)
        volumes = [p.volume for p in parts if p.volume is not None]
        return Candle(
            open_time=opened,
            open=parts[0].open,
            high=max(p.high for p in parts),
            low=min(p.low for p in parts),
            close=parts[-1].close,
            volume=sum(volumes, Decimal(0)) if len(volumes) == len(parts) else None,
        )
