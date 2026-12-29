"""The practice account's own balances, equity inputs and exposure (S4-20, S4-21; A72, ADR-017).

A practice (dry-run) account is backed by **our** books: its starting capital plus every simulated
fill the bot reported and the database accepted (``practice_fills``, migration 0024). Freqtrade's
database is never read (ADR-011 R3). Only an account whose capital row is labelled ``simulated``
has these books; the database refuses any other.

- :func:`read_balances`: the balances alone, for the practice feed (its role reads no approval).
- :func:`read_books`: balances and pending entries. A **pending entry** is an approval not older
  than :data:`RESERVATION` whose quantity is not all filled yet; it counts as exposure until it
  fills, its order is known to have closed (S4-22) or the time passes. Freqtrade cancels an
  unfilled entry after 10 minutes (its default; the config guard refuses a change), so 15 minutes
  never releases one that can still fill. TD-75: one that the bot said it will not use counts no
  more, unless an order or a fill names it after all.
- :func:`exposure`: holdings at the best bid plus pending entries at their approved price, per
  pair. A held pair without a fresh mark makes exposure unknown (``None``), which refuses.
- :func:`record_fill`: one reported fill, then a reconciliation of the books. The fee is ours (the
  0.1% floor), never the reporter's. The database refuses a price far from the latest bid (TD-42).
- A fill's or closed order's report also makes every order list from before it old (TD-45).
- :func:`record_orders`: every order the bot has open now (S4-22, migration 0026). One that is no
  longer in the list has closed: filled if the books hold its whole quantity, else cancelled.
- :func:`record_unused`: an approval the bot will not use (TD-75, migration 0047).
- :func:`record_signal`: an entry signal and what became of it (S4-26). It decides nothing and never
  halts.
- :func:`filters_from_env`: the exchange filters practice orders must meet, from a committed file.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.checks import MIN_FEE_RATE, Exposure
from riskengine.contracts import (
    PAIRS,
    PracticeClosedOrder,
    PracticeFill,
    PracticeOrder,
    PracticeOrders,
    PracticeSignal,
    PracticeUnusedApproval,
)
from riskengine.equity import BASES, MARK_MAX_AGE, Balance, Mark, utc
from tradecore.money import MoneyError, SymbolRules

__all__ = [
    "ACCEPTED",
    "FILTERS_ENV",
    "LABEL",
    "RESERVATION",
    "Books",
    "exposure",
    "filters_from_env",
    "load_filters",
    "lock",
    "read_balances",
    "read_books",
    "read_marks",
    "reconcile",
    "record_fill",
    "record_orders",
    "record_signal",
    "record_unused",
    "write_marks",
]

LABEL: Final = "simulated"
RESERVATION: Final = timedelta(minutes=15)  # practice_fill_record (0024) uses the same value
MARK_AHEAD: Final = timedelta(seconds=5)  # the feed may store a mark while a request is decided
ACCEPTED: Final = frozenset({"recorded", "duplicate"})
FILTERS_ENV: Final = "TRADEPLAT_PRACTICE_FILTERS"
_FILTER_KEYS: Final = {"tick_size", "step_size", "min_qty", "min_notional"}

log = structlog.get_logger("riskengine")


@dataclass(frozen=True)
class Books:
    balances: tuple[Balance, ...]
    pending: Mapping[str, Decimal]  # approved entries that may still fill, notional per pair


async def _account(conn: AsyncConnection, account_id: UUID) -> None:
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )


async def lock(conn: AsyncConnection, account_id: UUID) -> None:
    """Hold the account's lock until the transaction ends: decisions and fills never race."""
    await conn.execute(text("SELECT practice_lock(:a)"), {"a": account_id})


async def read_balances(conn: AsyncConnection, account_id: UUID) -> tuple[Balance, ...]:
    """The account's balances. The database refuses a non-practice account."""
    await _account(conn, account_id)
    rows = await conn.execute(
        text("SELECT asset, total FROM practice_balances(:a)"), {"a": account_id}
    )
    # A negative total (the books' own check halts on it) is refused by Balance: unknown.
    return tuple(Balance(r.asset, Decimal(r.total), Decimal(0)) for r in rows)


