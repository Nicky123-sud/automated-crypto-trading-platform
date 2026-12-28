"""Made-up prices for the tests: no market data, no result and no tuned value (A32)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from backtest.candles import TIMEFRAMES
from backtest.fills import Candle
from ml.market import Book, Level

D = Decimal
MINUTE = timedelta(minutes=1)
START = datetime(2024, 1, 1, tzinfo=UTC)
Row = tuple[Decimal, Decimal, Decimal, Decimal, Decimal]  # open, high, low, close, volume


def noise(seed: int, below: int) -> int:
    """The same number for the same seed on every machine."""
    return (seed * 1_103_515_245 + 12_345) % 2_147_483_648 // 1_000 % below


def minute(at: datetime, seed: int, scale: int = 1) -> Candle:
    price = D(1_000 + noise(seed, 400)) * scale
    close = price + noise(seed + 7, 21) - 10
    return Candle(
        at,
        price,
        max(price, close) + noise(seed + 3, 5),
        min(price, close) - noise(seed + 5, 5),
        close,
        D(1 + noise(seed + 11, 50)) * scale,
    )


def minutes(count: int, *, start: datetime = START, scale: int = 1, seed: int = 0) -> list[Candle]:
    return [minute(start + i * MINUTE, seed + i, scale) for i in range(count)]


def book(at: datetime, seed: int, *, scale: int = 1, levels: int = 20) -> Book:
    middle = D(1_000 + noise(seed, 400)) * scale
    bids = tuple((middle - 1 - i, D(1 + noise(seed + i, 9))) for i in range(levels))
    asks = tuple((middle + 1 + i, D(1 + noise(seed + 50 + i, 9))) for i in range(levels))
    return Book(at, seed, bids, asks)


def flat(value: int | str, volume: int = 1) -> Row:
    price = D(value)
    return price, price, price, price, D(volume)


def split(size: str, rows: Sequence[Row], *, end: datetime) -> list[Candle]:
    """1-minute candles that add up to these candles of ``size``; the last one closes at ``end``."""
    step = TIMEFRAMES[size]
    out: list[Candle] = []
    for index, (first, high, low, close, volume) in enumerate(rows):
        at = end - (len(rows) - index) * step
        out.append(Candle(at, first, high, low, close, D(0)))
        out += [
            Candle(at + i * MINUTE, close, close, close, close, D(0))
            for i in range(1, step // MINUTE - 1)
        ]
        out.append(Candle(at + step - MINUTE, close, close, close, close, volume))
    return out


def ladder(prices: Sequence[Decimal], money: int) -> tuple[Level, ...]:
    """Levels that each hold ``money``."""
    return tuple((p, D(money) / p) for p in prices)
