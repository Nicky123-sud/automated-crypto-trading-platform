"""Database calls for exchange keys (S2-14a). Only the migration-0010 functions; no table access."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth.pii import Sealed, WrappedKey

__all__ = [
    "KeyStatus",
    "OwnerKey",
    "delete_key",
    "key_status",
    "note_submission",
    "owner_data_key",
    "put_key",
]


@dataclass(frozen=True)
class KeyStatus:
    venue: str
    key_hint: str
    permissions: Mapping[str, object]
    checked_at: datetime
    readable: bool  # False once the owner's data key is destroyed (erasure)


@dataclass(frozen=True)
class OwnerKey:
    owner_id: UUID
    wrapped: WrappedKey | None


async def note_submission(conn: AsyncConnection, actor: UUID, account: UUID) -> int:
    """Record one submission attempt; the account's attempts in the last hour, this one included."""
    result = await conn.execute(
        text("SELECT account_note_key_submission(:a, :acc)"), {"a": actor, "acc": account}
    )
    return int(result.scalar_one())


async def owner_data_key(conn: AsyncConnection, actor: UUID) -> WrappedKey | None:
    """The signed-in account owner's own wrapped data key (TD-07), or None if destroyed."""
    row = (
        await conn.execute(
            text("SELECT wrapped_dek, dek_nonce, kek_version FROM auth_user_pii(:u)"), {"u": actor}
        )
    ).one_or_none()
    if row is None or row[0] is None or row[1] is None or row[2] is None:
        return None
    return WrappedKey(bytes(row[0]), bytes(row[1]), int(row[2]))


async def put_key(  # noqa: PLR0913 - one argument per stored column
    conn: AsyncConnection,
    actor: UUID,
    account: UUID,
    *,
    key_hint: str,
    sealed: Sealed,
    permissions: Mapping[str, object],
    checked_at: datetime,
) -> str:
    result = await conn.execute(
        text(
            "SELECT account_put_exchange_key(:a, :acc, :hint, :ct, :nonce,"
            " CAST(:perms AS jsonb), :at)"
        ),
        {
            "a": actor,
            "acc": account,
            "hint": key_hint,
            "ct": sealed.ciphertext,
            "nonce": sealed.nonce,
            "perms": json.dumps(dict(permissions), sort_keys=True),
            "at": checked_at,
        },
    )
    return str(result.scalar_one())


async def key_status(conn: AsyncConnection, actor: UUID, account: UUID) -> KeyStatus | None:
    row = (
        await conn.execute(
            text(
                "SELECT venue, key_hint, permissions, checked_at, readable"
                " FROM account_exchange_key_status(:a, :acc)"
            ),
            {"a": actor, "acc": account},
        )
    ).one_or_none()
    if row is None:
        return None
    return KeyStatus(str(row[0]), str(row[1]), dict(row[2]), row[3], bool(row[4]))


async def delete_key(conn: AsyncConnection, actor: UUID, account: UUID) -> str:
    result = await conn.execute(
        text("SELECT account_delete_exchange_key(:a, :acc)"), {"a": actor, "acc": account}
    )
    return str(result.scalar_one())
