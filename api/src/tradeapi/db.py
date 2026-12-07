"""Transactions with the row-level security settings for an authorised request (S2-04).

Handlers never set ``app.*`` themselves:

- ``account_tx(engine, authz)`` for ``account_*`` routes: sets ``app.user_id`` and
  ``app.account_id`` (transaction-local) from the session, and re-checks the membership inside the
  same transaction, so a membership removed after the RBAC check is refused (403).
- ``platform_tx(engine, authz)`` for ``platform_*`` routes: sets ``app.user_id`` and
  ``app.scope = 'platform'``, never ``app.account_id``, and re-checks the platform role. Row-level
  security then shows platform rows only, never an account's.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from tradeapi.auth import sessions as store
from tradeapi.rbac.roles import ACCOUNT_ROLES, FORBIDDEN, PLATFORM_ROLES, Authz

__all__ = ["account_tx", "platform_read_tx", "platform_tx"]


async def _set(conn: AsyncConnection, name: str, value: str) -> None:
    await conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": name, "v": value})


@asynccontextmanager
async def account_tx(engine: AsyncEngine, authz: Authz) -> AsyncIterator[AsyncConnection]:
    allowed = ACCOUNT_ROLES.get(authz.declaration)
    if allowed is None or authz.user_id is None or authz.active_account_id is None:
        raise RuntimeError("account_tx needs an allowed account_* authorisation")
    async with engine.begin() as conn:
        await _set(conn, "app.user_id", str(authz.user_id))
        await _set(conn, "app.account_id", str(authz.active_account_id))
        role = (
            await conn.execute(
                text(
                    "SELECT m.role FROM account_memberships m"
                    " JOIN accounts a ON a.id = m.account_id"
                    " WHERE m.account_id = :a AND m.user_id = :u AND a.status = 'active'"
                ),
                {"a": authz.active_account_id, "u": authz.user_id},
            )
        ).scalar_one_or_none()
        if role not in allowed:
            raise FORBIDDEN
        yield conn


@asynccontextmanager
async def platform_tx(engine: AsyncEngine, authz: Authz) -> AsyncIterator[AsyncConnection]:
    allowed = PLATFORM_ROLES.get(authz.declaration)
    if allowed is None or authz.user_id is None:
        raise RuntimeError("platform_tx needs an allowed platform_* authorisation")
    async with engine.begin() as conn:
        await _set(conn, "app.user_id", str(authz.user_id))
        user = await store.user_by_id(conn, authz.user_id)
        if user is None or user.disabled or user.platform_role not in allowed:
            raise FORBIDDEN
        await _set(conn, "app.scope", "platform")
        yield conn


@asynccontextmanager
async def platform_read_tx(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """A read transaction that sees platform rows only (S2-08): ``app.scope = 'platform'`` and no
    ``app.account_id``, so row-level security shows no account's rows. For data every signed-in
    user may read, such as the platform-wide halt; never for writes."""
    async with engine.begin() as conn:
        await _set(conn, "app.scope", "platform")
        yield conn
