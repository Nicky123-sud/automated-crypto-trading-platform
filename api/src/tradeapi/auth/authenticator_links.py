"""The one-time link for a lost authenticator, as the database sees it (TD-70, migration 0046).

``api_app`` has no right on the table; every call names the link by the HMAC of its token and the
email by its HMAC, and the database checks both again each time.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth.crypto import Sealed

__all__ = [
    "Link",
    "failed",
    "pending",
    "prepare",
    "replace",
    "set_challenge",
    "take_challenge",
    "user",
]


@dataclass(frozen=True)
class Link:
    token_hash: str
    email_hash: str

    @property
    def params(self) -> dict[str, object]:
        return {"t": self.token_hash, "e": self.email_hash}


async def user(conn: AsyncConnection, link: Link) -> tuple[str, UUID | None]:
    """ok, unknown, expired, email_mismatch or not_allowed (audit only); the user only when ok."""
    row = (
        await conn.execute(
            text("SELECT result, user_id FROM auth_authenticator_reset_user(:t, :e)"), link.params
        )
    ).one()
    return str(row[0]), row[1]


async def failed(conn: AsyncConnection, link: Link) -> bool:
    """Count a wrong try against the link, if it exists; True if that ended it."""
    ended: bool = (
        await conn.execute(
            text("SELECT auth_authenticator_reset_failed(:t)"), {"t": link.token_hash}
        )
    ).scalar_one()
    return ended


async def set_challenge(conn: AsyncConnection, link: Link, challenge: bytes) -> bool:
    """The one open challenge of this link, for two minutes."""
    stored: bool = (
        await conn.execute(
            text("SELECT auth_authenticator_reset_set_challenge(:t, :e, :c)"),
            {**link.params, "c": challenge},
        )
    ).scalar_one()
    return stored


async def take_challenge(conn: AsyncConnection, link: Link) -> bytes | None:
    """The open challenge, once."""
    challenge = (
        await conn.execute(
            text("SELECT auth_authenticator_reset_take_challenge(:t, :e)"), link.params
        )
    ).scalar_one()
    return None if challenge is None else bytes(challenge)


async def prepare(
    conn: AsyncConnection, link: Link, sealed: Sealed, proved_by: bytes | None
) -> bool:
    """Keep the new secret with the link. False if the login has a key that did not prove this."""
    stored: bool = (
        await conn.execute(
            text("SELECT auth_authenticator_reset_prepare(:t, :e, :c, :n, :v, :k)"),
            {
                **link.params,
                "c": sealed.ciphertext,
                "n": sealed.nonce,
                "v": sealed.key_version,
                "k": proved_by,
            },
        )
    ).scalar_one()
    return stored


async def pending(conn: AsyncConnection, link: Link) -> Sealed | None:
    row = (
        await conn.execute(
            text(
                "SELECT ciphertext, nonce, key_version"
                " FROM auth_authenticator_reset_pending(:t, :e)"
            ),
            link.params,
        )
    ).one_or_none()
    return None if row is None else Sealed(bytes(row[0]), bytes(row[1]), int(row[2]))


async def replace(conn: AsyncConnection, link: Link, used_step: int) -> int | None:
    """Put the new secret in place; every session, remembered device and the link end.

    Returns how many signed-in sessions ended, or None if the link is not good any more."""
    ended: int | None = (
        await conn.execute(
            text("SELECT auth_replace_authenticator(:t, :e, :s)"), {**link.params, "s": used_step}
        )
    ).scalar_one()
    return ended
