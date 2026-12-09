"""The only way to read an account's exchange key in clear: for the execution client (Phase 4).

**No route imports this module** (``test_no_route_reaches_decrypt_for_execution`` walks the import
graph of every ``tradeapi.*.routes`` module). The caller must already be inside an account-scoped
transaction (``app.account_id`` set to ``account_id``, as ``tradeapi.db.account_tx`` does): the
database function refuses any other account, and row-level security scopes the table.

A key that exists but does not open (tampered row, moved ciphertext, wrong ``PII_KEK``) halts the
account (L2, persistent) and writes ``account.exchange_key.integrity_failed`` before raising a
fixed error. A destroyed data key (erased owner) reads as no key. Nothing here logs key material.
"""

from __future__ import annotations

from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth import pii
from tradeapi.keys.seal import ExchangeKey, KeySealError, open_key
from tradeapi.logging import get_logger

__all__ = ["KeyIntegrityError", "NoExchangeKeyError", "decrypt_for_execution"]

log = get_logger("tradeapi.keys.execution")
INTEGRITY_EVENT: Final = "exchange_key_integrity_error"


class NoExchangeKeyError(Exception):
    """The account has no usable exchange key (none stored, or its owner was erased)."""


class KeyIntegrityError(Exception):
    """The stored key failed to open; the account has been halted."""


async def decrypt_for_execution(conn: AsyncConnection, account_id: UUID, kek: bytes) -> ExchangeKey:
    row = (
        await conn.execute(
            text(
                "SELECT owner_user_id, sealed, nonce, wrapped_dek, dek_nonce, kek_version"
                " FROM account_sealed_exchange_key(:acc)"
            ),
            {"acc": account_id},
        )
    ).one_or_none()
    if row is None:
        raise NoExchangeKeyError
    owner_id, ciphertext, nonce, wrapped, dek_nonce, kek_version = row
    if wrapped is None or dek_nonce is None or kek_version is None:
        raise NoExchangeKeyError  # the owner's data key was destroyed: crypto-shredded
    try:
        dek = pii.unwrap(
            kek, owner_id, pii.WrappedKey(bytes(wrapped), bytes(dek_nonce), int(kek_version))
        )
        return open_key(dek, account_id, owner_id, pii.Sealed(bytes(ciphertext), bytes(nonce)))
    except (pii.PiiError, KeySealError):
        log.error(INTEGRITY_EVENT, account_id=str(account_id))
        await _halt(conn, account_id)
        raise KeyIntegrityError from None


async def _halt(conn: AsyncConnection, account_id: UUID) -> None:
    """Halt and audit in a transaction of its own, so the caller's rollback cannot undo it."""
    async with conn.engine.begin() as own:
        await own.execute(
            text("SELECT set_config('app.account_id', :acc, true)"), {"acc": str(account_id)}
        )
        await own.execute(text("SELECT exchange_key_integrity_halt(:acc)"), {"acc": account_id})
