"""Whether the exchange's order rules are still the ones we use (TD-69, #449).

A practice order is checked against the price step, quantity step and minimums in
``config/practice_filters.toml``. The practice feed reads what Binance publishes for each pair
every ten seconds and stores it in ``market_rules``. Here the two are compared:

- all four equal, and read within the last 30 seconds: the pair may be traded;
- a value differs, or the exchange's answer has no usable value for it: ``exchange_rules_changed``;
- never read, too old or from the future: ``exchange_rules_unknown``.

Both refuse new entries for that pair only. Exits ask for no approval, so they stay possible. The
exchange's values are never used in place of ours: a person changes the file, in a pull request.
Only the four rules that the platform applies are compared.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.market import age
from tradecore.money import SymbolRules

__all__ = [
    "CHANGED",
    "NAMES",
    "UNKNOWN",
    "Published",
    "differences",
    "read_rules",
    "refusal",
    "write_rules",
]

NAMES: Final = ("tick_size", "step_size", "min_qty", "min_notional")
CHANGED: Final = "exchange_rules_changed"
UNKNOWN: Final = "exchange_rules_unknown"


@dataclass(frozen=True)
class Published:
    """What the exchange said about one pair. ``None``: the answer had no usable value for it."""

    seen_at: datetime  # before the request was sent
    tick_size: Decimal | None
    step_size: Decimal | None
    min_qty: Decimal | None
    min_notional: Decimal | None


async def write_rules(conn: AsyncConnection, found: Mapping[str, Published]) -> None:
    """Replace each pair's row, unless a newer one is stored. A row from the future (a clock that
    was wrong) never blocks the rows after it."""
    for symbol, one in found.items():
        await conn.execute(
            text(
                "INSERT INTO market_rules AS m"
                " (symbol, seen_at, tick_size, step_size, min_qty, min_notional)"
                " VALUES (:s, :at, :tick_size, :step_size, :min_qty, :min_notional)"
                " ON CONFLICT (symbol) DO UPDATE SET seen_at = excluded.seen_at,"
                " tick_size = excluded.tick_size, step_size = excluded.step_size,"
                " min_qty = excluded.min_qty, min_notional = excluded.min_notional"
                " WHERE m.seen_at < excluded.seen_at OR m.seen_at > clock_timestamp()"
            ),
            {"s": symbol, "at": one.seen_at} | {name: getattr(one, name) for name in NAMES},
        )


async def read_rules(conn: AsyncConnection) -> dict[str, Published]:
    rows = await conn.execute(
        text(
            "SELECT symbol, seen_at, tick_size, step_size, min_qty, min_notional FROM market_rules"
        )
    )
    return {
        r.symbol: Published(r.seen_at, r.tick_size, r.step_size, r.min_qty, r.min_notional)
        for r in rows
    }


def differences(ours: SymbolRules, theirs: Published) -> tuple[str, ...]:
    """The names of the rules that are not the same."""
    return tuple(name for name in NAMES if getattr(ours, name) != getattr(theirs, name))


def refusal(ours: SymbolRules, theirs: Published | None, now: datetime) -> str | None:
    """Why no entry is allowed for the pair, or ``None``."""
    if theirs is None or age(theirs.seen_at, now) is None:
        return UNKNOWN
    return CHANGED if differences(ours, theirs) else None
