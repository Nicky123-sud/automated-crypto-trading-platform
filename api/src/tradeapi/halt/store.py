"""Database calls for the halt (S4-07a, migration 0013).

Each call is one ``SECURITY DEFINER`` function that re-checks the caller's authority from
``app.user_id`` and ``app.account_id`` (set by ``account_tx`` and ``platform_tx``) and writes
``halt_state``, ``risk_events`` and the audit row in one transaction, the audit row last (TD-06).
``api_app`` has no UPDATE on ``halt_state``; it cannot clear a halt except through
``platform_clear_halt``, which runs as the role that owns the table.

A refusal of authority is SQLSTATE 42501 and becomes 403. The audit chain is locked briefly: a
lock timeout becomes the same 503 as every other audited write.

:func:`every_halt` (TD-64, migration 0042) only reads: every halt, for the platform owner.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth import pii
from tradeapi.auth.audit import AUDIT_BUSY, LOCK_NOT_AVAILABLE
from tradeapi.logging import get_logger
from tradeapi.rbac.roles import FORBIDDEN

__all__ = ["HaltEntry", "account_stop", "every_halt", "platform_clear", "platform_stop"]

log = get_logger("tradeapi.halt")

INSUFFICIENT_PRIVILEGE: Final = "42501"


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
        raise


async def account_stop(conn: AsyncConnection, actor: UUID, account: UUID, reason: str) -> str:
    """The account owner's L2 stop: ``set`` or ``unchanged`` (already at L2 or above)."""
    return await _call(
        conn,
        "SELECT account_emergency_stop(:actor, :account, :reason)",
        {"actor": actor, "account": account, "reason": reason},
    )


async def platform_stop(conn: AsyncConnection, actor: UUID, reason: str) -> str:
    """The platform owner's L2 stop of the platform row: ``set`` or ``unchanged``."""
    return await _call(
        conn,
        "SELECT platform_emergency_stop(:actor, :reason)",
        {"actor": actor, "reason": reason},
    )


async def platform_clear(
    conn: AsyncConnection,
    actor: UUID,
    account: UUID | None,
    incident_report: str,
    reconciliation_run: str,
) -> str:
    """Clear one halt (``None``: the platform's): ``cleared`` or ``not_halted``."""
    return await _call(
        conn,
        "SELECT platform_clear_halt(:actor, :account, :report, :run)",
        {
            "actor": actor,
            "account": account,
            "report": incident_report,
            "run": reconciliation_run,
        },
    )


@dataclass(frozen=True)
class HaltEntry:
    """One halt: the platform's (``account_id`` None) or an account's.

    ``name`` is None for the platform, and for an account whose name does not open. ``halted`` is
    None when the halt row is missing: unknown, never "not halted".
    """

    account_id: UUID | None
    name: str | None
    halted: bool | None
    level: str | None
    reason: str | None
    set_at: datetime | None


async def every_halt(conn: AsyncConnection, actor: UUID, kek: bytes) -> list[HaltEntry]:
    """The platform's halt first, then every account's; the database checks the caller again.

    A name that does not open is left out and logged: during an incident it must not hide the halts.
    """
    try:
        result = await conn.execute(
            text(
                "SELECT account_id, display_name, name_ct, name_nonce, name_key_user, wrapped_dek,"
                " dek_nonce, kek_version, halted, level, reason, set_at FROM platform_halts(:a)"
            ),
            {"a": actor},
        )
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == INSUFFICIENT_PRIVILEGE:
            raise FORBIDDEN from None
        raise
    out = []
    for account, plain, ct, nonce, owner, wrapped, wnonce, version, *halt in result:
        name = None
        if account is not None:
            sealed = None if ct is None else pii.Sealed(bytes(ct), bytes(nonce))
            key = (
                None if wrapped is None else pii.WrappedKey(bytes(wrapped), bytes(wnonce), version)
            )
            try:
                name = pii.account_name(
                    kek, account, plain=plain, sealed=sealed, owner_id=owner, owner_key=key
                )
            except pii.PiiError:
                log.error("account_name_unreadable", account_id=str(account))
        halted, level, reason, set_at = halt
        out.append(HaltEntry(account, name, halted, level, reason, set_at))
    return out
