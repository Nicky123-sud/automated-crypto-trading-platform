"""Device cookies (TD-03): a browser that completed a full login is not delayed by others' failures.

The cookie (``__Host-device``: HttpOnly, Secure, SameSite=Strict, Path=/) holds an opaque random
value (32 bytes). Only its HMAC under ``AUTH_HMAC_KEY`` (purpose ``device``) is stored, in
``login_devices`` with the user id and an expiry of 30 days. It is set after password **and** TOTP
succeed, never earlier. It authorises nothing: it only changes which failures throttle the
holder (``throttle.decide``). It is revoked with the user's sessions (owner reset, disabling).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth.crypto import keyed_hash, new_token

__all__ = ["DEVICE_COOKIE", "DEVICE_LIFETIME", "device_hash", "is_valid", "issue"]

DEVICE_COOKIE: Final = "__Host-device"
DEVICE_LIFETIME: Final = timedelta(days=30)
MAX_TOKEN_LENGTH: Final = 128


def device_hash(key: bytes, token: str) -> str:
    return keyed_hash(key, "device", token)


async def is_valid(
    conn: AsyncConnection, key: bytes, token: str | None, user_id: UUID
) -> str | None:
    """The device HMAC if ``token`` is a live device of ``user_id``, else None."""
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return None
    hashed = device_hash(key, token)
    valid = (
        await conn.execute(text("SELECT auth_device_valid(:h, :u)"), {"h": hashed, "u": user_id})
    ).scalar_one()
    return hashed if valid else None


async def issue(conn: AsyncConnection, key: bytes, user_id: UUID, now: datetime) -> str:
    """Store a new device for ``user_id`` (``app.user_id`` must be set) and return its token."""
    token = new_token()
    await conn.execute(
        text("INSERT INTO login_devices (token_hash, user_id, expires_at) VALUES (:h, :u, :x)"),
        {"h": device_hash(key, token), "u": user_id, "x": now + DEVICE_LIFETIME},
    )
    return token
