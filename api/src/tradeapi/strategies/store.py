"""Database calls for strategy configurations (S3-09a, migration 0014).

Reads run under ``account_tx`` (row-level security confines them to the session's account). Every
write is a ``SECURITY DEFINER`` function that re-checks the actor and account (SQLSTATE 42501 for
anyone but an active owner of the session's account); ``api_app`` cannot write either table.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.rbac.roles import FORBIDDEN
from tradeapi.strategies.classify import ConfigContent

__all__ = [
    "Approval",
    "ConfigRow",
    "TestRow",
    "Withdrawal",
    "approve",
    "bind_tests",
    "by_id",
    "cancel",
    "effective",
    "list_configs",
    "propose",
    "tests",
    "withdraw",
]

INSUFFICIENT_PRIVILEGE: Final = "42501"


@dataclass(frozen=True)
class ConfigRow:
    id: UUID
    strategy: str
    version: int
    pairs: tuple[str, ...]
    allocation: Decimal
    params: dict[str, Decimal]
    risk_increasing: bool
    config_hash: str
    created_at: datetime
    approved_at: datetime | None
    effective_at: datetime | None
    cancelled_at: datetime | None
    superseded_at: datetime | None
    superseded_by: UUID | None
    timeframe: str | None
    withdrawn_at: datetime | None

    @property
    def content(self) -> ConfigContent:
        return ConfigContent(self.pairs, self.allocation, self.params, self.timeframe)


# Each statement is one complete constant literal (no string building), so no value can reach
# the SQL text; every value is a bound parameter.
_SELECT_ALL: Final = (
    "SELECT c.id, c.strategy, c.version, c.pairs, c.allocation, c.params, c.risk_increasing,"
    " c.config_hash, c.created_at, a.approved_at, a.effective_at, a.cancelled_at,"
    " a.superseded_at, a.superseded_by, c.timeframe, a.withdrawn_at"
    " FROM strategy_configs c LEFT JOIN config_approvals a ON a.config_id = c.id"
    " ORDER BY c.strategy, c.version"
)
_SELECT_EFFECTIVE: Final = (
    "SELECT c.id, c.strategy, c.version, c.pairs, c.allocation, c.params, c.risk_increasing,"
    " c.config_hash, c.created_at, a.approved_at, a.effective_at, a.cancelled_at,"
    " a.superseded_at, a.superseded_by, c.timeframe, a.withdrawn_at"
    " FROM strategy_configs c LEFT JOIN config_approvals a ON a.config_id = c.id"
    # The one definition of "in force" (migration 0014): never "the latest effective_at wins".
    " WHERE c.id = strategy_config_in_force(app_account_id(), :s, now())"
)
_SELECT_BY_ID: Final = (
    "SELECT c.id, c.strategy, c.version, c.pairs, c.allocation, c.params, c.risk_increasing,"
    " c.config_hash, c.created_at, a.approved_at, a.effective_at, a.cancelled_at,"
    " a.superseded_at, a.superseded_by, c.timeframe, a.withdrawn_at"
    " FROM strategy_configs c LEFT JOIN config_approvals a ON a.config_id = c.id"
    " WHERE c.id = :c"
)


def _row(r: Any) -> ConfigRow:
    params = r[5] if isinstance(r[5], dict) else json.loads(r[5])
    return ConfigRow(
        id=r[0],
        strategy=r[1],
        version=r[2],
        pairs=tuple(r[3]),
        allocation=Decimal(r[4]),
        params={k: Decimal(str(v)) for k, v in params.items()},
        risk_increasing=r[6],
        config_hash=r[7],
        created_at=r[8],
        approved_at=r[9],
        effective_at=r[10],
        cancelled_at=r[11],
        superseded_at=r[12],
        superseded_by=r[13],
        timeframe=r[14],
        withdrawn_at=r[15],
    )


async def list_configs(conn: AsyncConnection) -> list[ConfigRow]:
    rows = await conn.execute(text(_SELECT_ALL))
    return [_row(r) for r in rows]


async def effective(conn: AsyncConnection, strategy: str) -> ConfigRow | None:
    """The configuration in force now for ``strategy`` (database clock), or None (cash).

    ``strategy_config_in_force`` decides: a cancelled or superseded approval, or a delayed one
    whose baseline is no longer in force or that no longer validates, never takes over.
    """
    rows = await conn.execute(
        text(_SELECT_EFFECTIVE),
        {"s": strategy},
    )
    found = rows.first()
    return None if found is None else _row(found)


async def by_id(conn: AsyncConnection, config: UUID) -> ConfigRow | None:
    """One configuration of the session's account (row-level security), or None."""
    rows = await conn.execute(text(_SELECT_BY_ID), {"c": config})
    found = rows.first()
    return None if found is None else _row(found)


@dataclass(frozen=True)
class Approval:
    result: str  # approved | not_found | hash_mismatch | already_approved | superseded | halted
    approved_at: datetime | None
    effective_at: datetime | None
    risk_increasing: bool | None  # decided again by the database at approval
    superseded: tuple[UUID, ...]  # pending approvals of the strategy this one superseded


async def _call(conn: AsyncConnection, sql: str, params: dict[str, object]) -> Any:
    try:
        return await conn.execute(text(sql), params)
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == INSUFFICIENT_PRIVILEGE:
            raise FORBIDDEN from None
        raise


