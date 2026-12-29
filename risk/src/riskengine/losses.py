"""What a strategy lost since the owner approved it (S4-28, #426; ADR-019 question 5, option A).

The permission gate's two inputs for the pause of a **practice** account's strategy, from the
account's own books. Both count from the moment the approved configuration took effect, and both
are the **worst** value since then, never the present one: a strategy that reached the limit stays
paused when the price comes back, when a later trade wins and however much time passes. Only a new
approval, which has its own start, begins a new count.

- ``allocation_loss_fraction``: the fall from the account's equity at the start to its lowest
  recorded equity since, as a share of what the strategy may use (``allocation`` of the equity at
  the start). Equity holds open positions at the current bid and every fee, so an open loss counts.
  The feed may have been off at the start: the higher of the last value before it and the first
  value after it is used, so a fall in between is not lost.
- ``consecutive_losses``: the longest run of losing trades that ended since the start. A trade runs
  from the first buy of a pair until nothing of it is held; it lost if its sales, less all fees,
  brought in less than its buys cost. One opened before the start and closed after it counts.

**Unknown (``None``, so the gate refuses)** when no equity is recorded since the start, when the
fills sell more than they bought, and when a position held since the start was bought by another
strategy: its gain or loss is in the same equity and cannot be told apart. After that position is
sold, a new approval starts a clean count.

So this holds for **one strategy per account**, which is all a bot runs today (ADR-018: with two in
force it stays in cash). Two strategies trading side by side would block each other here until each
is counted from its own fills (TD-78).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal, localcontext
from typing import Any, Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.checks import PreTrade
from riskengine.configuration import Configuration
from riskengine.equity import utc
from riskengine.snapshots import trading_day

__all__ = ["Fill", "Losses", "fraction_lost", "longest_run", "measured", "since_approval"]

ZERO: Final = Decimal(0)


@dataclass(frozen=True)
class Losses:
    allocation_fraction: Decimal
    consecutive: int


@dataclass(frozen=True)
class Fill:
    symbol: str
    side: str
    quantity: Decimal
    price: Decimal
    fee: Decimal  # USDT
    recorded_at: datetime
    strategy: str | None  # of the approval; a sale names none


@dataclass
class _Trade:
    held: Decimal = ZERO
    result: Decimal = ZERO  # sales less buys less fees; final once nothing is held
    strategies: set[str | None] = field(default_factory=set)


def longest_run(fills: Iterable[Fill], strategy: str, start: datetime) -> int | None:
    """The longest run of losing trades that ended after ``start``, from all fills in the order
    they were recorded; ``None`` if the trades since then are not all ``strategy``'s."""
    open_trades: dict[str, _Trade] = {}
    run = longest = 0
    for fill in fills:
        trade = open_trades.setdefault(fill.symbol, _Trade())
        amount = fill.quantity * fill.price
        if fill.side == "buy":
            trade.held += fill.quantity
            trade.result -= amount + fill.fee
            trade.strategies.add(fill.strategy)
        else:
            trade.held -= fill.quantity
            trade.result += amount - fill.fee
        if trade.held < 0:
            return None
        if trade.held > 0:
            continue
        del open_trades[fill.symbol]
        if fill.recorded_at < start:
            continue
        if trade.strategies != {strategy}:
            return None
        run = run + 1 if trade.result < 0 else 0
        longest = max(longest, run)
    if any(trade.strategies != {strategy} for trade in open_trades.values()):
        return None
    return longest


def fraction_lost(
    before: Decimal | None, first: Decimal, lowest: Decimal, allocation: Decimal
) -> Decimal | None:
    """The fall from the start to ``lowest`` as a share of the allocation at the start."""
    start = first if before is None else max(before, first)
    if start <= 0:
        return None
    return max(ZERO, start - lowest) / (start * allocation)


_START: Final = text(
    "SELECT a.effective_at FROM strategy_configs c JOIN config_approvals a ON a.config_id = c.id"
    " WHERE c.account_id = :a AND c.strategy = :strategy AND c.version = :version"
)
_EQUITY: Final = text(
    "SELECT (SELECT equity FROM equity_snapshots WHERE account_id = :a AND kind = 'periodic'"
    "         AND taken_at < :start ORDER BY taken_at DESC LIMIT 1) AS before,"
    "       (SELECT equity FROM equity_snapshots WHERE account_id = :a AND kind = 'periodic'"
    "         AND taken_at >= :start ORDER BY taken_at LIMIT 1) AS first,"
    # The first day from its single values, every later day from its own lowest (0050).
    "       least((SELECT min(equity) FROM equity_snapshots WHERE account_id = :a"
    "         AND kind = 'periodic' AND taken_at >= :start"
    "         AND taken_at < CAST(:day AS timestamp) AT TIME ZONE 'UTC' + interval '1 day'),"
    "        (SELECT min(lowest) FROM equity_day_lows WHERE account_id = :a"
    "         AND trading_day > :day)) AS lowest"
)
_FILLS: Final = text(
    "SELECT f.symbol, f.side, f.quantity, f.price, f.fee, f.recorded_at, a.strategy"
    " FROM practice_fills f LEFT JOIN risk_approvals a ON a.id = f.approval_id"
    " WHERE f.account_id = :a ORDER BY f.id"
)


def _fill(row: Any) -> Fill:
    return Fill(
        row.symbol,
        row.side,
        Decimal(row.quantity),
        Decimal(row.price),
        Decimal(row.fee),
        utc(row.recorded_at),
        row.strategy,
    )


async def since_approval(
    conn: AsyncConnection, account_id: UUID, approved: Configuration
) -> Losses | None:
    """What ``approved`` lost since it took effect, or ``None`` if that is not known. ``conn`` is
    already scoped to the account."""
    who = {"a": account_id, "strategy": approved.strategy, "version": approved.version}
    found = (await conn.execute(_START, who)).one_or_none()
    if found is None:
        return None
    start = utc(found.effective_at)
    first_day = {"a": account_id, "start": start, "day": trading_day(start)}
    equity = (await conn.execute(_EQUITY, first_day)).one()
    if equity.first is None:
        return None
    fills = [_fill(row) for row in await conn.execute(_FILLS, {"a": account_id})]
    with localcontext() as context:
        context.prec = 60  # enough for the sums of every fill, so no loss is rounded away
        run = longest_run(fills, approved.strategy, start)
        fraction = fraction_lost(equity.before, equity.first, equity.lowest, approved.allocation)
    if run is None or fraction is None:
        return None
    return Losses(fraction, run)


async def measured(
    conn: AsyncConnection, pre: PreTrade, account_id: UUID, approved: Configuration | None
) -> PreTrade:
    """``pre`` with the pause's inputs. Without an approved configuration there is no start to
    count from, and they stay unknown."""
    found = None if approved is None else await since_approval(conn, account_id, approved)
    if found is None:
        return pre
    return replace(
        pre,
        gate_inputs=replace(
            pre.gate_inputs,
            allocation_loss_fraction=found.allocation_fraction,
            consecutive_losses=found.consecutive,
        ),
    )
