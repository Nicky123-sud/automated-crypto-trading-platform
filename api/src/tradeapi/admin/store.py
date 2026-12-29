"""Database calls for invitations and user administration (S2-13a, migration 0008).

Every write is one ``SECURITY DEFINER`` function (decision 1); ``api_app`` has no INSERT, UPDATE
or DELETE on ``users``, ``accounts``, ``account_memberships``, ``invitations`` or ``sessions`` for
these.
The functions re-check the caller's authority from ``app.user_id`` and ``app.account_id`` (set by
``platform_tx`` and ``account_tx``) and refuse with SQLSTATE 42501, so a handler bug cannot act for
someone else.

Nothing here logs: callers audit with :func:`record_admin` (``admin.*``, ``account.*``) or
``auth.audit.record`` (``auth.invitation.*``) as the last statement of the transaction (TD-06).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth import pii
from tradeapi.auth.audit import AUDIT_BUSY, LOCK_NOT_AVAILABLE
from tradeapi.auth.crypto import Sealed
from tradeapi.logging import get_logger

__all__ = [
    "AcceptResult",
    "AccountListRow",
    "AdminAction",
    "Erasure",
    "Invitation",
    "NewUser",
    "OpenInvitation",
    "UserListRow",
    "ViewerRow",
    "accept_invitation",
    "create_authenticator_reset",
    "create_invitation",
    "create_password_reset",
    "end_viewer",
    "erase_user",
    "grant_viewer",
    "invitation_account_name",
    "list_accounts",
    "list_invitations",
    "list_users",
    "list_viewers",
    "purge_invitation_names",
    "record_admin",
    "set_account_status",
    "set_user_disabled",
    "withdraw_invitation",
]

log = get_logger("tradeapi.admin")

AdminAction = Literal[
    "admin.invitation.created",
    "admin.invitation.withdrawn",  # S2-25: details carry the invitation id and the result
    "admin.machine_alert.acknowledged",  # S2-26: details carry the kind only
    "admin.user.disabled",
    "admin.user.enabled",
    "admin.user.password_reset_link",  # TD-54: details carry the user id and expiry only
    "admin.user.authenticator_reset_link",  # TD-70: the same
    "admin.account.disabled",
    "admin.account.enabled",
    "account.viewer.granted",
    "account.viewer.revoked",
    "admin.user.erased",  # TD-07: details carry the erasure_ref only
    # S2-14a: exchange keys (details never carry key material)
    "account.exchange_key.stored",
    "account.exchange_key.refused",
    "account.exchange_key.deleted",
    "account.exchange_key.limited",
    # S3-09a: strategy configurations (details carry ids, hashes and results only)
    "account.strategy_config.proposed",
    "account.strategy_config.approved",
    "account.strategy_config.cancelled",
    "account.strategy_config.withdrawn",
    "account.strategy_config.superseded",
    "account.strategy_config.refused",
    "account.risk_limits.refused",
    "admin.halt.clear_refused",  # S4-07a: a clear without a valid incident report
    "admin.capital.refused",  # S4-03: starting capital already set, or a bad ratchet value
]
Detail = str | int | bool | None


@dataclass(frozen=True)
class Invitation:
    id: UUID
    expires_at: datetime


@dataclass(frozen=True)
class OpenInvitation:
    """Not used, withdrawn or run out. The invited address is not stored, only a keyed hash."""

    id: UUID
    account_name: str | None
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class AcceptResult:
    # ok | unknown | used | expired | not_owner_invitation | email_mismatch | email_taken
    result: str
    user_id: UUID | None
    account_id: UUID | None
    invitation_id: UUID | None


@dataclass(frozen=True)
class UserListRow:
    id: UUID
    email: str | None  # None once erased
    platform_role: str
    disabled: bool
    erased: bool
    created_at: datetime


@dataclass(frozen=True)
class AccountListRow:
    """One account for the platform owner (S2-24): no balance, order, position or key."""

    id: UUID
    name: str | None  # None: it does not open
    owner_email: str | None  # None: the owner was erased, or it does not open
    status: str
    halted: bool | None  # None: the halt row is missing, so the state is unknown
    level: str | None
    created_at: datetime


@dataclass(frozen=True)
class ViewerRow:
    id: UUID
    email: str | None  # None: removed when the person was erased, or never recorded (earlier)
    earlier: bool
    granted_at: datetime


@dataclass(frozen=True)
class NewUser:
    """Everything an acceptance writes for the new user, already sealed (TD-07)."""

    user_id: UUID
    account_id: UUID
    email_hash: str
    email: pii.Sealed
    password_hash: str
    totp: Sealed
    key: pii.WrappedKey
    account_name: pii.Sealed


@dataclass(frozen=True)
class Erasure:
    result: str  # ok | repeated | not_found | self | last_owner | key_reused
    erasure_ref: UUID | None
    erased_at: datetime | None


async def create_invitation(
    conn: AsyncConnection, actor: UUID, email_hash: str, token_hash: str, display_name: str
) -> Invitation:
    row = (
        await conn.execute(
            text(
                "SELECT invitation_id, expires_at"
                " FROM platform_create_invitation(:actor, :e, :t, :n)"
            ),
            {"actor": actor, "e": email_hash, "t": token_hash, "n": display_name},
        )
    ).one()
    return Invitation(row[0], row[1])


async def list_invitations(conn: AsyncConnection, actor: UUID) -> list[OpenInvitation]:
    result = await conn.execute(
        text("SELECT id, account_name, created_at, expires_at FROM platform_invitations(:a)"),
        {"a": actor},
    )
    return [OpenInvitation(*row) for row in result]


async def withdraw_invitation(conn: AsyncConnection, actor: UUID, invitation: UUID) -> str:
    """ok | unchanged (withdrawn before, or run out) | used | not_found."""
    result = await conn.execute(
        text("SELECT platform_withdraw_invitation(:a, :i)"), {"a": actor, "i": invitation}
    )
    return str(result.scalar_one())


async def invitation_account_name(conn: AsyncConnection, token_hash: str) -> str | None:
    """The pending account name of an open invitation, or None (the caller holds the token)."""
    result = await conn.execute(text("SELECT invitation_account_name(:t)"), {"t": token_hash})
    name: str | None = result.scalar_one()
    return name


async def accept_invitation(conn: AsyncConnection, token_hash: str, new: NewUser) -> AcceptResult:
    row = (
        await conn.execute(
            text(
                "SELECT result, user_id, account_id, invitation_id FROM accept_invitation("
                ":t, :eh, :ec, :en, :p, :u, :a, :tc, :tn, :tv, :w, :wn, :kv, :nc, :nn)"
            ),
            {
                "t": token_hash,
                "eh": new.email_hash,
                "ec": new.email.ciphertext,
                "en": new.email.nonce,
                "p": new.password_hash,
                "u": new.user_id,
                "a": new.account_id,
                "tc": new.totp.ciphertext,
                "tn": new.totp.nonce,
                "tv": new.totp.key_version,
                "w": new.key.wrapped,
                "wn": new.key.nonce,
                "kv": new.key.kek_version,
                "nc": new.account_name.ciphertext,
                "nn": new.account_name.nonce,
            },
        )
    ).one()
    return AcceptResult(str(row[0]), row[1], row[2], row[3])


async def purge_invitation_names(conn: AsyncConnection) -> int:
    """Clear the pending account name of used or expired invitations (never kept past 72 h)."""
    cleared: int = (await conn.execute(text("SELECT purge_invitation_names()"))).scalar_one()
    return cleared


async def set_user_disabled(
    conn: AsyncConnection, actor: UUID, target: UUID, *, disable: bool
) -> tuple[str, int]:
    row = (
        await conn.execute(
            text("SELECT result, sessions_revoked FROM platform_set_user_disabled(:a, :t, :d)"),
            {"a": actor, "t": target, "d": disable},
        )
    ).one()
    return str(row[0]), int(row[1])


async def create_password_reset(
    conn: AsyncConnection, actor: UUID, target: UUID, token_hash: str
) -> tuple[str, datetime | None]:
    """TD-54: the result, and the expiry of the new link when there is one."""
    row = (
        await conn.execute(
            text("SELECT result, expires_at FROM platform_create_password_reset(:a, :u, :t)"),
            {"a": actor, "u": target, "t": token_hash},
        )
    ).one()
    return str(row[0]), row[1]


async def create_authenticator_reset(
    conn: AsyncConnection, actor: UUID, target: UUID, token_hash: str
) -> tuple[str, datetime | None]:
    """TD-70: the result, and the expiry of the new link when there is one."""
    row = (
        await conn.execute(
            text("SELECT result, expires_at FROM platform_create_authenticator_reset(:a, :u, :t)"),
            {"a": actor, "u": target, "t": token_hash},
        )
    ).one()
    return str(row[0]), row[1]


async def set_account_status(
    conn: AsyncConnection, actor: UUID, target: UUID, status: Literal["active", "disabled"]
) -> str:
    result = await conn.execute(
        text("SELECT platform_set_account_status(:a, :t, :s)"),
        {"a": actor, "t": target, "s": status},
    )
    return str(result.scalar_one())


async def _own_key(conn: AsyncConnection, actor: UUID, kek: bytes) -> bytes:
    """The signed-in account owner's data key. Raises :class:`pii.PiiError` without one."""
    row = (
        await conn.execute(
            text("SELECT wrapped_dek, dek_nonce, kek_version FROM auth_user_pii(:u)"), {"u": actor}
        )
    ).one_or_none()
    key = (
        None
        if row is None or row[0] is None
        else pii.WrappedKey(bytes(row[0]), bytes(row[1]), int(row[2]))
    )
    return pii.unwrap(kek, actor, key)


