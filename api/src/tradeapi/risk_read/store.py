"""The reads behind the risk, positions and capital routes (S4-17 Part A, S4-13 Part C; migrations
0037 and 0040).

Every query runs inside ``tradeapi.db.account_tx`` and names the account as well (defence in
depth). Ages are judged by the database clock, with the same limits as the risk service (a test
compares them): what the service would not trust is not shown as known either.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.risk_read.positions import Fill

__all__ = [
    "BOT_SILENT_AFTER",
    "COMPARED_MAX_AGE",
    "EQUITY_MAX_AGE",
    "FEE_RATE",
    "MARK_AHEAD",
    "MARK_MAX_AGE",
    "ORDERS_MAX_AGE",
    "START_OF_DAY_TOLERANCE",
    "Capital",
    "Event",
    "LimitValues",
    "OwnLimits",
    "Pause",
    "Posting",
    "Snapshot",
    "Stop",
    "Valued",
    "Waiting",
    "Watch",
    "capital",
    "equity",
    "events",
    "exposure",
    "exposure_and_cash",
    "open_fills",
    "own_limits",
    "pause",
    "postings",
    "start_of_day",
    "stops",
    "watch",
]

EQUITY_MAX_AGE: Final = timedelta(seconds=90)  # riskengine.snapshots
MARK_MAX_AGE: Final = timedelta(seconds=30)  # riskengine.equity
MARK_AHEAD: Final = timedelta(seconds=5)  # riskengine.practice
COMPARED_MAX_AGE: Final = timedelta(seconds=120)  # riskengine.reconciliation (ADR-011 R4)
START_OF_DAY_TOLERANCE: Final = timedelta(minutes=5)  # riskengine.daily_loss
BOT_SILENT_AFTER: Final = timedelta(minutes=2)  # riskengine.monitor
FEE_RATE: Final = Decimal("0.001")  # riskengine.checks: what the books charge on a fill
ORDERS_MAX_AGE: Final = timedelta(minutes=2)  # the bot lists its open orders every minute


@dataclass(frozen=True)
class Capital:
    label: str
    starting: Decimal
    floor: Decimal  # stored; never decreases
    updated_at: datetime
    ratchet_floor: Decimal | None = None  # A45, while it is switched on

    def floor_in_use(self, max_drawdown: Decimal) -> Decimal:
        """``riskengine.capital.effective_floor`` (a test compares them): the highest of the
        drawdown's floor, the stored one and the ratchet's."""
        floors = [self.floor, self.starting * (1 - max_drawdown)]
        if self.ratchet_floor is not None:
            floors.append(self.ratchet_floor)
        return max(floors)


@dataclass(frozen=True)
class LimitValues:
    risk_per_trade: Decimal
    daily_loss_limit: Decimal
    max_drawdown: Decimal


@dataclass(frozen=True)
class Waiting:
    """A change of the account's limits that has not taken effect."""

    id: UUID
    values: LimitValues
    set_at: datetime
    effective_at: datetime


@dataclass(frozen=True)
class OwnLimits:
    in_force: LimitValues
    waiting: Waiting | None


@dataclass(frozen=True)
class Snapshot:
    equity: Decimal
    taken_at: datetime


@dataclass(frozen=True)
class Pause:
    reason: str
    paused_at: datetime


@dataclass(frozen=True)
class Valued:
    """One pair: what is held, what may still fill, and the last bid."""

    pair: str
    held: Decimal
    pending: Decimal
    bid: Decimal | None
    marked_at: datetime | None

    def fresh_bid(self, now: datetime) -> Decimal | None:
        if self.bid is None or self.marked_at is None:
            return None
        return self.bid if -MARK_AHEAD <= now - self.marked_at <= MARK_MAX_AGE else None


