"""Database calls for starting capital and the floor ratchet (S4-03, migration 0015).

Each call is one ``SECURITY DEFINER`` function that re-checks that the actor is the platform
owner and writes ``capital_floor_state`` and the audit row in one transaction, the audit row last
(TD-06). ``api_app`` has no INSERT, UPDATE or DELETE on the table, and the database refuses any
update that lowers the floor.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth.audit import AUDIT_BUSY, LOCK_NOT_AVAILABLE
from tradeapi.rbac.roles import FORBIDDEN

__all__ = ["NO_SUCH_ACCOUNT", "set_ratchet", "set_starting"]

INSUFFICIENT_PRIVILEGE: Final = "42501"
UNDEFINED_OBJECT: Final = "42704"
NO_SUCH_ACCOUNT: Final = "no_such_account"


async def _call(conn: AsyncConnection, sql: str, params: dict[str, object]) -> str:
    try:
        await conn.execute(text("SET LOCAL lock_timeout = '2s'"))
        return str((await conn.execute(text(sql), params)).scalar_one())
    except DBAPIError as exc:
        state = getattr(exc.orig, "sqlstate", None)
        if state == LOCK_NOT_AVAILABLE:
            raise AUDIT_BUSY from None
        if state == INSUFFICIENT_PRIVILEGE:
            raise FORBIDDEN from None
        if state == UNDEFINED_OBJECT:
            return NO_SUCH_ACCOUNT
        raise


async def set_starting(
    conn: AsyncConnection, actor: UUID, account: UUID, amount: Decimal, label: str
) -> str:
    """``set``, ``already_set`` (C0 is set once; S9-01 changes it) or ``no_such_account``."""
    return await _call(
        conn,
        "SELECT capital_set_starting(:u, :a, :amount, :label)",
        {"u": actor, "a": account, "amount": amount, "label": label},
    )


async def set_ratchet(
    conn: AsyncConnection, actor: UUID, account: UUID, *, enabled: bool, fraction: Decimal | None
) -> str:
    """``set`` or ``no_starting_capital``. Never lowers a floor already reached."""
    return await _call(
        conn,
        "SELECT capital_set_ratchet(:u, :a, :enabled, :fraction)",
        {"u": actor, "a": account, "enabled": enabled, "fraction": fraction},
    )