async def grant_viewer(  # noqa: PLR0913 - the address in both of its stored forms
    conn: AsyncConnection, actor: UUID, account: UUID, *, email: str, email_hash: str, kek: bytes
) -> tuple[str, UUID | None]:
    """Give access and keep the address on the account owner's list (TD-68). The result says
    whether the address has a login: for the audit row only."""
    dek = await _own_key(conn, actor, kek)
    sealed = pii.seal_viewer_email(dek, account, actor, email)
    row = (
        await conn.execute(
            text("SELECT result, viewer_id FROM account_viewer_grant(:a, :acc, :h, :c, :n)"),
            {
                "a": actor,
                "acc": account,
                "h": email_hash,
                "c": sealed.ciphertext,
                "n": sealed.nonce,
            },
        )
    ).one()
    return str(row[0]), row[1]


async def end_viewer(
    conn: AsyncConnection, actor: UUID, account: UUID, entry: UUID | None, email_hash: str | None
) -> tuple[str, UUID | None]:
    """End the access behind one line of the list, or behind an address."""
    row = (
        await conn.execute(
            text("SELECT result, viewer_id FROM account_viewer_end(:a, :acc, :e, :h)"),
            {"a": actor, "acc": account, "e": entry, "h": email_hash},
        )
    ).one()
    return str(row[0]), row[1]


