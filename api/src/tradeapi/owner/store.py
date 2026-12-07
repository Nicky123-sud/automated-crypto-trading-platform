"""Database access for WebAuthn keys and challenges (S2-05, migration 0006).

Every function runs inside the caller's transaction on an ``api_app`` connection after
:func:`as_user` has set ``app.user_id``: row-level security then shows that user's rows only.
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.owner.ceremony import CHALLENGE_BYTES, CHALLENGE_TTL, NewKey

__all__ = [
    "MAX_ACTIVE_KEYS",
    "MAX_OPEN_CHALLENGES",
    "Binding",
    "KeyRow",
    "active_keys",
    "as_user",
    "consume_challenge",
    "create_challenge",
    "insert_key",
    "key_by_id",
    "keys",
    "lock_active_keys",
    "open_challenges",
    "record_use",
    "revoke_key",
]

MAX_ACTIVE_KEYS = 10
MAX_OPEN_CHALLENGES = 10
Purpose = Literal["register", "assert"]


@dataclass(frozen=True)
class KeyRow:
    credential_id: bytes
    public_key: bytes
    sign_count: int
    label: str
    aaguid: UUID | None
    transports: tuple[str, ...]
    backup_eligible: bool
    backup_state: bool
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    revoked_reason: str | None

    @property
    def active(self) -> bool:
        return self.revoked_at is None


@dataclass(frozen=True)
class Binding:
    """What a challenge is bound to; every field must match when it is consumed."""

    user_id: UUID
    session_id_hash: str
    account_id: UUID | None
    purpose: Purpose
    action: str
    payload_hash: bytes


def _row(row: Sequence[Any]) -> KeyRow:
    (cid, pk, count, label, aaguid, transports, eligible, state, created, used, revoked, why) = row
    return KeyRow(
        credential_id=bytes(cid),
        public_key=bytes(pk),
        sign_count=int(count),
        label=str(label),
        aaguid=aaguid,
        transports=tuple(transports or ()),
        backup_eligible=bool(eligible),
        backup_state=bool(state),
        created_at=created,
        last_used_at=used,
        revoked_at=revoked,
        revoked_reason=None if why is None else str(why),
    )


async def as_user(conn: AsyncConnection, user_id: UUID) -> None:
    await conn.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": str(user_id)})


async def keys(conn: AsyncConnection) -> list[KeyRow]:
    """All the user's keys, active first, then by creation time."""
    result = await conn.execute(
        text(
            "SELECT credential_id, public_key, sign_count, label, aaguid, transports,"
            " backup_eligible, backup_state, created_at, last_used_at, revoked_at,"
            " revoked_reason FROM webauthn_credentials"
            " ORDER BY revoked_at IS NOT NULL, created_at, credential_id"
        )
    )
    return [_row(r) for r in result]


async def active_keys(conn: AsyncConnection) -> list[KeyRow]:
    return [k for k in await keys(conn) if k.active]


async def lock_active_keys(conn: AsyncConnection) -> list[KeyRow]:
    """The user's active keys, locked until commit (so two revocations cannot remove the last)."""
    result = await conn.execute(
        text(
            "SELECT credential_id, public_key, sign_count, label, aaguid, transports,"
            " backup_eligible, backup_state, created_at, last_used_at, revoked_at,"
            " revoked_reason FROM webauthn_credentials"
            " WHERE revoked_at IS NULL ORDER BY created_at, credential_id FOR UPDATE"
        )
    )
    return [_row(r) for r in result]


async def key_by_id(conn: AsyncConnection, credential_id: bytes) -> KeyRow | None:
    result = await conn.execute(
        text(
            "SELECT credential_id, public_key, sign_count, label, aaguid, transports,"
            " backup_eligible, backup_state, created_at, last_used_at, revoked_at,"
            " revoked_reason FROM webauthn_credentials"
            " WHERE credential_id = :c"
        ),
        {"c": credential_id},
    )
    row = result.one_or_none()
    return None if row is None else _row(row)


