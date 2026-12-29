"""Auth audit events, written only through the database function ``record_auth_event`` (S2-03).

``api_app`` has no INSERT on ``audit_log``. The function writes a platform row (no account) for
``auth.*`` actions only. ``details`` never holds a password, code, token, raw email or raw IP.
"""

from __future__ import annotations

import json
from http import HTTPStatus
from typing import Final, Literal, get_args
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.errors import ApiError
from tradeapi.logging import get_logger

__all__ = ["ACTIONS", "AUDIT_BUSY", "AUDIT_LOCK_TIMEOUT", "Action", "record"]

Action = Literal[
    "auth.login.failure",
    "auth.login.locked",  # S2-03 lockout, removed by TD-03; kept for existing rows
    "auth.login.throttled",  # TD-03: a delay applied (scope, retry_after); hashes only
    "auth.login.password_ok",
    "auth.totp.failure",
    "auth.login.success",
    "auth.account.switch",
    "auth.context.switch",
    "auth.logout",
    "auth.session.ended",  # TD-32: the user ended one of their own sessions from the list
    "auth.password.changed",  # TD-31: by the signed-in user; every other session ended
    "auth.password.change_failed",
    # A82: a new password was refused as leaked (stage only). Never which password.
    "auth.password.leaked_refused",
    "auth.password.reset",  # TD-54, S6-18: with a one-time link; every session ended
    "auth.password.reset_refused",  # reason only; no user unless the link and email were right
    # S6-18: a link asked for by email (result only), and every email (kind only, no address)
    "auth.password.reset_requested",
    "auth.email.sent",
    "auth.email.failed",
    # TD-70: a one-time link for a lost authenticator
    "auth.authenticator.reset",
    "auth.authenticator.reset_started",
    "auth.authenticator.reset_refused",
    "auth.bootstrap",
    # S2-05: hardware keys and step-up
    "auth.webauthn.registered",
    "auth.webauthn.registration_failed",
    "auth.webauthn.revoked",
    "auth.webauthn.recovery_reset",
    "auth.webauthn.sign_count_regression",
    "auth.stepup.ok",
    "auth.stepup.failed",
    # S2-13a: invitation acceptance (the new user is the actor; refusals have none)
    "auth.invitation.accepted",
    "auth.invitation.refused",
]
ACTIONS: Final = frozenset(get_args(Action))

Detail = str | int | bool | None

log = get_logger("tradeapi.auth.audit")

AUDIT_LOCK_TIMEOUT: Final = "2s"
LOCK_NOT_AVAILABLE: Final = "55P03"
AUDIT_BUSY: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE,
    "audit_busy",
    "Busy; try again in a moment",
    headers={"Retry-After": "1"},
)


async def record(
    conn: AsyncConnection, action: Action, user_id: UUID | None, **details: Detail
) -> None:
    """Write one auth audit row. Call it as the **last** statement of the transaction (TD-06).

    The hash-chain trigger (0005) locks the chain head until commit. ``lock_timeout`` stops a
    slow writer from blocking this one for more than 2 s: the insert then fails with
    SQLSTATE 55P03, the transaction rolls back (nothing half-done), and the request gets 503
    with ``Retry-After: 1``. Audit rows are never skipped.
    """
    try:
        await conn.execute(text("SET LOCAL lock_timeout = '2s'"))  # AUDIT_LOCK_TIMEOUT
        await conn.execute(
            text("SELECT record_auth_event(:u, :a, CAST(:d AS jsonb))"),
            {"u": user_id, "a": action, "d": json.dumps(details, sort_keys=True)},
        )
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != LOCK_NOT_AVAILABLE:
            raise
        log.warning("audit_lock_timeout", action=action)
        raise AUDIT_BUSY from None
    log.info("auth_event", action=action, user_id=str(user_id) if user_id else None, **details)