async def list_viewers(
    conn: AsyncConnection, actor: UUID, account: UUID, kek: bytes
) -> list[ViewerRow]:
    """The account owner's own list, newest first. Raises :class:`pii.PiiError` for an address
    that exists but does not open."""
    dek = await _own_key(conn, actor, kek)
    rows = await conn.execute(
        text(
            "SELECT id, email_ct, email_nonce, earlier, granted_at FROM account_viewers(:a, :acc)"
        ),
        {"a": actor, "acc": account},
    )
    return [
        ViewerRow(
            entry,
            None
            if ct is None
            else pii.open_viewer_email(dek, account, actor, pii.Sealed(bytes(ct), bytes(nonce))),
            bool(earlier),
            granted,
        )
        for entry, ct, nonce, earlier, granted in rows
    ]


async def list_users(conn: AsyncConnection, actor: UUID, kek: bytes) -> list[UserListRow]:
    """Every user, with each email opened under that user's data key (None once erased).

    Raises :class:`pii.PiiError` for a key or email that exists but does not open.
    """
    result = await conn.execute(
        text(
            "SELECT id, email_ct, email_nonce, wrapped_dek, dek_nonce, kek_version,"
            " platform_role, disabled, erased, created_at FROM platform_users(:a)"
        ),
        {"a": actor},
    )
    rows = []
    for user_id, ct, nonce, wrapped, wnonce, version, role, disabled, erased, created in result:
        email = None
        if not erased:
            key = (
                None if wrapped is None else pii.WrappedKey(bytes(wrapped), bytes(wnonce), version)
            )
            dek = pii.unwrap(kek, user_id, key)
            email = pii.open_email(dek, user_id, pii.Sealed(bytes(ct), bytes(nonce)))
        rows.append(UserListRow(user_id, email, str(role), bool(disabled), bool(erased), created))
    return rows