@dataclass(frozen=True)
class Watch:
    outcome: str | None  # of the latest comparison of the books
    compared_at: datetime | None  # the latest successful one since the latest start
    heard_at: datetime | None
    orders_at: datetime | None  # the bot's last complete list of open orders

    def distrust(self, now: datetime) -> str | None:
        """Why the books are not to be shown as known, in the risk service's own words."""
        if self.outcome == "unexplained":
            return "reconciliation_unexplained"
        if self.compared_at is None:
            return "reconciliation_pending"
        return "reconciliation_stale" if now - self.compared_at > COMPARED_MAX_AGE else None

    def stops_distrust(self, now: datetime) -> str | None:
        """Why the bot's list of open stops proves nothing now. A living bot is not enough: its
        list may have failed to arrive since a stop closed. It sends one every minute."""
        if self.heard_at is None or now - self.heard_at > BOT_SILENT_AFTER:
            return "bot_not_heard"
        if self.orders_at is None or now - self.orders_at > ORDERS_MAX_AGE:
            return "orders_not_listed"
        return None


@dataclass(frozen=True)
class Stop:
    pair: str
    quantity: Decimal
    price: Decimal
    placed_at: datetime


@dataclass(frozen=True)
class Event:
    occurred_at: datetime
    event_type: str
    severity: str
    pair: str | None
    reasons: list[str]


async def capital(conn: AsyncConnection, account: UUID) -> Capital | None:
    row = (
        await conn.execute(
            text(
                "SELECT label, starting_capital, floor, updated_at, CASE WHEN ratchet_enabled"
                " THEN high_water_equity * (1 - ratchet_fraction) END"
                " FROM capital_floor_state WHERE account_id = :a"
            ),
            {"a": account},
        )
    ).first()
    return None if row is None else Capital(row[0], row[1], row[2], row[3], row[4])


_OWN_LIMITS: Final = text(
    "WITH clock AS MATERIALIZED (SELECT clock_timestamp() AS at)"
    " SELECT f.risk_per_trade, f.daily_loss_limit, f.max_drawdown, w.id, w.risk_per_trade AS risk,"
    " w.daily_loss_limit AS daily, w.max_drawdown AS drawdown, w.set_at, w.effective_at"
    " FROM clock CROSS JOIN LATERAL account_risk_limits_in_force(:a, clock.at) f"
    " LEFT JOIN account_risk_limits w ON w.account_id = :a AND w.effective_at > clock.at"
    " AND w.cancelled_at IS NULL AND w.replaced_at IS NULL"
)


async def own_limits(conn: AsyncConnection, account: UUID) -> OwnLimits | None:
    """The account's own limits (TD-67) from the function the risk service asks, and the change
    that waits. ``None``: unreadable, and the service then refuses every entry."""
    row = (await conn.execute(_OWN_LIMITS, {"a": account})).first()
    if row is None:
        return None
    waiting = None
    if row.id is not None:
        values = LimitValues(row.risk, row.daily, row.drawdown)
        waiting = Waiting(row.id, values, row.set_at, row.effective_at)
    return OwnLimits(
        LimitValues(row.risk_per_trade, row.daily_loss_limit, row.max_drawdown), waiting
    )


async def equity(conn: AsyncConnection, account: UUID, label: str) -> Snapshot | None:
    """The newest periodic snapshot, however old: the caller judges its age."""
    row = (
        await conn.execute(
            text(
                "SELECT equity, taken_at FROM equity_snapshots WHERE account_id = :a"
                " AND kind = 'periodic' AND source = :l ORDER BY taken_at DESC LIMIT 1"
            ),
            {"a": account, "l": label},
        )
    ).first()
    return None if row is None else Snapshot(row[0], row[1])


async def start_of_day(
    conn: AsyncConnection, account: UUID, label: str, day: date
) -> Snapshot | None:
    row = (
        await conn.execute(
            text(
                "SELECT equity, taken_at FROM equity_snapshots WHERE account_id = :a"
                " AND kind = 'start_of_day' AND source = :l AND trading_day = :d"
            ),
            {"a": account, "l": label, "d": day},
        )
    ).first()
    return None if row is None else Snapshot(row[0], row[1].astimezone(UTC))


