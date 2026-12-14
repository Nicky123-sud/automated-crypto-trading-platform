"""Pessimistic fill rules for backtest intents (S3-02, ADR-005).

Each rule is its own function, and each is never better for the trader than the market allowed:

- ``limit_buy_fills`` / ``limit_sell_fills``: a limit order fills only if the market **trades
  through** it by at least one tick (a buy needs ``low <= limit - tick``; a sell needs
  ``high >= limit + tick``), and then at the limit price. A mere touch does not fill.
- Entries fill no earlier than the **next** candle after Freqtrade's entry candle, within
  ``entry_window`` candles; a market entry fills at that candle's open.
- ``stop_price``: a stop fills at the stop, or at the open if the candle gaps through it.
- In one candle that reaches both the stop and the target, the **stop** is taken.
- In the candle where the entry fills, only the stop is live (the target waits for the next one).
- Quantities round **down** to the step; prices round against the trader (up for buys, down for
  sells); an intent below the minimum quantity or notional is rejected and reported.
- A missing candle is ``no_data``: nothing is ever filled at a guessed price.

All arithmetic is Decimal (``tradecore.money``); the functions are pure and deterministic, so the
same inputs give byte-identical ``to_json`` output.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal

from backtest.costs import NO_COSTS, CostBreakdown, CostModel, FillContext, OrderKind, Side
from backtest.intents import Intent
from tradecore.money import MoneyError, SymbolRules, to_decimal

__all__ = [
    "Candle",
    "Fill",
    "Status",
    "atr_at",
    "limit_buy_fills",
    "limit_sell_fills",
    "simulate",
    "stop_price",
    "to_json",
]

Status = Literal["filled", "not_filled", "no_data", "rejected", "open_at_end"]
ZERO: Final = Decimal(0)
ATR_PERIOD: Final = 14


@dataclass(frozen=True, slots=True)
class Candle:
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None  # base asset traded in the candle (for slippage)

    def __post_init__(self) -> None:
        for name in ("open", "high", "low", "close"):
            if to_decimal(getattr(self, name), name=name) <= 0:
                raise MoneyError(f"candle {name} must be above zero")
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise MoneyError("candle prices are inconsistent (low <= open, close <= high)")
        if self.open_time.tzinfo is None:
            raise MoneyError("candle open_time needs a time zone")
        if self.volume is not None and to_decimal(self.volume, name="volume") < 0:
            raise MoneyError("candle volume must be >= 0")


@dataclass(frozen=True, slots=True)
class Fill:
    intent_id: int
    pair: str
    status: Status
    reason: str | None
    quantity: Decimal
    entry_time: datetime | None = None
    entry_price: Decimal | None = None
    entry_costs: CostBreakdown = NO_COSTS
    exit_time: datetime | None = None
    exit_price: Decimal | None = None
    exit_costs: CostBreakdown = NO_COSTS
    exit_kind: str | None = None
    cost_model: str = "none"


# The rules ----------------------------------------------------------------------------------------


def limit_buy_fills(candle: Candle, limit: Decimal, tick: Decimal) -> bool:
    """A buy limit fills only if the low trades through it by at least one tick."""
    return candle.low <= limit - tick


def limit_sell_fills(candle: Candle, limit: Decimal, tick: Decimal) -> bool:
    """A sell limit fills only if the high trades through it by at least one tick."""
    return candle.high >= limit + tick


def stop_price(candle: Candle, stop: Decimal) -> Decimal | None:
    """The fill of a (long) stop in this candle: the stop, or the open if it gapped below it."""
    if candle.low > stop:
        return None
    return min(stop, candle.open)


# The simulation ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Series:
    """One pair's candles, indexed once per ``simulate`` call (never once per intent)."""

    by_time: Mapping[datetime, Candle]
    last: datetime

    @classmethod
    def of(cls, candles: Sequence[Candle]) -> _Series | None:
        by_time = {c.open_time: c for c in candles}
        return cls(by_time, max(by_time)) if by_time else None


def _not_done(intent: Intent, status: Status, reason: str, quantity: Decimal) -> Fill:
    return Fill(intent.id, intent.pair, status, reason, quantity)


def _entry(
    intent: Intent,
    series: _Series,
    rules: SymbolRules,
    timeframe: timedelta,
    entry_window: int,
) -> tuple[Candle, Decimal] | Status:
    # Loop invariants are computed once, outside the per-candle loop.
    limit = rules.round_price_up(intent.entry_price) if intent.entry_type != "market" else None
    for k in range(1, entry_window + 1):
        candle = series.by_time.get(intent.entry_time + k * timeframe)
        if candle is None:
            return "no_data"
        if limit is None:
            return candle, rules.round_price_up(candle.open)
        if limit_buy_fills(candle, limit, rules.tick_size):
            return candle, limit
    return "not_filled"


def _exit(
    intent: Intent,
    entered: Candle,
    series: _Series,
    rules: SymbolRules,
    timeframe: timedelta,
) -> tuple[Candle, Decimal, str] | Status:
    # Loop invariants are computed once, outside the per-candle loop: the rounded target, and the
    # series' last candle (once per pair in ``simulate``; it was a full scan per intent).
    target = rules.round_price_down(intent.exit_price) if intent.exit_type == "limit" else None
    by_time, tick = series.by_time, rules.tick_size
    candle: Candle | None = entered
    first = True
    while candle is not None:
        if intent.stop is not None:
            hit = stop_price(candle, intent.stop)
            if hit is not None:  # the stop wins any candle it is in, the entry candle included
                return candle, rules.round_price_down(hit), "stop"
        if not first and candle.open_time > intent.exit_time:
            if intent.exit_type == "market":
                return candle, rules.round_price_down(candle.open), "market"
            if target is not None and limit_sell_fills(candle, target, tick):
                return candle, target, "limit"
        nxt = candle.open_time + timeframe
        candle = by_time.get(nxt)
        if candle is None:
            return "open_at_end" if nxt > series.last else "no_data"
        first = False
    return "open_at_end"  # pragma: no cover - the loop returns before


