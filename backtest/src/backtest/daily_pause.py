"""No new entry for the rest of the UTC day after a 2% loss, as in the risk engine (TD-71, #451).

``simulate`` fills every intent by itself. :func:`apply` then goes through them in the order they
were asked for and asks what the risk service asks (``tradecore.dayloss``, the same code): how
much of the equity at 00:00 UTC is lost at this moment, open positions included? At 2% or more
the entry is refused, and so is every later one until the next 00:00 UTC. A refused entry never
became a trade, so its result counts nowhere. Exits are never touched.

Only what was known when the entry was asked for is used:

- The moment is the open of the candle the strategy entered on (``Intent.entry_time``).
- An open position is valued at the lower of the close before that moment and the open at it. What
  the price did inside earlier candles is not looked at, because the risk service does not look
  back either: it measures when it is asked. What it does later inside this candle is not used:
  refusing an entry because the candle is about to fall would flatter the strategy.
- A position that closes inside this candle still counts as open: nobody can see in a candle which
  came first.
- The equity at 00:00 UTC is measured the same way at that moment. The first day of a period
  starts with the starting balance.
- A price that is missing makes the equity unknown, and unknown counts as reached. In a candle the
  exchange never had (``backtest.halts``, TD-76) the last close before it is the price.

Costs are part of the equity, so a day can be paused at doubled costs and not at normal ones.

**What this cannot show:** Freqtrade made its entries without the pause. An entry that is refused
here would have left room for another one, which is not in the export. A trade whose exit has no
costs (``no_data``) is never counted as held; a report with one of those is refused anyway.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Final

from backtest.costs import NO_COSTS
from backtest.fills import Candle, Fill, Status
from backtest.halts import NOTHING, Closed, closes
from backtest.intents import Intent
from tradecore.config import APPROVED_CEILINGS
from tradecore.dayloss import daily_loss, limit_reached, midnight, trading_day

__all__ = ["DAILY_LOSS_LIMIT", "PAUSED", "apply"]

DAILY_LOSS_LIMIT: Final = APPROVED_CEILINGS["daily_loss_limit"]  # A5
PAUSED: Final[Status] = "daily_pause"
ZERO: Final = Decimal(0)


class _Book:
    """The simulated account as it moves forward in time."""

    def __init__(
        self,
        candles: Mapping[str, Sequence[Candle]],
        balance: Decimal,
        step: timedelta,
        closed: Closed,
    ) -> None:
        self._closes = {
            pair: closes(found, closed.get(pair, frozenset()), step)
            for pair, found in candles.items()
        }
        self._candles = {pair: {c.open_time: c for c in found} for pair, found in candles.items()}
        self._step = step
        self._cash = balance  # the balance and every result that is final
        self._held: list[Fill] = []

    def add(self, fill: Fill) -> None:
        if fill.status in {"filled", "open_at_end"}:
            self._held.append(fill)

    def equity(self, at: datetime) -> Decimal | None:
        """At the open of the candle ``at``. Asked for in time order only."""
        still: list[Fill] = []
        value, known = ZERO, True
        for fill in self._held:
            if fill.entry_time is None or fill.entry_price is None:
                raise ValueError("a filled trade needs its entry time and price")
            if fill.exit_time is not None and fill.exit_time < at:
                if fill.exit_price is None:
                    raise ValueError("a closed trade needs its exit price")
                gross = (fill.exit_price - fill.entry_price) * fill.quantity
                self._cash += gross - fill.entry_costs.total - fill.exit_costs.total
                continue
            still.append(fill)
            if fill.entry_time >= at:
                continue  # it was asked for, but is not bought yet
            price = self._price(fill.pair, at)
            if price is None:
                known = False
            else:
                value += (price - fill.entry_price) * fill.quantity - fill.entry_costs.total
        self._held = still
        return self._cash + value if known else None

    def _price(self, pair: str, at: datetime) -> Decimal | None:
        known = self._closes.get(pair, {})
        before, now = known.get(at - self._step), self._candles.get(pair, {}).get(at)
        if before is None:
            return None
        if now is None:
            return known.get(at)  # the last close if the exchange never traded then
        return min(before, now.open)


def apply(  # noqa: PLR0913 - the trades, their market and the account
    intents: Sequence[Intent],
    fills: Sequence[Fill],
    candles: Mapping[str, Sequence[Candle]],
    balance: Decimal,
    step: timedelta,
    *,
    closed: Closed = NOTHING,
) -> list[Fill]:
    """``fills`` with every entry that the daily pause refuses turned into ``daily_pause``.

    ``fills`` are what ``simulate`` made of ``intents``, in the same order, and so is the result."""
    if [i.id for i in intents] != [f.intent_id for f in fills]:
        raise ValueError("each intent needs its own fill, in the same order")
    book = _Book(candles, balance, step, closed)
    out = list(fills)
    day: date | None = None
    start: Decimal | None = balance
    paused = False
    for index in sorted(range(len(intents)), key=lambda i: (intents[i].entry_time, i)):
        asked = intents[index].entry_time
        if trading_day(asked) != day:
            start = balance if day is None else book.equity(midnight(trading_day(asked)))
            day, paused = trading_day(asked), False
        paused = paused or _reached(start, book.equity(asked))
        if paused:
            out[index] = _refused(fills[index])
        else:
            book.add(fills[index])
    return out


def _reached(start: Decimal | None, equity: Decimal | None) -> bool:
    if start is None or equity is None or start <= 0:
        return True
    return limit_reached(daily_loss(start, equity), DAILY_LOSS_LIMIT)


def _refused(fill: Fill) -> Fill:
    return replace(
        fill,
        status=PAUSED,
        reason="the 2% daily loss limit was reached",
        entry_time=None,
        entry_price=None,
        entry_costs=NO_COSTS,
        exit_time=None,
        exit_price=None,
        exit_costs=NO_COSTS,
        exit_kind=None,
    )
