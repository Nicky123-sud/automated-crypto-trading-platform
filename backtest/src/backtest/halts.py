"""The candles Binance itself does not have, named one by one (TD-76, #463).

A missing candle refuses a run, because the data is then incomplete (S3-04 decision 4). There is
one exception: Binance halted spot trading on 24 March 2023, and the exchange has no candle for
that time. No download can bring it. :data:`NEVER_TRADED` names those candles by pair, candle size,
first and last one, and says where that was checked. Only a gap that equals an entry **exactly**
is passed over (``backtest.candles.load_candles``); one candle more or less, another pair or
another size refuses the run as before.

This is no tolerance for gaps, and no price is ever made up for such a candle. An entry needs a
source at the exchange and the owner's "merge N".
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Final, Protocol

__all__ = [
    "NEVER_TRADED",
    "NOTHING",
    "Closed",
    "NeverTraded",
    "closed_times",
    "closes",
    "passed_over",
    "passed_over_text",
]

Closed = Mapping[str, frozenset[datetime]]  # per pair, the open times nothing traded in
NOTHING: Final[Closed] = {}


@dataclass(frozen=True, slots=True)
class NeverTraded:
    pair: str
    timeframe: str
    step: timedelta
    first: datetime  # open time of the first candle Binance does not have
    last: datetime  # and of the last one
    source: str

    @property
    def times(self) -> frozenset[datetime]:
        count = (self.last - self.first) // self.step + 1
        return frozenset(self.first + i * self.step for i in range(count))


_SOURCE: Final = "GET /api/v3/klines at data-api.binance.vision, read on 29 December 2026"
_HOUR: Final = datetime(2023, 3, 24, 13, 0, tzinfo=UTC)
_MINUTES: Final = (
    datetime(2023, 3, 24, 12, 40, tzinfo=UTC),
    datetime(2023, 3, 24, 13, 59, tzinfo=UTC),
)
_1H, _1M = timedelta(hours=1), timedelta(minutes=1)

# The 1m entries are the same halt: slippage is charged on 1-minute candles (TD-46).
NEVER_TRADED: Final = (
    NeverTraded("BTC/USDT", "1h", _1H, _HOUR, _HOUR, _SOURCE),
    NeverTraded("ETH/USDT", "1h", _1H, _HOUR, _HOUR, _SOURCE),
    NeverTraded("BNB/USDT", "1h", _1H, _HOUR, _HOUR, _SOURCE),
    NeverTraded("BTC/USDT", "1m", _1M, *_MINUTES, _SOURCE),
    NeverTraded("ETH/USDT", "1m", _1M, *_MINUTES, _SOURCE),
    NeverTraded("BNB/USDT", "1m", _1M, *_MINUTES, _SOURCE),
)


class _Closing(Protocol):
    @property
    def open_time(self) -> datetime: ...
    @property
    def close(self) -> Decimal: ...


def _within(
    pairs: Sequence[str], timeframes: Sequence[str], start: datetime, end: datetime
) -> list[NeverTraded]:
    return [
        e
        for e in NEVER_TRADED
        if e.pair in pairs and e.timeframe in timeframes and start <= e.first and e.last < end
    ]


def closed_times(pairs: Sequence[str], timeframe: str, start: datetime, end: datetime) -> Closed:
    """The named open times inside ``[start, end)`` for candles of ``timeframe``."""
    return {e.pair: e.times for e in _within(pairs, [timeframe], start, end)}


def closes(
    candles: Sequence[_Closing], closed: frozenset[datetime], step: timedelta
) -> dict[datetime, Decimal]:
    """Each candle's close by its open time, and the last close before it for a time in ``closed``.

    It is there so that a position keeps its last known value while nothing trades. It is never
    a price to trade at."""
    found = {c.open_time: c.close for c in candles}
    if closed and found:
        last = max(found)
        for at in sorted(closed):
            if at not in found and at < last and at - step in found:
                found[at] = found[at - step]
    return found


def passed_over(
    pairs: Sequence[str], timeframe: str, start: datetime, end: datetime
) -> list[dict[str, Any]]:
    """What a report names: the run's own candles and the 1-minute ones its costs come from."""
    return [
        {
            "pair": e.pair,
            "timeframe": e.timeframe,
            "first": e.first.isoformat(),
            "last": e.last.isoformat(),
            "candles": len(e.times),
            "used_for": "the strategy" if e.timeframe == timeframe else "the costs only",
            "source": e.source,
        }
        for e in _within(pairs, sorted({timeframe, "1m"}), start, end)
    ]


def passed_over_text(report: Mapping[str, Any]) -> str:
    """The report's line about it, with what it does to the strategy's indicators."""
    found = report["passed_over"]
    if not found:
        return "- Passed over because Binance never traded: none"
    named = "; ".join(
        f"{e['pair']} {e['timeframe']} {e['first']} to {e['last']} ({e['candles']}, for"
        f" {e['used_for']})"
        for e in found
    )
    line = (
        f"- Passed over because Binance never traded: {named}. Its minutes before a halt can have"
        " no volume; a market order due in one of them is `no_data`, and the run has no verdict."
    )
    if all(e["used_for"] != "the strategy" for e in found):
        return line
    return (
        f"{line} Freqtrade puts a flat candle"
        " without volume in the place of a missing one. So the strategy's averages count the last"
        " price once more, and its measures of movement come out a little lower for a while."
        " No entry is taken on that candle or straight after it."
    )