async def list_accounts(conn: AsyncConnection, actor: UUID, kek: bytes) -> list[AccountListRow]:
    """Every account, oldest first; the database checks the caller again.

    A name or an email that does not open is left out and logged: it must not hide the accounts.
    """
    result = await conn.execute(
        text(
            "SELECT account_id, status, created_at, display_name, name_ct, name_nonce,"
            " name_key_user, owner_id, email_ct, email_nonce, wrapped_dek, dek_nonce, kek_version,"
            " halted, level FROM platform_accounts(:a)"
        ),
        {"a": actor},
    )
    rows = []
    for r in result:
        key = (
            None
            if r.wrapped_dek is None
            else pii.WrappedKey(bytes(r.wrapped_dek), bytes(r.dek_nonce), r.kek_version)
        )
        name = email = None
        try:
            name = pii.account_name(
                kek,
                r.account_id,
                plain=r.display_name,
                sealed=None
                if r.name_ct is None
                else pii.Sealed(bytes(r.name_ct), bytes(r.name_nonce)),
                owner_id=r.name_key_user,
                owner_key=key,
            )
        except pii.PiiError:
            log.error("account_name_unreadable", account_id=str(r.account_id))
        if r.email_ct is not None and key is not None:
            try:
                dek = pii.unwrap(kek, r.owner_id, key)
                sealed = pii.Sealed(bytes(r.email_ct), bytes(r.email_nonce))
                email = pii.open_email(dek, r.owner_id, sealed)
            except pii.PiiError:
                log.error("account_owner_email_unreadable", account_id=str(r.account_id))
        rows.append(
            AccountListRow(r.account_id, name, email, r.status, r.halted, r.level, r.created_at)
        )
    return rows


async def erase_user(
    conn: AsyncConnection, actor: UUID, target: UUID, idempotency_key: UUID
) -> Erasure:
    row = (
        await conn.execute(
            text("SELECT result, erasure_ref, erased_at FROM platform_erase_user(:a, :t, :k)"),
            {"a": actor, "t": target, "k": idempotency_key},
        )
    ).one()
    return Erasure(str(row[0]), row[1], row[2])


async def record_admin(
    conn: AsyncConnection,
    action: AdminAction,
    actor: UUID,
    account: UUID | None,
    **details: Detail,
) -> None:
    """Write one ``admin.*`` or ``account.*`` audit row, as the **last** statement (TD-06).

    Same lock handling as ``auth.audit.record``: a 2 s ``lock_timeout`` on the chain head, then 503
    with ``Retry-After: 1``; the transaction rolls back and nothing is half-done.
    """
    try:
        await conn.execute(text("SET LOCAL lock_timeout = '2s'"))
        await conn.execute(
            text("SELECT record_admin_event(:u, :acc, :a, CAST(:d AS jsonb))"),
            {
                "u": actor,
                "acc": account,
                "a": action,
                "d": json.dumps(details, sort_keys=True),
            },
        )
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != LOCK_NOT_AVAILABLE:
            raise
        log.warning("audit_lock_timeout", action=action)
        raise AUDIT_BUSY from None
    log.info(
        "admin_event",
        action=action,
        user_id=str(actor),
        account_id=str(account) if account else None,
        **details,
    )