async def read_books(conn: AsyncConnection, account_id: UUID) -> Books:
    """The account's balances and pending entries. The database refuses a non-practice account."""
    balances = await read_balances(conn, account_id)
    waiting = await conn.execute(
        text(
            "SELECT a.symbol, sum((a.quantity - coalesce(f.filled, 0)) * a.entry_price) AS notional"
            " FROM risk_approvals a LEFT JOIN (SELECT approval_id, sum(quantity) AS filled"
            "  FROM practice_fills WHERE account_id = :a GROUP BY approval_id) f"
            "  ON f.approval_id = a.id"
            " WHERE a.account_id = :a AND a.decision = 'approve'"
            "  AND a.decided_at > clock_timestamp() - CAST(:keep AS interval)"
            "  AND a.quantity > coalesce(f.filled, 0)"
            "  AND NOT EXISTS (SELECT 1 FROM practice_orders o WHERE o.account_id = :a"
            "   AND o.approval_id = a.id AND o.state <> 'submitted')"
            "  AND (coalesce(f.filled, 0) > 0"
            "   OR EXISTS (SELECT 1 FROM practice_orders o WHERE o.account_id = :a"
            "    AND o.approval_id = a.id)"
            "   OR NOT EXISTS (SELECT 1 FROM practice_unused_approvals u WHERE u.account_id = :a"
            "    AND u.approval_id = a.id))"
            " GROUP BY a.symbol"
        ),
        {"a": account_id, "keep": RESERVATION},
    )
    return Books(balances, {r.symbol: Decimal(r.notional) for r in waiting})


def exposure(books: Books, marks: Mapping[str, Mark], now: datetime) -> Exposure | None:
    """Open notional per pair, or ``None`` (unknown) if a held pair has no fresh mark."""
    now = utc(now)
    notional = dict(books.pending)
    for balance in books.balances:
        symbol = BASES.get(balance.asset)
        if symbol is None or balance.total == 0:
            continue
        mark = marks.get(symbol)
        if mark is None or not -MARK_AHEAD <= now - utc(mark.at) <= MARK_MAX_AGE:
            return None
        notional[symbol] = notional.get(symbol, Decimal(0)) + balance.total * mark.bid
    return Exposure(notional)


async def read_marks(conn: AsyncConnection) -> dict[str, Mark]:
    rows = await conn.execute(text("SELECT symbol, bid, marked_at FROM practice_marks"))
    return {r.symbol: Mark(r.symbol, Decimal(r.bid), r.marked_at) for r in rows}


async def write_marks(conn: AsyncConnection, marks: Mapping[str, Mark]) -> None:
    """Store each mark unless a newer one is already there."""
    for mark in marks.values():
        await conn.execute(
            text(
                "INSERT INTO practice_marks AS m (symbol, bid, marked_at) VALUES (:s, :b, :t)"
                " ON CONFLICT (symbol) DO UPDATE SET bid = excluded.bid,"
                " marked_at = excluded.marked_at WHERE m.marked_at < excluded.marked_at"
            ),
            {"s": mark.symbol, "b": mark.bid, "t": mark.at},
        )


async def reconcile(conn: AsyncConnection, account_id: UUID, trigger: str) -> str:
    """Check the books and record the run (ADR-011 R4, R7); ``clean`` or ``unexplained`` (L2)."""
    await _account(conn, account_id)
    result = await conn.execute(
        text("SELECT practice_reconcile(:a, :t)"), {"a": account_id, "t": trigger}
    )
    return str(result.scalar_one())


async def _seen(conn: AsyncConnection, account_id: UUID, reported_at: datetime) -> None:
    """TD-45: an order list the bot made before this report changes nothing if it arrives late."""
    await conn.execute(
        text("SELECT practice_report_seen(:a, :at)"), {"a": account_id, "at": reported_at}
    )


async def _record_order(
    conn: AsyncConnection, account_id: UUID, order: PracticeOrder, *, is_open: bool
) -> str:
    result = await conn.execute(
        text("SELECT practice_order_record(:a, :ref, :cid, :s, :side, :type, :q, :p, :at, :open)"),
        {
            "a": account_id,
            "ref": order.order_ref,
            "cid": order.client_order_id,
            "s": order.symbol,
            "side": order.side,
            "type": order.order_type,
            "q": Decimal(order.quantity),
            "p": None if order.price is None else Decimal(order.price),
            "at": order.placed_at,
            "open": is_open,
        },
    )
    return str(result.scalar_one())


