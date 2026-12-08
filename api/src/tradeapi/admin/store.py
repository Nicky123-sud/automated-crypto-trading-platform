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

from tradeapi.auth.audit import AUDIT_BUSY, LOCK_NOT_AVAILABLE
from tradeapi.auth.crypto import Sealed
from tradeapi.logging import get_logger

__all__ = [
    "AcceptResult",
    "AdminAction",
    "Invitation",
    "UserListRow",
    "accept_invitation",
    "create_invitation",
    "list_users",
    "record_admin",
    "set_account_status",
    "set_user_disabled",
    "set_viewer",
]

log = get_logger("tradeapi.admin")

AdminAction = Literal[
    "admin.invitation.created",
    "admin.user.disabled",
    "admin.user.enabled",
    "admin.account.disabled",
    "admin.account.enabled",
    "account.viewer.granted",
    "account.viewer.revoked",
]
Detail = str | int | bool | None


@dataclass(frozen=True)
class Invitation:
    id: UUID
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
    email: str
    platform_role: str
    disabled: bool
    created_at: datetime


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


async def accept_invitation(  # noqa: PLR0913 - one argument per column the function writes
    conn: AsyncConnection,
    *,
    token_hash: str,
    email_hash: str,
    email: str,
    password_hash: str,
    user_id: UUID,
    sealed: Sealed,
) -> AcceptResult:
    row = (
        await conn.execute(
            text(
                "SELECT result, user_id, account_id, invitation_id"
                " FROM accept_invitation(:t, :eh, :e, :p, :u, :c, :n, :v)"
            ),
            {
                "t": token_hash,
                "eh": email_hash,
                "e": email,
                "p": password_hash,
                "u": user_id,
                "c": sealed.ciphertext,
                "n": sealed.nonce,
                "v": sealed.key_version,
            },
        )
    ).one()
    return AcceptResult(str(row[0]), row[1], row[2], row[3])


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


async def set_account_status(
    conn: AsyncConnection, actor: UUID, target: UUID, status: Literal["active", "disabled"]
) -> str:
    result = await conn.execute(
        text("SELECT platform_set_account_status(:a, :t, :s)"),
        {"a": actor, "t": target, "s": status},
    )
    return str(result.scalar_one())


async def set_viewer(
    conn: AsyncConnection, actor: UUID, account: UUID, email: str, *, grant: bool
) -> tuple[str, UUID | None]:
    row = (
        await conn.execute(
            text("SELECT result, viewer_id FROM account_set_viewer(:a, :acc, :e, :g)"),
            {"a": actor, "acc": account, "e": email, "g": grant},
        )
    ).one()
    return str(row[0]), row[1]


async def list_users(conn: AsyncConnection, actor: UUID) -> list[UserListRow]:
    result = await conn.execute(
        text("SELECT id, email, platform_role, disabled, created_at FROM platform_users(:a)"),
        {"a": actor},
    )
    return [UserListRow(r[0], str(r[1]), str(r[2]), bool(r[3]), r[4]) for r in result]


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