async def propose(  # noqa: PLR0913 - the actor, the account and the configuration's fields
    conn: AsyncConnection,
    actor: UUID,
    account: UUID,
    strategy: str,
    config: ConfigContent,
    *,
    increasing: bool,
    digest: str,
) -> tuple[UUID, int]:
    result = await _call(
        conn,
        "SELECT config_id, version FROM strategy_config_propose(:u, :a, :s, CAST(:p AS jsonb),"
        " :pairs, :alloc, :inc, :h, :tf)",
        {
            "u": actor,
            "a": account,
            "s": strategy,
            "p": json.dumps({k: format(v, "f") for k, v in config.params.items()}),
            "pairs": list(config.pairs),
            "alloc": config.allocation,
            "inc": increasing,
            "h": digest,
            "tf": config.timeframe,
        },
    )
    row = result.one()
    return row[0], row[1]


async def approve(  # noqa: PLR0913 - the actor, the account, the config and both hashes
    conn: AsyncConnection,
    actor: UUID,
    account: UUID,
    config: UUID,
    *,
    digest: str,
    assertion: str,
) -> Approval:
    result = await _call(
        conn,
        "SELECT result, approved_at, effective_at, risk_increasing, superseded"
        " FROM strategy_config_approve(:u, :a, :c, :h, :x)",
        {"u": actor, "a": account, "c": config, "h": digest, "x": assertion},
    )
    row = result.one()
    return Approval(str(row[0]), row[1], row[2], row[3], tuple(row[4] or ()))


async def bind_tests(  # noqa: PLR0913 - the actor, the account, the config and its records
    conn: AsyncConnection,
    actor: UUID,
    account: UUID,
    config: UUID,
    records: Sequence[tuple[UUID, str]],
    *,
    assertion: str,
) -> bool:
    """Tie the approval made in this transaction to the passed tests it names (migration 0051).

    ``False`` when any of them does not count for this configuration: roll the approval back."""
    result = await _call(
        conn,
        "SELECT strategy_config_bind_g2(:u, :a, :c, :x, CAST(:ids AS uuid[]),"
        " CAST(:hashes AS text[]))",
        {
            "u": actor,
            "a": account,
            "c": config,
            "x": assertion,
            "ids": [record for record, _ in records],
            "hashes": [digest for _, digest in records],
        },
    )
    return bool(result.scalar_one())


@dataclass(frozen=True)
class TestRow:
    """What the newest strategy test of a configuration's settings says about one pair."""

    __test__ = False  # not a test class, whatever pytest makes of its name

    record_id: UUID
    record_hash: str
    pair: str
    verdict: str
    trades: int
    expected_edge: Decimal | None
    created_at: datetime  # when the test ran, not when it was recorded
    stands: bool  # a pass, and no later test of the same strategy failed
    approved: bool  # the approval names it


# Of the settings the configuration names, and for its own pairs. The record that its approval names
# comes before a newer one.
_TESTS: Final = text(
    "SELECT DISTINCT ON (c.id, g.pair) c.id AS config_id, g.id AS record_id, g.record_hash,"
    " g.pair, g.verdict, g.trades, g.expected_edge, g.ran_at AS created_at,"
    " g2_record_stands(g.id) AS stands, b.record_id IS NOT NULL AS approved"
    " FROM strategy_configs c JOIN g2_records g ON g.strategy = c.strategy"
    " AND g.timeframe = coalesce(c.timeframe, '5m') AND g.pair = ANY (c.pairs)"
    " AND g.params_hash = g2_params_hash(c.params)"
    " LEFT JOIN config_g2_records b ON b.config_id = c.id AND b.record_id = g.id"
    " ORDER BY c.id, g.pair, (b.record_id IS NOT NULL) DESC, g.ran_at DESC"
)


async def tests(conn: AsyncConnection) -> dict[UUID, list[TestRow]]:
    """The tests of every configuration of the session's account, one per pair."""
    found: dict[UUID, list[TestRow]] = {}
    for row in (await conn.execute(_TESTS)).mappings():
        values = {name: row[name] for name in TestRow.__dataclass_fields__}
        found.setdefault(row["config_id"], []).append(TestRow(**values))
    return found


async def cancel(conn: AsyncConnection, actor: UUID, account: UUID, config: UUID) -> str:
    result = await _call(
        conn,
        "SELECT strategy_config_cancel(:u, :a, :c)",
        {"u": actor, "a": account, "c": config},
    )
    return str(result.scalar_one())


@dataclass(frozen=True)
class Withdrawal:
    result: str  # withdrawn | not_found | not_in_force | already_withdrawn
    withdrawn_at: datetime | None
    cancelled: tuple[UUID, ...]  # approvals still pending, cancelled with it


async def withdraw(
    conn: AsyncConnection, actor: UUID, account: UUID, config: UUID, *, assertion: str
) -> Withdrawal:
    result = await _call(
        conn,
        "SELECT result, withdrawn_at, cancelled FROM strategy_config_withdraw(:u, :a, :c, :x)",
        {"u": actor, "a": account, "c": config, "x": assertion},
    )
    row = result.one()
    return Withdrawal(str(row[0]), row[1], tuple(row[2] or ()))
