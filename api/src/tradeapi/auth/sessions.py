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

TD-32 (A67): a signed-in session ends 12 hours after sign-in, or after 30 minutes in which the user
did nothing. ``find_session`` checks both; only ``touch_session`` moves the idle time.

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
    "MAX_ABSOLUTE",
    "MAX_IDLE",
    "PENDING_LIFETIME",
    "Context",
    "Details",
    "LoginUser",
    "Membership",
    "OwnSession",
    "ResetLink",
    "SessionLimits",
    "SessionRow",
    "TotpRow",
    "UserRow",
    "act_as",
    "authenticator_change",
    "change_password",
    "claim_totp_step",
    "create_session",
    "db_now",
    "end_own_session",
    "find_session",
    "lock_user",
    "member_roles",
    "memberships",
    "own_sessions",
    "password_reset_failed",
    "password_reset_user",
    "reset_password",
    "revoke_session",
    "totp_secret",
    "touch_session",
    "user_by_email_hash",
    "user_by_id",
    "user_email",
]

Context = Literal["pending_totp", "viewer", "admin"]
PENDING_LIFETIME: Final = timedelta(minutes=5)
MAX_ABSOLUTE: Final = timedelta(hours=12)
MAX_IDLE: Final = timedelta(minutes=30)
# A session's last-seen time is written at most this often, not on every request.
TOUCH_EVERY: Final = timedelta(seconds=30)
SIGNED_IN: Final[tuple[Context, ...]] = ("viewer", "admin")


@dataclass(frozen=True)
class SessionLimits:
    """How long a signed-in session lasts, in either view; never above the owner's maximums."""

    absolute: timedelta = MAX_ABSOLUTE
    idle: timedelta = MAX_IDLE

    def __post_init__(self) -> None:
        if not timedelta(0) < self.absolute <= MAX_ABSOLUTE:
            raise ValueError("the absolute session limit is at most 12 hours")
        if not timedelta(0) < self.idle <= MAX_IDLE:
            raise ValueError("the idle session limit is at most 30 minutes")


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
    created_at: datetime
    expires_at: datetime
    password_leaked: bool


@dataclass(frozen=True)
class Details:
    """The rest of a new session. ``signed_in_at`` carries the start of the session it replaces
    (changing the account or the view is not a new sign-in); None: it starts now.
    ``password_leaked`` (A82): the password of this sign-in is on the public leak list."""

    active_account_id: UUID | None = None
    agent: str | None = None
    signed_in_at: datetime | None = None
    password_leaked: bool = False


@dataclass(frozen=True)
class OwnSession:
    """One line of the user's own session list: no token, no hash, no address."""

    id: UUID
    context: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    agent: str | None
    current: bool


@dataclass(frozen=True)
class ResetLink:
    """TD-54. ``result``: ok, unknown, expired, email_mismatch or not_allowed (audit only)."""

    result: str
    user_id: UUID | None  # set only when ok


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


async def lock_user(conn: AsyncConnection, user_id: UUID, password_hash: str | None = None) -> bool:
    """Take the user's sign-in lock until the transaction ends; False if they may not sign in.

    Whoever replaces a session or a password calls this first, before any other lock. Then nothing
    that ends all of the user's sessions can miss one that is being made. With ``password_hash``:
    also False if that is no longer the stored hash."""
    allowed: bool = (
        await conn.execute(
            text("SELECT auth_lock_user(:u, :h)"), {"u": user_id, "h": password_hash}
        )
    ).scalar_one()
    return allowed


async def change_password(
    conn: AsyncConnection, user_id: UUID, old_hash: str, new_hash: str
) -> int | None:
    """Replace the signed-in user's password hash and revoke all their sessions and devices.

    Returns how many signed-in sessions this ended, or None if ``old_hash``
    is no longer the stored one, or the user is disabled: then nothing changed."""
    ended: int | None = (
        await conn.execute(
            text("SELECT auth_change_password(:u, :o, :n)"),
            {"u": user_id, "o": old_hash, "n": new_hash},
        )
    ).scalar_one()
    return ended


async def act_as(conn: AsyncConnection, user_id: UUID) -> None:
    """Read this user's rows for the rest of the transaction. The id must come from the database
    (a session or a reset link), never from the request."""
    await _set(conn, "app.user_id", str(user_id))


async def password_reset_user(conn: AsyncConnection, token_hash: str, email_hash: str) -> ResetLink:
    """TD-54: whose open link this is, if the email is that user's."""
    row = (
        await conn.execute(
            text("SELECT result, user_id FROM auth_password_reset_user(:t, :e)"),
            {"t": token_hash, "e": email_hash},
        )
    ).one()
    return ResetLink(str(row[0]), row[1])


async def password_reset_failed(conn: AsyncConnection, token_hash: str) -> bool:
    """Count a wrong code against the link; True if that ended it."""
    ended: bool = (
        await conn.execute(text("SELECT auth_password_reset_failed(:t)"), {"t": token_hash})
    ).scalar_one()
    return ended


