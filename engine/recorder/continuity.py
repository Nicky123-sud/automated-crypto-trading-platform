"""Finds what the recorder missed (S3-15, #324): order books by time, trades by number. No IO here.

Binance numbers a pair's aggregated trades without a hole, so a missing trade is always seen and
counted. Order books have no such number: more than :data:`LATE` intervals without one is a gap.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final, NamedTuple

__all__ = ["LATE", "Continuity", "Missed"]

LATE: Final = 3  # intervals; a book that is built again after a skipped update takes less


class Missed(NamedTuple):
    pair: str
    series: str
    missing: int
    start: datetime  # the last row before the gap
    end: datetime  # the first row after it


@dataclass
class Continuity:
    """The last order book and trade recorded per pair, over reconnects and restarts."""

    interval: timedelta
    books: dict[str, datetime] = field(default_factory=dict)
    trades: dict[str, tuple[int, datetime]] = field(default_factory=dict)

    def snapshot(self, pair: str, at: datetime) -> list[Missed]:
        last = self.books.get(pair)
        if last is not None and at <= last:
            return []
        self.books[pair] = at
        if last is None or at - last <= LATE * self.interval:
            return []
        return [Missed(pair, "book", (at - last) // self.interval - 1, last, at)]

    def trade(self, pair: str, number: int, at: datetime) -> list[Missed]:
        last = self.trades.get(pair)
        if last is not None and number <= last[0]:
            return []
        self.trades[pair] = (number, at)
        if last is None or number == last[0] + 1:
            return []
        return [Missed(pair, "trades", number - last[0] - 1, last[1], max(at, last[1]))]
