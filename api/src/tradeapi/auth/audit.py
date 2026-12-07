"""Auth audit events, written only through the database function ``record_auth_event`` (S2-03).

``api_app`` has no INSERT on ``audit_log``. The function writes a platform row (no account) for
``auth.*`` actions only. ``details`` never holds a password, code, token, raw email or raw IP.
"""

from __future__ import annotations

import json
from typing import Final, Literal, get_args
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.logging import get_logger

__all__ = ["ACTIONS", "Action", "record"]

Action = Literal[
    "auth.login.failure",
    "auth.login.locked",
    "auth.login.password_ok",
    "auth.totp.failure",
    "auth.login.success",
    "auth.account.switch",
    "auth.context.switch",
    "auth.logout",
    "auth.bootstrap",
    # S2-05: hardware keys and step-up
    "auth.webauthn.registered",
    "auth.webauthn.registration_failed",
    "auth.webauthn.revoked",
    "auth.webauthn.recovery_reset",
    "auth.webauthn.sign_count_regression",
    "auth.stepup.ok",
    "auth.stepup.failed",
]
ACTIONS: Final = frozenset(get_args(Action))

Detail = str | int | bool | None

log = get_logger("tradeapi.auth.audit")


async def record(
    conn: AsyncConnection, action: Action, user_id: UUID | None, **details: Detail
) -> None:
    await conn.execute(
        text("SELECT record_auth_event(:u, :a, CAST(:d AS jsonb))"),
        {"u": user_id, "a": action, "d": json.dumps(details, sort_keys=True)},
    )
    log.info("auth_event", action=action, user_id=str(user_id) if user_id else None, **details)