async def reset_password(
    conn: AsyncConnection, token_hash: str, email_hash: str, new_hash: str
) -> int | None:
    """Use the link: the new hash is stored, and every session, device and the link end.

    Returns how many signed-in sessions ended, or None if the link is not good any more."""
    ended: int | None = (
        await conn.execute(
            text("SELECT auth_reset_password(:t, :e, :n)"),
            {"t": token_hash, "e": email_hash, "n": new_hash},
        )
    ).scalar_one()
    return ended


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
    details: Details | None = None,
) -> str:
    """Insert a session row and return the new token (the caller sets it as a cookie)."""
    details = details or Details()
    await _set(conn, "app.user_id", str(user_id))
    token = new_token()
    await conn.execute(
        text(
            "INSERT INTO sessions (id_hash, user_id, active_account_id, role_context, expires_at,"
            " created_at, agent, password_leaked)"
            " VALUES (:h, :u, :a, :c, :x, coalesce(CAST(:s AS timestamptz), now()), :g, :l)"
        ),
        {
            "h": token_hash(token),
            "u": user_id,
            "a": details.active_account_id,
            "c": context,
            "x": expires_at,
            "s": details.signed_in_at,
            "g": details.agent,
            "l": details.password_leaked,
        },
    )
    return token


async def find_session(
    conn: AsyncConnection,
    token: str,
    limits: SessionLimits,
    contexts: Sequence[Context] = SIGNED_IN,
) -> SessionRow | None:
    """The live session for ``token`` in one of ``contexts``: not expired, idle or revoked.

    Looking a session up does not keep it alive; see :func:`touch_session`."""
    await _set(conn, "app.session_hash", token_hash(token))
    result = await conn.execute(
        text(
            "SELECT user_id, active_account_id, role_context, created_at, expires_at,"
            " password_leaked"
            " FROM sessions WHERE id_hash = :h AND revoked_at IS NULL AND expires_at > now()"
            " AND last_seen_at > now() - :idle AND role_context = ANY(:c)"
        ),
        {"h": token_hash(token), "c": list(contexts), "idle": limits.idle},
    )
    row = result.one_or_none()
    if row is None:
        return None
    await _set(conn, "app.user_id", str(row.user_id))
    return SessionRow(*row)


async def touch_session(conn: AsyncConnection, token: str) -> None:
    """The user did something: the idle time starts again. Call it after ``find_session``."""
    await conn.execute(
        text(
            "UPDATE sessions SET last_seen_at = now()"
            " WHERE id_hash = :h AND revoked_at IS NULL AND last_seen_at < now() - :every"
        ),
        {"h": token_hash(token), "every": TOUCH_EVERY},
    )


async def own_sessions(
    conn: AsyncConnection, user_id: UUID, token: str, limits: SessionLimits
) -> list[OwnSession]:
    """The user's live signed-in sessions, the most recently used first."""
    await _set(conn, "app.user_id", str(user_id))
    result = await conn.execute(
        text(
            "SELECT public_id, role_context, created_at, last_seen_at, expires_at, agent,"
            " id_hash = :h FROM sessions WHERE user_id = :u AND revoked_at IS NULL"
            " AND expires_at > now() AND last_seen_at > now() - :idle"
            " AND role_context = ANY(:c) ORDER BY last_seen_at DESC, public_id"
        ),
        {"h": token_hash(token), "u": user_id, "c": list(SIGNED_IN), "idle": limits.idle},
    )
    return [OwnSession(*row) for row in result]


async def end_own_session(
    conn: AsyncConnection, user_id: UUID, public_id: UUID, token: str, limits: SessionLimits
) -> bool | None:
    """End one of the user's own live sessions: True if it was ``token``'s own, False if another.

    None if there is no such session: another user's, unknown and already ended look the same."""
    await _set(conn, "app.user_id", str(user_id))
    result = await conn.execute(
        text(
            "UPDATE sessions SET revoked_at = now()"
            " WHERE public_id = :p AND user_id = :u AND revoked_at IS NULL"
            " AND expires_at > now() AND last_seen_at > now() - :idle AND role_context = ANY(:c)"
            " RETURNING id_hash = :h"
        ),
        {
            "h": token_hash(token),
            "p": public_id,
            "u": user_id,
            "c": list(SIGNED_IN),
            "idle": limits.idle,
        },
    )
    current: bool | None = result.scalar_one_or_none()
    return current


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


async def authenticator_change(
    conn: AsyncConnection, user_id: UUID, signed_in_at: datetime
) -> tuple[datetime | None, bool]:
    """TD-70: when the user's authenticator was last replaced with a one-time link, and whether
    the sign-in that began at ``signed_in_at`` is the first one since. ``find_session`` came first.
    """
    changed: datetime | None = (
        await conn.execute(
            text("SELECT replaced_at FROM totp_secrets WHERE user_id = :u"), {"u": user_id}
        )
    ).scalar_one_or_none()
    if changed is None or signed_in_at < changed:
        return changed, False
    earlier: bool = (
        await conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM sessions WHERE user_id = :u"
                " AND role_context = ANY(:c) AND created_at >= :changed AND created_at < :mine)"
            ),
            {"u": user_id, "c": list(SIGNED_IN), "changed": changed, "mine": signed_in_at},
        )
    ).scalar_one()
    return changed, not earlier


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