async def insert_key(conn: AsyncConnection, user_id: UUID, label: str, key: NewKey) -> None:
    await conn.execute(
        text(
            "INSERT INTO webauthn_credentials (credential_id, user_id, public_key, sign_count,"
            " label, aaguid, transports, backup_eligible, backup_state)"
            " VALUES (:c, :u, :pk, :n, :l, :g, :t, :be, :bs)"
        ),
        {
            "c": key.credential_id,
            "u": user_id,
            "pk": key.public_key,
            "n": key.sign_count,
            "l": label,
            "g": key.aaguid,
            "t": list(key.transports),
            "be": key.backup_eligible,
            "bs": key.backup_state,
        },
    )


async def record_use(
    conn: AsyncConnection, credential_id: bytes, sign_count: int, backup_state: bool
) -> None:
    await conn.execute(
        text(
            "UPDATE webauthn_credentials SET sign_count = :n, last_used_at = now(),"
            " backup_state = :bs WHERE credential_id = :c AND revoked_at IS NULL"
        ),
        {"n": sign_count, "bs": backup_state, "c": credential_id},
    )


async def revoke_key(
    conn: AsyncConnection, credential_id: bytes, reason: Literal["user", "recovery"]
) -> bool:
    result = await conn.execute(
        text(
            "UPDATE webauthn_credentials SET revoked_at = now(), revoked_reason = :r"
            " WHERE credential_id = :c AND revoked_at IS NULL"
        ),
        {"r": reason, "c": credential_id},
    )
    return result.rowcount == 1


async def open_challenges(conn: AsyncConnection) -> int:
    count: int = (
        await conn.execute(
            text(
                "SELECT count(*) FROM webauthn_challenges"
                " WHERE used_at IS NULL AND expires_at > now()"
            )
        )
    ).scalar_one()
    return count


async def create_challenge(conn: AsyncConnection, binding: Binding) -> tuple[UUID, bytes]:
    """A new single-use challenge (32 random bytes, 120 s); returns its id and bytes."""
    challenge = secrets.token_bytes(CHALLENGE_BYTES)
    challenge_id: UUID = (
        await conn.execute(
            text(
                "INSERT INTO webauthn_challenges (user_id, session_id_hash, account_id, purpose,"
                " action, payload_hash, challenge, expires_at)"
                " VALUES (:u, :s, :a, :p, :act, :h, :ch, now() + make_interval(secs => :ttl))"
                " RETURNING id"
            ),
            {
                "u": binding.user_id,
                "s": binding.session_id_hash,
                "a": binding.account_id,
                "p": binding.purpose,
                "act": binding.action,
                "h": binding.payload_hash,
                "ch": challenge,
                "ttl": int(CHALLENGE_TTL.total_seconds()),
            },
        )
    ).scalar_one()
    return challenge_id, challenge


async def consume_challenge(
    conn: AsyncConnection, challenge_id: UUID, binding: Binding
) -> bytes | None:
    """Mark the challenge used and return its bytes, only if every binding matches, it is
    unexpired and unused. One atomic UPDATE: of two concurrent callers, exactly one wins."""
    result = await conn.execute(
        text(
            "UPDATE webauthn_challenges SET used_at = now()"
            " WHERE id = :id AND used_at IS NULL AND expires_at > now()"
            " AND user_id = :u AND session_id_hash = :s AND account_id IS NOT DISTINCT FROM :a"
            " AND purpose = :p AND action = :act AND payload_hash = :h"
            " RETURNING challenge"
        ),
        {
            "id": challenge_id,
            "u": binding.user_id,
            "s": binding.session_id_hash,
            "a": binding.account_id,
            "p": binding.purpose,
            "act": binding.action,
            "h": binding.payload_hash,
        },
    )
    row = result.one_or_none()
    return None if row is None else bytes(row[0])
