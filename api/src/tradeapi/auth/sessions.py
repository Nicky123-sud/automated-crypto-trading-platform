"""Server-side sessions and the auth reads, under row-level security (S2-03, A28, #115).

Every function runs inside the caller's transaction on an ``api_app`` connection, and sets the
transaction-local settings the policies read:

- ``app.session_hash``: the SHA-256 hex of the cookie token. With only this set, exactly that
  session row is visible (and may be revoked); a wrong or missing hash shows nothing.
- ``app.user_id``: the signed-in user, taken from the session row found by hash (never from the
  request). Needed to create a session and to list the user's memberships.

The session token is never stored or logged; only its hash reaches the database.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth.crypto import Sealed, new_token, token_hash

__all__ = [
    "LIFETIMES",
    "Context",
    "Membership",
    "SessionRow",
    "TotpRow",
    "UserRow",
    "claim_totp_step",
    "create_session",
    "db_now",
    "find_session",
    "memberships",
    "revoke_session",
    "totp_secret",
    "user_by_email",
    "user_by_id",
]

Context = Literal["pending_totp", "viewer", "admin"]
LIFETIMES: Final[dict[Context, timedelta]] = {
    "pending_totp": timedelta(minutes=5),
    "viewer": timedelta(days=7),
    "admin": timedelta(hours=12),
}
SIGNED_IN: Final[tuple[Context, ...]] = ("viewer", "admin")


@dataclass(frozen=True)
class UserRow:
    id: UUID
    email: str
    password_hash: str
    platform_role: str
    disabled: bool


@dataclass(frozen=True)
class SessionRow:
    user_id: UUID
    active_account_id: UUID | None
    role_context: Context
    expires_at: datetime


@dataclass(frozen=True)
class Membership:
    account_id: UUID
    display_name: str
    role: str


@dataclass(frozen=True)
class TotpRow:
    sealed: Sealed
    last_used_step: int | None


async def _set(conn: AsyncConnection, name: str, value: str) -> None:
    await conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": name, "v": value})


async def db_now(conn: AsyncConnection) -> datetime:
    now: datetime = (await conn.execute(text("SELECT now()"))).scalar_one()
    return now


def _user(row: Sequence[object] | None) -> UserRow | None:
    if row is None:
        return None
    user_id, email, password_hash, role, disabled = row
    return UserRow(
        id=user_id,  # type: ignore[arg-type]
        email=str(email),
        password_hash=str(password_hash),
        platform_role=str(role),
        disabled=bool(disabled),
    )


async def user_by_email(conn: AsyncConnection, email: str) -> UserRow | None:
    result = await conn.execute(
        text(
            "SELECT id, email, password_hash, platform_role, disabled_at IS NOT NULL"
            " FROM users WHERE email = :e"
        ),
        {"e": email},
    )
    return _user(result.one_or_none())


async def user_by_id(conn: AsyncConnection, user_id: UUID) -> UserRow | None:
    result = await conn.execute(
        text(
            "SELECT id, email, password_hash, platform_role, disabled_at IS NOT NULL"
            " FROM users WHERE id = :u"
        ),
        {"u": user_id},
    )
    return _user(result.one_or_none())


async def create_session(
    conn: AsyncConnection,
    user_id: UUID,
    context: Context,
    expires_at: datetime,
    active_account_id: UUID | None = None,
) -> str:
    """Insert a session row and return the new token (the caller sets it as a cookie)."""
    await _set(conn, "app.user_id", str(user_id))
    token = new_token()
    await conn.execute(
        text(
            "INSERT INTO sessions (id_hash, user_id, active_account_id, role_context, expires_at)"
            " VALUES (:h, :u, :a, :c, :x)"
        ),
        {
            "h": token_hash(token),
            "u": user_id,
            "a": active_account_id,
            "c": context,
            "x": expires_at,
        },
    )
    return token


async def find_session(
    conn: AsyncConnection, token: str, contexts: Sequence[Context] = SIGNED_IN
) -> SessionRow | None:
    """The live (unexpired, unrevoked) session for ``token`` in one of ``contexts``."""
    await _set(conn, "app.session_hash", token_hash(token))
    result = await conn.execute(
        text(
            "SELECT user_id, active_account_id, role_context, expires_at FROM sessions"
            " WHERE id_hash = :h AND revoked_at IS NULL AND expires_at > now()"
            " AND role_context = ANY(:c)"
        ),
        {"h": token_hash(token), "c": list(contexts)},
    )
    row = result.one_or_none()
    if row is None:
        return None
    user_id, account_id, context, expires_at = row
    await _set(conn, "app.user_id", str(user_id))
    return SessionRow(user_id, account_id, context, expires_at)


async def revoke_session(conn: AsyncConnection, token: str) -> UUID | None:
    """Revoke the session for ``token`` if it is not revoked yet; return its user id."""
    await _set(conn, "app.session_hash", token_hash(token))
    result = await conn.execute(
        text(
            "UPDATE sessions SET revoked_at = now()"
            " WHERE id_hash = :h AND revoked_at IS NULL RETURNING user_id"
        ),
        {"h": token_hash(token)},
    )
    user_id: UUID | None = result.scalar_one_or_none()
    return user_id


async def memberships(conn: AsyncConnection, user_id: UUID) -> list[Membership]:
    """The user's memberships in active accounts (RLS: ``app.user_id``)."""
    await _set(conn, "app.user_id", str(user_id))
    result = await conn.execute(
        text(
            "SELECT m.account_id, a.display_name, m.role"
            " FROM account_memberships m JOIN accounts a ON a.id = m.account_id"
            " WHERE m.user_id = :u AND a.status = 'active'"
            " ORDER BY a.display_name, m.account_id"
        ),
        {"u": user_id},
    )
    return [Membership(a, str(n), str(r)) for a, n, r in result]


async def totp_secret(conn: AsyncConnection, user_id: UUID) -> TotpRow | None:
    result = await conn.execute(
        text(
            "SELECT ciphertext, nonce, key_version, last_used_step FROM totp_secrets"
            " WHERE user_id = :u"
        ),
        {"u": user_id},
    )
    row = result.one_or_none()
    if row is None:
        return None
    ciphertext, nonce, key_version, last_used_step = row
    return TotpRow(Sealed(bytes(ciphertext), bytes(nonce), int(key_version)), last_used_step)


async def claim_totp_step(conn: AsyncConnection, user_id: UUID, step: int) -> bool:
    """Record ``step`` as used; False if it (or a later step) was already used (a replay).

    The condition is in the UPDATE itself, so two concurrent requests cannot both succeed.
    """
    result = await conn.execute(
        text(
            "UPDATE totp_secrets SET last_used_step = :s"
            " WHERE user_id = :u AND (last_used_step IS NULL OR last_used_step < :s)"
        ),
        {"s": step, "u": user_id},
    )
    return result.rowcount == 1