async def pause(conn: AsyncConnection, account: UUID, day: date) -> Pause | None:
    row = (
        await conn.execute(
            text(
                "SELECT reason, paused_at FROM daily_loss_pauses"
                " WHERE account_id = :a AND trading_day = :d"
            ),
            {"a": account, "d": day},
        )
    ).first()
    return None if row is None else Pause(row[0], row[1])


async def exposure(conn: AsyncConnection, account: UUID) -> list[Valued]:
    rows = await conn.execute(
        text("SELECT symbol, held, pending, bid, marked_at FROM practice_exposure(:a)"),
        {"a": account},
    )
    return [Valued(r.symbol, r.held, r.pending, r.bid, r.marked_at) for r in rows]


async def watch(conn: AsyncConnection, account: UUID) -> Watch:
    row = (
        await conn.execute(
            text("SELECT outcome, compared_at, heard_at, orders_at FROM practice_watch(:a)"),
            {"a": account},
        )
    ).one()
    return Watch(row.outcome, row.compared_at, row.heard_at, row.orders_at)


async def open_fills(conn: AsyncConnection, account: UUID) -> list[Fill]:
    rows = await conn.execute(
        text("SELECT symbol, side, quantity, price, fee, filled_at FROM practice_open_fills(:a)"),
        {"a": account},
    )
    return [Fill(r.symbol, r.side, r.quantity, r.price, r.fee, r.filled_at) for r in rows]


async def stops(conn: AsyncConnection, account: UUID) -> list[Stop]:
    """The protective stops the bot last listed as open."""
    rows = await conn.execute(
        text(
            "SELECT symbol, quantity, price, placed_at FROM practice_orders WHERE account_id = :a"
            " AND side = 'sell' AND order_type = 'stop' AND state = 'submitted' ORDER BY placed_at"
        ),
        {"a": account},
    )
    return [Stop(r.symbol, r.quantity, r.price, r.placed_at) for r in rows]


async def events(conn: AsyncConnection, account: UUID, rows: int) -> list[Event]:
    found = await conn.execute(
        text(
            "SELECT occurred_at, event_type, severity, pair, reasons FROM risk_event_page(:a, :n)"
        ),
        {"a": account, "n": rows},
    )
    return [Event(r.occurred_at, r.event_type, r.severity, r.pair, r.reasons) for r in found]


@dataclass(frozen=True)
class Posting:
    id: int
    occurred_at: datetime
    entry_type: str
    amount: Decimal
    currency: str
    pair: str | None
    reverses: str | None
    in_result: bool


async def exposure_and_cash(
    conn: AsyncConnection, account: UUID
) -> tuple[list[Valued], Decimal | None]:
    """:func:`exposure` and the USDT in the practice books. One statement, so one snapshot: a fill
    is never in the one and missing in the other."""
    rows = (
        await conn.execute(
            text(
                "SELECT symbol, held, pending, bid, marked_at, practice_cash(:a) AS cash"
                " FROM practice_exposure(:a)"
            ),
            {"a": account},
        )
    ).all()
    pairs = [Valued(r.symbol, r.held, r.pending, r.bid, r.marked_at) for r in rows]
    return pairs, rows[0].cash if rows else None


async def postings(
    conn: AsyncConnection, account: UUID, before: tuple[datetime, int] | None, rows: int
) -> list[Posting]:
    """The account's ledger rows, newest first, from below ``before`` (a time and an id)."""
    at, key = before or (None, None)
    found = await conn.execute(
        text(
            "SELECT id, occurred_at, entry_type, amount, currency, pair, reverses, in_result"
            " FROM capital_postings(:a, CAST(:at AS timestamptz), CAST(:key AS bigint), :n)"
        ),
        {"a": account, "at": at, "key": key, "n": rows},
    )
    return [
        Posting(
            r.id, r.occurred_at, r.entry_type, r.amount, r.currency, r.pair, r.reverses, r.in_result
        )
        for r in found
    ]
