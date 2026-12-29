"""The market a fill met, minute by minute: volume and ATR for slippage (TD-46, #353).

Slippage is ``k * atr * (size / volume) ** alpha``, and ``backtest.calibrate`` fits ``k`` and
``alpha`` on the volume and the 14-minute ATR of the **1-minute** candle each trade fell in. The
model is only right on those same inputs: with the volume and ATR of a 4-hour candle the same
order would be charged a different amount. So a backtest on any timeframe takes them from here:

- a market order fills at a candle's open: the minute that opens there;
- a limit or a stop: the first minute of the candle that trades through its price.

A missing minute, too little history for the ATR, or no minute that reaches the price gives
``None``, and the cost model then refuses the fill (``no_data``): never a zero, never a guess.
Minutes the exchange itself never had (``backtest.halts``, TD-76) are passed over: no fill can have
been in them, and the ATR after them is measured on the minutes since then.
No minute after the fill's own is read. As in the calibration, the fill's own minute counts whole.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Final

from backtest.candles import EXCHANGE
from backtest.fills import ATR_PERIOD, Candle, atr_at
from backtest.halts import NOTHING, Closed

__all__ = ["MINUTE", "TIMEFRAME", "Liquidity", "Minutes", "MinutesUnreadableError", "from_database"]

TIMEFRAME: Final = "1m"  # the calibration's timeframe (``backtest.calibrate``)
MINUTE: Final = timedelta(minutes=1)
HISTORY: Final = ATR_PERIOD * MINUTE  # the ATR's candles and the close before them

Load = Callable[[str, datetime, datetime], Sequence[Candle]]  # pair, from (included), to (not)


class MinutesUnreadableError(OSError):
    """The database stopped answering during a run: there is no result, not a missing minute."""


@dataclass(frozen=True, slots=True)
class Liquidity:
    """What the cost model needs to know about the minute of one fill."""

    at: datetime
    volume: Decimal | None
    atr: Decimal | None


@dataclass
class Minutes:
    """1-minute candles, read a fill at a time (years of them do not fit in memory)."""

    load: Load
    digests: Mapping[str, str] = field(default_factory=dict)  # per pair, for the inputs hash
    missing: Mapping[str, int] = field(default_factory=dict)  # per pair, minutes not in the data
    close: Callable[[], None] = lambda: None
    closed: Closed = field(default_factory=lambda: NOTHING)  # minutes the exchange never had
    _known: dict[tuple[object, ...], Liquidity | None] = field(default_factory=dict, repr=False)

    @classmethod
    def of(cls, candles: Mapping[str, Sequence[Candle]]) -> Minutes:
        """From 1-minute candles already in memory."""
        by_pair = {pair: {c.open_time: c for c in series} for pair, series in candles.items()}

        def load(pair: str, start: datetime, end: datetime) -> list[Candle]:
            held, found, at = by_pair.get(pair, {}), [], start
            while at < end:
                if (candle := held.get(at)) is not None:
                    found.append(candle)
                at += MINUTE
            return found

        return cls(load)

    def opening(self, pair: str, at: datetime) -> Liquidity | None:
        """The minute that opens at ``at`` (a market order)."""
        return self._first(pair, at, at + MINUTE, None, None)

    def falls_to(
        self, pair: str, start: datetime, end: datetime, price: Decimal
    ) -> Liquidity | None:
        """The first minute in ``[start, end)`` whose low is at or below ``price``."""
        return self._first(pair, start, end, price, None)

    def rises_to(
        self, pair: str, start: datetime, end: datetime, price: Decimal
    ) -> Liquidity | None:
        """The first minute in ``[start, end)`` whose high is at or above ``price``."""
        return self._first(pair, start, end, None, price)

    def _first(
        self,
        pair: str,
        start: datetime,
        end: datetime,
        low: Decimal | None,
        high: Decimal | None,
    ) -> Liquidity | None:
        key = (pair, start, end, low, high)
        if key not in self._known:  # the 1x and the 2x cost runs ask the same questions
            self._known[key] = self._read(pair, start, end, low, high)
        return self._known[key]

    def _read(
        self,
        pair: str,
        start: datetime,
        end: datetime,
        low: Decimal | None,
        high: Decimal | None,
    ) -> Liquidity | None:
        closed = self.closed.get(pair, frozenset())
        since = start - HISTORY
        while since in closed:  # the last close before the halt is part of the ATR
            since -= MINUTE
        by_time = {c.open_time: c for c in self.load(pair, since, end)}
        at = start
        while at < end:
            candle = by_time.get(at)
            if candle is None and at in closed:
                at += MINUTE
                continue
            if candle is None:
                return None  # the fill could have been in the missing minute
            if (low is None or candle.low <= low) and (high is None or candle.high >= high):
                return Liquidity(at, candle.volume, atr_at(by_time, candle, MINUTE, closed))
            at += MINUTE
        return None


_SELECT: Final = (
    "SELECT open_time, open, high, low, close, volume FROM candles"
    " WHERE exchange = %(exchange)s AND symbol = %(pair)s AND timeframe = %(tf)s"
    " AND open_time >= %(start)s AND open_time < %(end)s ORDER BY open_time"
)


def from_database(conn: Any, pairs: Sequence[str], start: datetime, end: datetime) -> Minutes:
    """The period's 1-minute candles from the local ``candles`` table (a psycopg connection).

    Every row is read once here, for the digest and the count of missing minutes; the fills then
    read their own few. Nothing outside ``[start, end)`` is ever used, so the digest covers every
    value a cost can depend on. A pair without a single 1-minute candle refuses the run.
    """

    def bounds(pair: str, since: datetime, until: datetime) -> dict[str, object]:
        return {"exchange": EXCHANGE, "pair": pair, "tf": TIMEFRAME, "start": since, "end": until}

    expected = -((start - end) // MINUTE)
    digests: dict[str, str] = {}
    missing: dict[str, int] = {}
    for pair in pairs:
        digest, count = hashlib.sha256(), 0
        with conn.cursor(name="minutes") as rows:  # a server-side cursor: constant memory
            rows.itersize = 50_000
            rows.execute(_SELECT, bounds(pair, start, end))
            for at, *numbers in rows:
                line = [at.isoformat(), *(format(n, "f") for n in numbers)]
                digest.update((" ".join(line) + "\n").encode())
                count += 1
        if count == 0:
            raise ValueError(
                f"no 1m candles for {pair} in the period: slippage needs them (TD-46);"
                " download them first"
            )
        digests[pair], missing[pair] = digest.hexdigest(), expected - count

    def load(pair: str, since: datetime, until: datetime) -> list[Candle]:
        try:
            with conn.cursor() as cur:
                cur.execute(_SELECT, bounds(pair, max(since, start), min(until, end)))
                return [Candle(*row) for row in cur.fetchall()]
        except Exception as exc:
            raise MinutesUnreadableError(
                f"the 1m candles could not be read: {type(exc).__name__}"
            ) from exc

    return Minutes(load, digests, missing, conn.close)
