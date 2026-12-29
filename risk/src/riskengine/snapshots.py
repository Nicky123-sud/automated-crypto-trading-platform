"""Equity snapshots: start of the UTC day (A44) and periodic (S4-03, #61).

- :func:`trading_day`: the UTC date a moment belongs to; 00:00:00 UTC starts a new day and
  23:59:59.999999 still belongs to the previous one. A naive datetime is refused.
- :func:`take_snapshot`: computes equity from balances and marks; unknown equity records nothing
  (and so stays unknown for the pipeline). Otherwise it records a ``periodic`` row, the day's
  ``start_of_day`` row if the day has none yet (the first observation at or after 00:00 UTC, with
  its ``lateness`` after 00:00 UTC; S4-05 refuses entries when it is too late), and
  reports the observation to ``capital_observe`` (high water, ratchet).
- :func:`latest_equity`: the newest periodic equity no older than :data:`EQUITY_MAX_AGE`; older or
  missing means unknown.

Balances come from a read-only testnet key on the owner's machine (``tradecore.keycheck`` first),
never in CI; tests pass fixtures. Every snapshot carries a source label, ``testnet`` or
``simulated`` (never live).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.capital import observe_equity
from riskengine.equity import Balance, Mark, compute_equity, utc
from tradecore import dayloss

__all__ = [
    "EQUITY_MAX_AGE",
    "Snapshot",
    "latest_equity",
    "newest_equity",
    "older_than_fill",
    "start_of_day_equity",
    "take_snapshot",
    "trading_day",
]

EQUITY_MAX_AGE: Final = timedelta(seconds=90)  # Provisional: a periodic snapshot every minute
Source = Literal["testnet", "simulated"]


def trading_day(moment: datetime) -> date:
    """The UTC day ``moment`` belongs to (A44: the daily reset is 00:00 UTC)."""
    return dayloss.trading_day(utc(moment))


@dataclass(frozen=True)
class Snapshot:
    equity: Decimal
    taken_at: datetime
    trading_day: date
    start_of_day: bool  # this observation also became the day's start-of-day snapshot


_INSERT: Final = text(
    "INSERT INTO equity_snapshots"
    " (account_id, kind, equity, taken_at, trading_day, source, lateness)"
    " VALUES (:a, :k, :e, :t, :d, :s, :l)"
    " ON CONFLICT (account_id, trading_day) WHERE kind = 'start_of_day' DO NOTHING"
    " RETURNING id"
)


async def _account(conn: AsyncConnection, account_id: UUID) -> None:
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )


async def take_snapshot(  # noqa: PLR0913 - the account, its inputs, the clock and the label
    conn: AsyncConnection,
    account_id: UUID,
    balances: Iterable[Balance],
    marks: Mapping[str, Mark],
    now: datetime,
    *,
    source: Source,
) -> Snapshot | None:
    """Record the account's equity now; ``None`` (nothing recorded) if equity is unknown."""
    now = utc(now)
    if source not in ("testnet", "simulated"):
        raise ValueError("the source label is testnet or simulated, never live")
    equity = compute_equity(balances, marks, now)
    if equity is None:
        return None
    day = trading_day(now)
    await _account(conn, account_id)
    params = {"a": account_id, "e": equity, "t": now, "d": day, "s": source}
    await conn.execute(_INSERT, {**params, "k": "periodic", "l": None})
    # S4-05: the start of day records how long after 00:00 UTC it was taken.
    late = now - datetime.combine(day, time(0, 0), tzinfo=UTC)
    first = (await conn.execute(_INSERT, {**params, "k": "start_of_day", "l": late})).first()
    await observe_equity(conn, account_id, equity)
    return Snapshot(equity, now, day, start_of_day=first is not None)


async def newest_equity(
    conn: AsyncConnection, account_id: UUID, now: datetime, max_age: timedelta = EQUITY_MAX_AGE
) -> tuple[Decimal, datetime] | None:
    """The newest periodic equity taken in ``[now - max_age, now]`` and when it was taken;
    otherwise unknown."""
    now = utc(now)
    await _account(conn, account_id)
    row = (
        await conn.execute(
            text(
                "SELECT equity, taken_at FROM equity_snapshots"
                " WHERE account_id = :a AND kind = 'periodic'"
                " AND taken_at <= :now AND taken_at >= :oldest ORDER BY taken_at DESC LIMIT 1"
            ),
            {"a": account_id, "now": now, "oldest": now - max_age},
        )
    ).first()
    return None if row is None else (Decimal(row[0]), row[1])


async def latest_equity(
    conn: AsyncConnection, account_id: UUID, now: datetime, max_age: timedelta = EQUITY_MAX_AGE
) -> Decimal | None:
    """The equity of :func:`newest_equity` alone."""
    found = await newest_equity(conn, account_id, now, max_age)
    return None if found is None else found[0]


async def older_than_fill(conn: AsyncConnection, account_id: UUID, taken_at: datetime) -> bool:
    """TD-62: whether the practice books hold a fill that equity taken at ``taken_at`` may miss.

    ``taken_at`` is the time of the very value the decision uses, never of a newer one. The feed
    takes it before it locks the books, so a fill recorded at or after it may be missing from the
    value. An account without practice fills (testnet) is never older."""
    await _account(conn, account_id)
    found = await conn.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM practice_fills"
            " WHERE account_id = :a AND recorded_at >= :t)"
        ),
        {"a": account_id, "t": utc(taken_at)},
    )
    return bool(found.scalar_one())


async def start_of_day_equity(conn: AsyncConnection, account_id: UUID, day: date) -> Decimal | None:
    """The account's start-of-day equity for the UTC ``day`` (S4-05 reads it), or ``None``."""
    await _account(conn, account_id)
    row = (
        await conn.execute(
            text(
                "SELECT equity FROM equity_snapshots WHERE account_id = :a"
                " AND kind = 'start_of_day' AND trading_day = :d"
            ),
            {"a": account_id, "d": day},
        )
    ).first()
    return None if row is None else Decimal(row[0])
