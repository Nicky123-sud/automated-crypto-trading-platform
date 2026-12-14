"""Sealing an account's exchange key under its owner's TD-07 data key (S2-14a, A48).

The API key and the secret are sealed together, as one JSON document, with AES-256-GCM under the
account owner's data key (DEK, ``user_data_keys``, wrapped by ``PII_KEK``). No second master key.
The additional authenticated data binds the ciphertext to the account, the owner and the purpose:
a ciphertext moved to another account or owner row, or opened for another purpose, fails.
Destroying the owner's DEK (erasure) makes every copy unreadable, backups included.

Errors carry no key, nonce, ciphertext or plain text.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from tradeapi.auth.pii import Sealed

__all__ = ["PURPOSE", "ExchangeKey", "KeySealError", "key_hint", "open_key", "seal_key"]

PURPOSE: Final = b"exchange-key"
NONCE_BYTES: Final = 12
HINT_LENGTH: Final = 4


class KeySealError(Exception):
    """The sealed key could not be opened (wrong key, moved or tampered row, erased owner)."""


@dataclass(frozen=True)
class ExchangeKey:
    """An exchange API key and its secret. ``repr`` shows neither."""

    api_key: str
    secret: str

    def __repr__(self) -> str:
        return "ExchangeKey(<redacted>)"

    __str__ = __repr__


def _aad(account_id: UUID, owner_id: UUID, purpose: bytes) -> bytes:
    return b"tradeapi.exchange-key.v1:" + account_id.bytes + owner_id.bytes + b":" + purpose


def key_hint(api_key: str) -> str:
    """The last 4 characters of the API key: the only part ever shown again."""
    return api_key[-HINT_LENGTH:]


def seal_key(dek: bytes, account_id: UUID, owner_id: UUID, key: ExchangeKey) -> Sealed:
    plain = json.dumps({"api_key": key.api_key, "secret": key.secret}, sort_keys=True)
    nonce = secrets.token_bytes(NONCE_BYTES)
    aad = _aad(account_id, owner_id, PURPOSE)
    return Sealed(AESGCM(dek).encrypt(nonce, plain.encode("utf-8"), aad), nonce)


def open_key(
    dek: bytes, account_id: UUID, owner_id: UUID, sealed: Sealed, *, purpose: bytes = PURPOSE
) -> ExchangeKey:
    if len(sealed.nonce) != NONCE_BYTES:
        raise KeySealError
    try:
        raw = AESGCM(dek).decrypt(
            sealed.nonce, sealed.ciphertext, _aad(account_id, owner_id, purpose)
        )
        data = json.loads(raw.decode("utf-8"))
    except (InvalidTag, ValueError, UnicodeDecodeError):
        raise KeySealError from None
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("api_key"), str)
        or not isinstance(data.get("secret"), str)
    ):
        raise KeySealError
    return ExchangeKey(data["api_key"], data["secret"])
