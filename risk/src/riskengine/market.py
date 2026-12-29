"""What the market looks like at the moment of a decision (S4-28 step 2, #426; ADR-019).

The permission gate's market inputs for a **practice** account, measured here from tables only our
own services can write:

- ``atr_pct``: the average true range of the 14 newest closed candles of the approved size, as a
  fraction of the last close (``candles``, written by the candle service);
- ``spread_fraction`` and ``depth_multiple``: from the newest order book of the pair
  (``market_books``, written by the practice feed). Depth is the money offered within the approved
  ``depth_band_fraction`` of the middle price, on the thinner side, compared with the largest order
  the caps allow. The real order is never larger;
- ``data_age_seconds``: the older of the price the books are valued with and the order book;
- ``exchange_healthy``: the feed's newest round got every answer and the exchange says that the
  pair is trading.

A value that is missing, malformed, older than :data:`MAX_AGE` or from the future is ``None``, and
the gate refuses it as unavailable. There is no second source and no older value to fall back to.
A testnet account gets none of these: its source is an open question (ADR-019, question 8).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine import gate
from riskengine.checks import PreTrade
from riskengine.equity import MARK_MAX_AGE, Mark, utc
from riskengine.practice import MARK_AHEAD
from tradecore.volatility import ATR_PERIOD, atr_fraction

__all__ = ["MAX_AGE", "Book", "Round", "age", "measured", "read_round", "write_round"]

EXCHANGE: Final = "binance"
MAX_AGE: Final = MARK_MAX_AGE  # ADR-019: 30 s; the approved max_data_age_seconds may be shorter
EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
ZERO: Final = Decimal(0)
SIZES: Final[Mapping[str, timedelta]] = {
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "4h": timedelta(hours=4),
    "1d": timedelta(days=1),
}

Level = tuple[Decimal, Decimal]  # price, quantity


def _side(raw: object, *, falling: bool) -> tuple[Level, ...]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("a side of the book is empty")
    levels: list[Level] = []
    for entry in raw:
        if not isinstance(entry, list) or len(entry) != 2:
            raise ValueError("a level of the book has the wrong shape")
        if not all(isinstance(value, str) for value in entry):  # a JSON number would be a float
            raise ValueError("a level of the book is not text")
        try:
            price, quantity = Decimal(entry[0]), Decimal(entry[1])
        except InvalidOperation:
            raise ValueError("a level of the book is not a number") from None
        if not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity <= 0:
            raise ValueError("a level of the book is not positive")
        if levels and (price >= levels[-1][0] if falling else price <= levels[-1][0]):
            raise ValueError("the book is not in order")
        levels.append((price, quantity))
    return tuple(levels)


@dataclass(frozen=True)
class Book:
    """One order book: best price first on both sides."""

    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    @classmethod
    def parse(cls, bids: object, asks: object) -> Book:
        """The book, or ``ValueError`` if anything in it is not as it must be."""
        book = cls(_side(bids, falling=True), _side(asks, falling=False))
        if book.bids[0][0] >= book.asks[0][0]:
            raise ValueError("the book is crossed")
        return book

    @property
    def middle(self) -> Decimal:
        return (self.bids[0][0] + self.asks[0][0]) / 2

    @property
    def spread_fraction(self) -> Decimal:
        return (self.asks[0][0] - self.bids[0][0]) / self.middle

    def depth(self, band: Decimal) -> Decimal:
        """The money offered within ``band`` of the middle price, on the thinner side. A book that
        ends inside the band counts only what was seen."""
        reach = self.middle * band
        low, high = self.middle - reach, self.middle + reach
        return min(
            sum((p * q for p, q in self.bids if p >= low), ZERO),
            sum((p * q for p, q in self.asks if p <= high), ZERO),
        )


@dataclass(frozen=True)
class Round:
    """What the feed learned about one pair in one round. ``asked_at`` is before its first request,
    so the answers are never older than it says."""

    symbol: str
    asked_at: datetime
    answered: bool  # every request of the round, for every pair
    trading: bool
    book: Book | None


async def write_round(conn: AsyncConnection, found: Sequence[Round]) -> None:
    """Replace each pair's row, unless a newer round is stored. A row from the future (a clock that
    was wrong) never blocks the rows after it."""
    for one in found:
        book = one.book
        await conn.execute(
            text(
                "INSERT INTO market_books AS m (symbol, asked_at, answered, trading, bids, asks)"
                " VALUES (:s, :at, :answered, :trading, CAST(:bids AS jsonb), CAST(:asks AS jsonb))"
                " ON CONFLICT (symbol) DO UPDATE SET asked_at = excluded.asked_at,"
                " answered = excluded.answered, trading = excluded.trading,"
                " bids = excluded.bids, asks = excluded.asks"
                " WHERE m.asked_at < excluded.asked_at OR m.asked_at > clock_timestamp()"
            ),
            {
                "s": one.symbol,
                "at": one.asked_at,
                "answered": one.answered,
                "trading": one.trading,
                "bids": None if book is None else _json(book.bids),
                "asks": None if book is None else _json(book.asks),
            },
        )


def _json(levels: Sequence[Level]) -> str:
    return "[" + ",".join(f'["{price:f}","{quantity:f}"]' for price, quantity in levels) + "]"


async def read_round(conn: AsyncConnection, symbol: str) -> Round | None:
    """The newest round of the pair. A book that is not as it must be is no book."""
    row = (
        await conn.execute(
            text(
                "SELECT asked_at, answered, trading, bids, asks FROM market_books WHERE symbol = :s"
            ),
            {"s": symbol},
        )
    ).one_or_none()
    if row is None:
        return None
    try:
        book = Book.parse(row.bids, row.asks)
    except ValueError:
        book = None
    return Round(symbol, row.asked_at, row.answered, row.trading, book)


def age(at: datetime, now: datetime) -> Decimal | None:
    """Seconds since ``at``, or ``None`` if it is too old or from the future. A few seconds ahead
    are two clocks, or a row stored while the request was decided, and count as no age."""
    passed = now - utc(at)
    if not -MARK_AHEAD <= passed <= MAX_AGE:
        return None
    return Decimal(max(passed, timedelta(0)) // timedelta(microseconds=1)) / 1_000_000


async def _atr(conn: AsyncConnection, symbol: str, size: str, now: datetime) -> Decimal | None:
    """From exactly the candles that must be there: the one that closed last and the 14 before it.
    One candle more may be there already, stored by a clock just ahead of this one; it is left out.
    A later one is from the future, and then none of them is trusted."""
    step = SIZES[size]
    newest = now - (now - EPOCH) % step - step
    rows: Sequence[Any] = (
        await conn.execute(
            text(
                "SELECT open_time, high, low, close FROM candles WHERE exchange = :e"
                " AND symbol = :s AND timeframe = :t AND open_time >= :first ORDER BY open_time"
                " LIMIT :most"
            ),
            {
                "e": EXCHANGE,
                "s": symbol,
                "t": size,
                "first": newest - ATR_PERIOD * step,
                "most": ATR_PERIOD + 3,
            },
        )
    ).all()
    due = [newest - back * step for back in range(ATR_PERIOD, -1, -1)]
    times = [utc(row.open_time) for row in rows]
    if times not in (due, [*due, newest + step]):
        return None
    return atr_fraction(rows[: len(due)])


async def measured(  # noqa: PLR0913 - what the inputs depend on
    conn: AsyncConnection,
    pre: PreTrade,
    *,
    symbol: str,
    size: str | None,
    equity: Decimal | None,
    marks: Mapping[str, Mark],
    now: datetime,
) -> PreTrade:
    """``pre`` with the market inputs of the gate. ``size`` is the approved candle size; without an
    approved configuration there is none, and volatility and depth stay unknown."""
    now = utc(now)
    inputs = pre.gate_inputs
    if size is not None:
        inputs = replace(inputs, atr_pct=await _atr(conn, symbol, size, now))
    latest = await read_round(conn, symbol)
    asked = None if latest is None else age(latest.asked_at, now)
    if latest is None or asked is None:
        return replace(pre, gate_inputs=inputs)
    inputs = replace(inputs, exchange_healthy=latest.answered and latest.trading)
    book = latest.book
    if book is None:
        return replace(pre, gate_inputs=inputs)
    mark = marks.get(symbol)
    priced = None if mark is None else age(mark.at, now)
    inputs = replace(
        inputs,
        spread_fraction=book.spread_fraction,
        data_age_seconds=None if priced is None else max(asked, priced),
    )
    limits = None if pre.gate is None else gate.thresholds(pre.gate, "liquidity")
    band = None if limits is None else limits["depth_band_fraction"]
    if size is not None and pre.caps is not None and equity is not None and equity > 0:
        largest = pre.caps.per_pair * equity
        if isinstance(band, Decimal):
            inputs = replace(inputs, depth_multiple=book.depth(band) / largest)
    return replace(pre, gate_inputs=inputs)