def _atr(
    by_time: Mapping[datetime, Candle], candle: Candle, timeframe: timedelta
) -> Decimal | None:
    """Average true range over the ATR_PERIOD candles ending at ``candle``; None without history."""
    ranges: list[Decimal] = []
    current = candle
    for _ in range(ATR_PERIOD):
        previous = by_time.get(current.open_time - timeframe)
        if previous is None:
            return None
        ranges.append(
            max(
                current.high - current.low,
                abs(current.high - previous.close),
                abs(current.low - previous.close),
            )
        )
        current = previous
    return sum(ranges, ZERO) / ATR_PERIOD


def atr_at(
    by_time: Mapping[datetime, Candle], candle: Candle, timeframe: timedelta
) -> Decimal | None:
    """The ATR the cost model sees at ``candle`` (S3-04 baselines use the same rule)."""
    return _atr(by_time, candle, timeframe)


def _charge(  # noqa: PLR0913 - one argument per input of the cost context
    cost_model: CostModel,
    *,
    intent: Intent,
    side: Side,
    kind: OrderKind,
    price: Decimal,
    quantity: Decimal,
    candle: Candle,
    by_time: Mapping[datetime, Candle],
    timeframe: timedelta,
) -> CostBreakdown | None:
    return cost_model.costs(
        FillContext(
            symbol=intent.pair,
            side=side,
            kind=kind,
            price=price,
            quantity=quantity,
            at=candle.open_time,
            volume=candle.volume,
            atr=_atr(by_time, candle, timeframe),
        )
    )


def _simulate_one(  # noqa: PLR0913, PLR0917 - one argument per input of the simulation
    intent: Intent,
    series: _Series,
    rules: SymbolRules,
    cost_model: CostModel,
    timeframe: timedelta,
    entry_window: int,
) -> Fill:
    quantity = rules.round_quantity(intent.quantity)
    if not rules.meets_minimums(quantity, intent.entry_price):
        return _not_done(intent, "rejected", "below the minimum quantity or notional", quantity)
    entered = _entry(intent, series, rules, timeframe, entry_window)
    if isinstance(entered, str):
        return _not_done(intent, entered, f"entry {entered.replace('_', ' ')}", quantity)
    entry_candle, entry_price = entered
    entry_costs = _charge(
        cost_model,
        intent=intent,
        side="buy",
        kind=intent.entry_type,
        price=entry_price,
        quantity=quantity,
        candle=entry_candle,
        by_time=series.by_time,
        timeframe=timeframe,
    )
    if entry_costs is None:  # missing volume, ATR or spread: never charged as zero
        return replace(
            _not_done(intent, "no_data", "cost inputs missing at entry", quantity),
            cost_model=cost_model.name,
        )
    base = Fill(
        intent.id,
        intent.pair,
        "filled",
        None,
        quantity,
        entry_time=entry_candle.open_time,
        entry_price=entry_price,
        entry_costs=entry_costs,
        cost_model=cost_model.name,
    )
    exited = _exit(intent, entry_candle, series, rules, timeframe)
    if isinstance(exited, str):
        reason = "no exit before the data ends" if exited == "open_at_end" else "exit no data"
        return replace(base, status=exited, reason=reason)
    exit_candle, exit_price, kind = exited
    exit_kind: OrderKind = "stop" if kind == "stop" else ("market" if kind == "market" else "limit")
    exit_costs = _charge(
        cost_model,
        intent=intent,
        side="sell",
        kind=exit_kind,
        price=exit_price,
        quantity=quantity,
        candle=exit_candle,
        by_time=series.by_time,
        timeframe=timeframe,
    )
    if exit_costs is None:
        return replace(base, status="no_data", reason="cost inputs missing at exit")
    return replace(
        base,
        exit_time=exit_candle.open_time,
        exit_price=exit_price,
        exit_costs=exit_costs,
        exit_kind=kind,
    )


def simulate(  # noqa: PLR0913 - every input is explicit; nothing is read from a global
    intents: Sequence[Intent],
    candles: Mapping[str, Sequence[Candle]],
    rules: Mapping[str, SymbolRules],
    cost_model: CostModel,
    *,
    timeframe: timedelta,
    entry_window: int = 1,
) -> list[Fill]:
    """Re-fill every intent with the pessimistic rules; one ``Fill`` per intent, in input order."""
    if entry_window < 1:
        raise ValueError("entry_window must be at least one candle")
    indexed = {pair: _Series.of(series) for pair, series in candles.items()}
    fills: list[Fill] = []
    for intent in intents:
        series = indexed.get(intent.pair)
        if series is None or intent.pair not in rules:
            fills.append(_not_done(intent, "no_data", "no candles or rules for the pair", ZERO))
            continue
        fills.append(
            _simulate_one(intent, series, rules[intent.pair], cost_model, timeframe, entry_window)
        )
    return fills


def _encode(value: object) -> str:
    if isinstance(value, Decimal | datetime):
        return str(value) if isinstance(value, Decimal) else value.isoformat()
    raise TypeError(f"cannot serialise {type(value).__name__}")


def to_json(fills: Sequence[Fill]) -> bytes:
    """Deterministic serialisation: sorted keys, Decimals as strings, ISO times."""
    return json.dumps(
        [asdict(f) for f in fills], sort_keys=True, separators=(",", ":"), default=_encode
    ).encode("utf-8")
