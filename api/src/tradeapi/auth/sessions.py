"""Server-side sessions and the auth reads, under row-level security (S2-03, A28, #115).

Every function runs inside the caller's transaction on an ``api_app`` connection, and sets the
transaction-local settings the policies read:

- ``app.session_hash``: the SHA-256 hex of the cookie token. With only this set, exactly that
  session row is visible (and may be revoked); a wrong or missing hash shows nothing.
- ``app.user_id``: the signed-in user, taken from the session row found by hash (never from the
  request). Needed to create a session, to list the user's memberships and to read the user.

``api_app`` cannot read ``users`` directly (migration 0004, S2-04): ``user_by_email_hash`` calls
``auth_user_by_email_hash`` (login only; the one lookup that returns the password hash) and
``user_by_id`` calls ``auth_user_by_id``, which returns the signed-in user only and never the hash.

TD-07: there is no plain-text email any more. Login looks the user up by the email HMAC (the blind
index); ``UserRow`` carries that HMAC. Account names are sealed under the account owner's data key
and opened here with ``PII_KEK`` (``memberships``); RBAC reads roles only (``member_roles``).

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

from tradeapi.auth import pii
from tradeapi.auth.crypto import Sealed, new_token, token_hash

__all__ = [
    "LIFETIMES",
    "Context",
    "LoginUser",
    "Membership",
    "SessionRow",
    "TotpRow",
    "UserRow",
    "claim_totp_step",
    "create_session",
    "db_now",
    "find_session",
    "member_roles",
    "memberships",
    "revoke_session",
    "totp_secret",
    "user_by_email_hash",
    "user_by_id",
    "user_email",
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
    """The signed-in user, without the password hash. ``email_hash`` is the blind index (TD-07);
    None only for an erased user, who is also ``disabled``."""

    id: UUID
    email_hash: str | None
    platform_role: str
    disabled: bool


@dataclass(frozen=True)
class LoginUser:
    """The login lookup: the only row type that carries the password hash."""

    id: UUID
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


async def user_by_email_hash(conn: AsyncConnection, email_hash: str) -> LoginUser | None:
    """The (not erased) user with this email HMAC, for the password check at login."""
    result = await conn.execute(
        text("SELECT id, password_hash, platform_role, disabled FROM auth_user_by_email_hash(:e)"),
        {"e": email_hash},
    )
    row = result.one_or_none()
    if row is None:
        return None
    user_id, password_hash, role, disabled = row
    return LoginUser(user_id, str(password_hash), str(role), bool(disabled))


async def user_by_id(conn: AsyncConnection, user_id: UUID) -> UserRow | None:
    """The signed-in user; None unless ``app.user_id`` is ``user_id`` (set by find_session)."""
    result = await conn.execute(
        text("SELECT id, email_hash, platform_role, disabled FROM auth_user_by_id(:u)"),
        {"u": user_id},
    )
    row = result.one_or_none()
    if row is None:
        return None
    found, hashed, role, disabled = row
    return UserRow(found, None if hashed is None else str(hashed), str(role), bool(disabled))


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


async def user_email(conn: AsyncConnection, user_id: UUID, kek: bytes) -> str:
    """The signed-in user's own email, opened under their data key (``app.user_id`` must be set).

    Raises :class:`pii.PiiError` if it cannot be opened."""
    row = (
        await conn.execute(
            text(
                "SELECT email_ct, email_nonce, wrapped_dek, dek_nonce, kek_version"
                " FROM auth_user_pii(:u)"
            ),
            {"u": user_id},
        )
    ).one_or_none()
    if row is None or row[0] is None or row[2] is None:
        raise pii.PiiError
    ct, nonce, wrapped, wnonce, version = row
    dek = pii.unwrap(kek, user_id, pii.WrappedKey(bytes(wrapped), bytes(wnonce), version))
    return pii.open_email(dek, user_id, pii.Sealed(bytes(ct), bytes(nonce)))


async def member_roles(conn: AsyncConnection, user_id: UUID) -> dict[UUID, str]:
    """The user's roles in active accounts (RLS: ``app.user_id``); no names, nothing decrypted."""
    await _set(conn, "app.user_id", str(user_id))
    result = await conn.execute(
        text(
            "SELECT m.account_id, m.role"
            " FROM account_memberships m JOIN accounts a ON a.id = m.account_id"
            " WHERE m.user_id = :u AND a.status = 'active'"
        ),
        {"u": user_id},
    )
    return {account_id: str(role) for account_id, role in result}


async def memberships(conn: AsyncConnection, user_id: UUID, kek: bytes) -> list[Membership]:
    """The user's memberships in active accounts, with each account's name opened for them.

    Raises :class:`pii.PiiError` if a name or key that exists does not open (integrity failure).
    """
    await _set(conn, "app.user_id", str(user_id))
    result = await conn.execute(
        text(
            "SELECT account_id, role, display_name, name_ct, name_nonce, name_key_user,"
            " wrapped_dek, dek_nonce, kek_version FROM auth_member_accounts(:u)"
        ),
        {"u": user_id},
    )
    out = []
    for account_id, role, plain, ct, nonce, owner, wrapped, wnonce, version in result:
        sealed = None if ct is None else pii.Sealed(bytes(ct), bytes(nonce))
        key = None if wrapped is None else pii.WrappedKey(bytes(wrapped), bytes(wnonce), version)
        name = pii.account_name(
            kek, account_id, plain=plain, sealed=sealed, owner_id=owner, owner_key=key
        )
        out.append(Membership(account_id, name, str(role)))
    return sorted(out, key=lambda m: (m.display_name, str(m.account_id)))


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
