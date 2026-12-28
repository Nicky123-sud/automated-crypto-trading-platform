"""The daily loss limit and the L1 pause (S4-05, #63; FR-22, A5, A44, ADR-007 L1).

``daily_loss = (start_of_day_equity - equity) / start_of_day_equity``, Decimal only. At or above
the limit in force (:data:`DAILY_LOSS_LIMIT`, 2%, the approved ceiling, A5; or the account's own
stricter one, TD-67) the account pauses new entries (L1) for the rest of the UTC day; the pause ends
by itself at the next 00:00 UTC (A44), when the service records that it expired (logged and audited,
migration 0016). Unknown equity counts as breached (ticket
decision 2): it pauses too.

Start of day (owner's acceptance criterion, batch 8b): the daily loss is computed only from a
start-of-day snapshot taken within :data:`START_OF_DAY_TOLERANCE` after 00:00 UTC. If the day's
snapshot is missing or later (the service was down over midnight, for example), every entry is
refused with ``start_of_day_unknown`` until a valid start-of-day snapshot exists, which is the next
day's. The lateness is stored with the snapshot.

The pause is not the persistent halt (``halt_state`` is never touched) and only entries ask for an
approval (contract v1), so it never blocks an exit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.equity import utc

__all__ = [
    "DAILY_LOSS_LIMIT",
    "START_OF_DAY_TOLERANCE",
    "Daily",
    "Pause",
    "PauseReason",
    "StartOfDay",
    "daily_loss",
    "expire_pauses",
    "lateness",
    "midnight",
    "pause",
    "read_daily",
]

# The approved platform maximum (A5); tested equal to tradecore.config.APPROVED_CEILINGS. An
# account may set a stricter value, never a looser one (ADR-012, TD-67).
DAILY_LOSS_LIMIT: Final = Decimal("0.02")
# Provisional (owner's acceptance criterion: "5 minutes, at most").
START_OF_DAY_TOLERANCE: Final = timedelta(minutes=5)
PauseReason = Literal["daily_loss_limit", "equity_unknown"]


def midnight(day: date) -> datetime:
    """00:00:00 UTC of ``day`` (A44)."""
    return datetime.combine(day, time(0, 0), tzinfo=UTC)


def lateness(taken_at: datetime) -> timedelta:
    """How long after 00:00 UTC of its own UTC day ``taken_at`` is."""
    moment = utc(taken_at)
    return moment - midnight(moment.date())


@dataclass(frozen=True)
class StartOfDay:
    equity: Decimal
    taken_at: datetime

    @property
    def lateness(self) -> timedelta:
        return lateness(self.taken_at)

    @property
    def on_time(self) -> bool:
        """Within the tolerance (inclusive) and with a positive equity to divide by."""
        return self.lateness <= START_OF_DAY_TOLERANCE and self.equity > 0


@dataclass(frozen=True)
class Pause:
    """A pause to record for the day; the decision that asks for it is already a refusal."""

    day: date
    reason: PauseReason
    start_equity: Decimal | None
    equity: Decimal | None
    loss: Decimal | None
    limit: Decimal  # the one that was in force


@dataclass(frozen=True)
class Daily:
    """What a decision knows about the account's UTC day."""

    day: date
    start: StartOfDay | None  # None: no start-of-day snapshot yet
    paused: bool  # a pause recorded for this day


def daily_loss(start_equity: Decimal, equity: Decimal) -> Decimal:
    """The fraction of the start-of-day equity lost since; negative after a gain."""
    if start_equity <= 0:
        raise ValueError("the start-of-day equity must be positive")
    return (start_equity - equity) / start_equity


async def _account(conn: AsyncConnection, account_id: UUID) -> None:
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )


async def read_daily(conn: AsyncConnection, account_id: UUID, now: datetime) -> Daily:
    """The day of ``now`` (UTC): its start-of-day snapshot and whether it is paused."""
    day = utc(now).date()
    await _account(conn, account_id)
    start = (
        await conn.execute(
            text(
                "SELECT equity, taken_at FROM equity_snapshots WHERE account_id = :a"
                " AND kind = 'start_of_day' AND trading_day = :d"
            ),
            {"a": account_id, "d": day},
        )
    ).first()
    paused = (
        await conn.execute(
            text("SELECT 1 FROM daily_loss_pauses WHERE account_id = :a AND trading_day = :d"),
            {"a": account_id, "d": day},
        )
    ).first()
    return Daily(
        day,
        None if start is None else StartOfDay(Decimal(start[0]), start[1]),
        paused is not None,
    )


async def pause(conn: AsyncConnection, account_id: UUID, wanted: Pause) -> str:
    """Record ``wanted`` (``paused`` or ``already_paused``), with the limit that was in force."""
    await _account(conn, account_id)
    result = await conn.execute(
        text("SELECT daily_loss_pause_set(:a, :d, :r, :s, :e, :l, :f)"),
        {
            "a": account_id,
            "d": wanted.day,
            "r": wanted.reason,
            "s": wanted.start_equity,
            "e": wanted.equity,
            "l": wanted.loss,
            "f": wanted.limit,
        },
    )
    return str(result.scalar_one())


async def expire_pauses(conn: AsyncConnection, account_id: UUID) -> int:
    """Record that the pauses of earlier UTC days ended (database clock); how many."""
    await _account(conn, account_id)
    result = await conn.execute(text("SELECT daily_loss_pause_expire(:a)"), {"a": account_id})
    return int(result.scalar_one())
