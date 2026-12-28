"""What became of a signal: target, stop or time limit first (S5-03, #76; the triple barrier).

A label answers one question: would this trade have reached its target before its stop, within a
time limit, and still have earned money after costs?

- The trade is filled by ``backtest.fills.simulate`` itself, so a label can never disagree with a
  backtest: the target must be traded through, a stop fills at the stop or at a worse open, and the
  stop wins any candle that holds both.
- The stop is the one the strategy had at the signal. Costs come from ``backtest.costs``; a run
  without costs is refused.
- **+1**: the target came first and the trade earned money after costs. **-1**: the stop came
  first. **0**: anything else, which is the time limit, or a target too close to pay its costs.
- A label exists only when its whole window is in the data, also when a barrier was touched early.
  Otherwise the newest signals would have labels only if they moved fast.
- A missing candle, a missing cost input or an entry that never filled gives no label and a reason.

:func:`divide` separates training from test data so that no training label knows the test window.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal

from backtest.costs import CostModel, NoCost
from backtest.fills import Candle, Fill, simulate
from backtest.intents import Intent, OrderType
from backtest.minutes import Minutes

from tradecore.money import MoneyError, SymbolRules, to_decimal

__all__ = ["Label", "Signal", "divide", "triple_barrier"]

Touch = Literal["target", "stop", "time"]
TOUCH: Final[Mapping[str, Touch]] = {"limit": "target", "stop": "stop", "market": "time"}


@dataclass(frozen=True, slots=True)
class Signal:
    """One entry the strategy asked for, as it stood when it decided."""

    id: int
    pair: str
    decided_at: datetime  # the close of the signal's candle: the ``as_of`` of its features
    entry_type: OrderType
    entry_price: Decimal
    quantity: Decimal
    stop: Decimal
    target: Decimal

    def __post_init__(self) -> None:
        if self.decided_at.tzinfo is None:
            raise ValueError("decided_at needs a time zone (A44)")
        stop, entry, target = (
            to_decimal(getattr(self, name), name=name) for name in ("stop", "entry_price", "target")
        )
        if not 0 < stop < entry < target:
            raise MoneyError("the stop must be below the entry price, and the target above it")


@dataclass(frozen=True, slots=True)
class Label:
    """``value`` is +1, 0 or -1, or ``None`` with the reason why there is no label."""

    signal_id: int
    decided_at: datetime
    value: int | None
    reason: str | None = None
    touched: Touch | None = None
    touched_at: datetime | None = None  # the candle it happened in
    net: Decimal | None = None  # what the trade earned after costs, in the quote currency
    known_from: datetime | None = None  # nothing at or after this moment went into the label


def triple_barrier(  # noqa: PLR0913 - every input is explicit, as in backtest.fills.simulate
    signals: Sequence[Signal],
    candles: Mapping[str, Sequence[Candle]],
    rules: Mapping[str, SymbolRules],
    cost_model: CostModel,
    *,
    timeframe: timedelta,
    max_hold: int,
    entry_window: int = 1,
    minutes: Minutes | None = None,
) -> list[Label]:
    """One label per signal, in input order.

    The entry fills as in a backtest, within ``entry_window`` candles. A trade still open
    ``max_hold`` candles after the candle it was filled in is sold at that candle's open."""
    if isinstance(cost_model, NoCost):
        raise ValueError("a label without costs teaches the wrong question")
    if max_hold < 2:
        raise ValueError("max_hold must be at least two candles: the first one never sells")
    indexed = {pair: {c.open_time: c for c in series} for pair, series in candles.items()}
    last = {pair: max(series) for pair, series in indexed.items() if series}

    def label(signal: Signal) -> Label:
        series, pair_rules = indexed.get(signal.pair), rules.get(signal.pair)
        if not series or pair_rules is None:
            return Label(signal.id, signal.decided_at, None, "no candles or rules for the pair")
        times = (signal.decided_at + i * timeframe for i in range(1, entry_window + max_hold + 1))
        window = [candle for at in times if (candle := series.get(at)) is not None]

        def trade(kind: Literal["limit", "market"], exit_time: datetime) -> Fill:
            intent = Intent(
                id=signal.id,
                pair=signal.pair,
                entry_time=signal.decided_at,
                entry_type=signal.entry_type,
                entry_price=signal.entry_price,
                quantity=signal.quantity,
                stop=signal.stop,
                exit_time=exit_time,
                exit_type=kind,
                exit_price=signal.target,
                exit_reason="label",
            )
            return simulate(
                [intent],
                {signal.pair: window},
                {signal.pair: pair_rules},
                cost_model,
                timeframe=timeframe,
                entry_window=entry_window,
                minutes=minutes,
            )[0]

        filled = trade("limit", signal.decided_at)  # the target counts from the candle after
        if filled.entry_time is None:
            return Label(signal.id, signal.decided_at, None, filled.reason)
        limit = filled.entry_time + max_hold * timeframe
        if last[signal.pair] < limit:
            return Label(signal.id, signal.decided_at, None, "the window is not complete")
        if filled.status == "open_at_end" or (filled.exit_time or limit) >= limit:
            # Nothing was touched before the time limit: the same trade, sold there.
            filled = trade("market", limit - timeframe)
        if filled.status != "filled":
            return Label(signal.id, signal.decided_at, None, filled.reason)
        return _labelled(signal, filled, limit + timeframe)

    return [label(signal) for signal in signals]


def _labelled(signal: Signal, trade: Fill, known_from: datetime) -> Label:
    assert trade.entry_price is not None  # noqa: S101 - a filled trade has both
    assert trade.exit_price is not None  # noqa: S101
    net = (
        (trade.exit_price - trade.entry_price) * trade.quantity
        - trade.entry_costs.total
        - trade.exit_costs.total
    )
    touched = TOUCH[str(trade.exit_kind)]
    value = 0
    if touched == "stop":
        value = -1
    elif touched == "target" and net > 0:
        value = 1
    return Label(
        signal.id,
        signal.decided_at,
        value,
        touched=touched,
        touched_at=trade.exit_time,
        net=net,
        known_from=known_from,
    )


def divide(
    labels: Sequence[Label], start: datetime, end: datetime, *, embargo: timedelta
) -> tuple[list[Label], list[Label]]:
    """The training and the test labels for the test window ``[start, end)``.

    **Purge:** a training label whose own window reaches into the test window is left out. The test
    window lasts until its last label is known, which is after ``end``. **Embargo:** training
    starts again only ``embargo`` later, because the market does not forget at once. A signal
    without a label is in neither list."""
    if end <= start or embargo < timedelta(0):
        raise ValueError("the test window must have a length, and the embargo is not negative")
    known = [(label, at) for label in labels if (at := label.known_from) is not None]
    test = [(label, at) for label, at in known if start <= label.decided_at < end]
    until = max([end, *(at for _, at in test)]) + embargo
    training = [label for label, at in known if at <= start or label.decided_at >= until]
    return training, [label for label, _ in test]
