"""The engine reads only approved configurations that are in force (S3-09a, #55; FR-11, FR-32).

:func:`effective_configs` returns, for one account, the configuration in force per strategy at
``now``, as the database's ``strategy_config_in_force`` defines it (migration 0014): approvals are
taken in the order they take effect, and one takes over only if it is not cancelled or superseded,
the configuration it was compared with at approval is still in force, and (a delayed increase)
it still passes validation. "The latest effective_at wins" is not used: an older pending increase
never takes effect after a newer change. A strategy with none is not run: the account stays in
cash for it (decision 4). ``now`` is passed in, never
read here, so the 24-hour delay is tested with a frozen clock.

The engine connects as ``trading_app`` (SELECT on both tables since migration 0014); every read
first sets ``app.account_id``, so row-level security confines it to that account (ADR-012). A row
that does not validate (an unapproved pair, a non-Decimal parameter) is skipped and reported, never
run (fail closed). Decimal only (NEW-6).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Final
from uuid import UUID

__all__ = ["PAIRS", "EffectiveConfig", "effective_configs"]

PAIRS: Final = frozenset({"BTC/USDT", "ETH/USDT", "BNB/USDT"})  # A30

_QUERY: Final = (
    "SELECT c.id, c.strategy, c.version, c.pairs, c.allocation, c.params, a.effective_at"
    " FROM strategy_configs c JOIN config_approvals a ON a.config_id = c.id"
    " WHERE c.account_id = %(account)s"
    " AND c.id = strategy_config_in_force(%(account)s, c.strategy, %(now)s)"
    " ORDER BY c.strategy"
)


@dataclass(frozen=True)
class EffectiveConfig:
    config_id: UUID
    strategy: str
    version: int
    pairs: tuple[str, ...]
    allocation: Decimal
    params: Mapping[str, Decimal]
    effective_at: datetime


def _parse(row: tuple[Any, ...]) -> EffectiveConfig | None:
    config_id, strategy, version, pairs, allocation, params, effective_at = row
    if not pairs or not set(pairs) <= PAIRS:
        return None
    try:
        share = Decimal(str(allocation))
        values = {
            key: Decimal(value) for key, value in dict(params).items() if isinstance(value, str)
        }
    except (InvalidOperation, TypeError, ValueError):
        return None
    if len(values) != len(params) or not Decimal(0) < share <= Decimal(1):
        return None
    return EffectiveConfig(config_id, strategy, version, tuple(pairs), share, values, effective_at)


def effective_configs(
    conn: Any, account_id: UUID, now: datetime
) -> tuple[dict[str, EffectiveConfig], list[UUID]]:
    """(the configuration in force per strategy, the ids skipped because they did not validate).

    ``conn`` is a psycopg connection; ``now`` must be timezone-aware (UTC, A44).
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware (UTC)")
    found: dict[str, EffectiveConfig] = {}
    skipped: list[UUID] = []
    with conn.cursor() as cur:
        cur.execute("SELECT set_config('app.account_id', %s, true)", (str(account_id),))
        cur.execute(_QUERY, {"account": account_id, "now": now})
        for row in cur.fetchall():
            # One row per strategy: one approval per configuration, one id per strategy.
            parsed = _parse(row)
            if parsed is None:
                skipped.append(row[0])
                continue  # fail closed: an invalid row is never run, and older rows are not used
            found[row[1]] = parsed
    return found, skipped