async def record_orders(conn: AsyncConnection, report: PracticeOrders) -> str:
    """Bring the account's orders to the bot's list of open ones: ``recorded``, or why an order was
    refused (the account is then halted at L2 by the database). The others are recorded either
    way. A list that is not newer than the last one changes nothing (``duplicate``)."""
    await _account(conn, report.account_id)
    newest = await conn.execute(
        text("SELECT practice_order_list_begin(:a, :at)"),
        {"a": report.account_id, "at": report.listed_at},
    )
    if not newest.scalar_one():
        return "duplicate"
    refused = [
        outcome
        for order in report.open_orders
        if (outcome := await _record_order(conn, report.account_id, order, is_open=True))
        not in ACCEPTED
    ]
    await conn.execute(
        text("SELECT practice_orders_close(:a, CAST(:refs AS text[]))"),
        {"a": report.account_id, "refs": [order.order_ref for order in report.open_orders]},
    )
    return refused[0] if refused else "recorded"


async def record_closed_order(conn: AsyncConnection, report: PracticeClosedOrder) -> str:
    """Record an exit order that closed without a fill (TD-51): ``recorded`` or ``duplicate``, or
    why it was refused (the account is then halted at L2 by the database)."""
    await _account(conn, report.account_id)
    await _seen(conn, report.account_id, report.reported_at)
    return await _record_order(conn, report.account_id, report.order, is_open=False)


async def record_fill(conn: AsyncConnection, fill: PracticeFill) -> str:
    """Record one reported fill and its order: ``recorded``, ``duplicate``, or why the books
    refused either (the account is then halted at L2 by the database)."""
    order = fill.order
    await _account(conn, fill.account_id)
    await _seen(conn, fill.account_id, fill.reported_at)
    quantity, price = Decimal(fill.quantity), Decimal(fill.price)
    result = await conn.execute(
        text("SELECT practice_fill_record(:a, :ref, :cid, :s, :side, :q, :p, :fee, :at)"),
        {
            "a": fill.account_id,
            "ref": order.order_ref,
            "cid": order.client_order_id,
            "s": order.symbol,
            "side": order.side,
            "q": quantity,
            "p": price,
            "fee": quantity * price * MIN_FEE_RATE,
            "at": fill.filled_at,
        },
    )
    outcome = str(result.scalar_one())
    if outcome == "recorded":
        await reconcile(conn, fill.account_id, "fill")
    if outcome in ACCEPTED:
        placed = await _record_order(conn, fill.account_id, order, is_open=False)
        if placed not in ACCEPTED:
            return placed
    return outcome


async def record_unused(conn: AsyncConnection, report: PracticeUnusedApproval) -> str:
    """The bot will not use the answer to this approval request (TD-75): ``recorded`` or
    ``duplicate``, or ``in_use`` when an order or a fill names it, and then it keeps counting."""
    await _account(conn, report.account_id)
    result = await conn.execute(
        text("SELECT practice_unused_approval(:a, :request)"),
        {"a": report.account_id, "request": report.request_id},
    )
    return str(result.scalar_one())


async def record_signal(conn: AsyncConnection, signal: PracticeSignal) -> str:
    """Record one signal: ``recorded``, ``duplicate`` (nothing new), or ``unapproved`` when it says
    approved and the named request was not."""
    await _account(conn, signal.account_id)
    result = await conn.execute(
        text(
            "SELECT trading_signal_record(:a, :strategy, :version, :s, :timeframe, :at, :entry,"
            " :stop, :outcome, :reason, :request)"
        ),
        {
            "a": signal.account_id,
            "strategy": signal.strategy,
            "version": signal.config_version,
            "s": signal.symbol,
            "timeframe": signal.timeframe,
            "at": signal.candle_at,
            "entry": Decimal(signal.entry_price),
            "stop": None if signal.stop_price is None else Decimal(signal.stop_price),
            "outcome": signal.outcome,
            "reason": signal.reason,
            "request": signal.request_id,
        },
    )
    return str(result.scalar_one())


def load_filters(path: Path) -> dict[str, SymbolRules]:
    """The filters per pair; empty (every entry refused) if the file is missing or invalid."""
    try:
        with path.open("rb") as handle:
            raw = tomllib.load(handle)
        if set(raw) != set(PAIRS):
            raise MoneyError("the practice filters must name exactly the approved pairs")
        found: dict[str, SymbolRules] = {}
        for pair, values in raw.items():
            if set(values) != _FILTER_KEYS or not all(isinstance(v, str) for v in values.values()):
                raise MoneyError(f"{pair}: four quoted decimal strings are required")
            found[pair] = SymbolRules(pair, **{k: Decimal(v) for k, v in values.items()})
        return found
    except Exception as exc:  # fail closed
        log.error("practice_filters_unreadable", error_type=type(exc).__name__)
        return {}


def filters_from_env(env: Mapping[str, str]) -> dict[str, SymbolRules]:
    path = env.get(FILTERS_ENV, "")
    return load_filters(Path(path)) if path else {}
