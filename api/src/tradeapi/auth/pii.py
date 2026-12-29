"""Personal data under per-user data keys (TD-07, A48).

- Each user has one random 256-bit data key (DEK), stored only wrapped with AES-256-GCM under
  ``PII_KEK`` (AAD: a label, the user id and the KEK version) in ``user_data_keys``.
- Personal fields are AES-GCM ciphertexts under the DEK with the user id and the column in the AAD,
  so a ciphertext copied to another row or column fails to open: ``users.email`` and
  ``accounts.display_name`` (sealed under the account owner's DEK, AAD includes the account id).
- Erasure destroys the wrapped DEK. Nothing can open the ciphertexts afterwards, with or without
  ``PII_KEK``; an erased owner's account reads :data:`ERASED_ACCOUNT`.

The AAD layouts match migration 0009, which encrypted the rows that existed before it. Errors carry
no key, nonce, ciphertext or plain text.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

__all__ = [
    "ERASED_ACCOUNT",
    "KEK_VERSION",
    "PiiError",
    "Sealed",
    "WrappedKey",
    "account_name",
    "new_user_keys",
    "open_account_name",
    "open_email",
    "seal_account_name",
    "seal_email",
    "unwrap",
    "wrap",
]

KEK_VERSION: Final = 1
DEK_BYTES: Final = 32
NONCE_BYTES: Final = 12
ERASED_ACCOUNT: Final = "Erased account"


class PiiError(Exception):
    """A data key or a personal field could not be opened (wrong key, tampered row, erased)."""


@dataclass(frozen=True)
class Sealed:
    ciphertext: bytes
    nonce: bytes


@dataclass(frozen=True)
class WrappedKey:
    wrapped: bytes
    nonce: bytes
    kek_version: int


def _dek_aad(user_id: UUID, version: int) -> bytes:
    return b"tradeapi.dek.v1:" + user_id.bytes + version.to_bytes(4, "big")


def _email_aad(user_id: UUID) -> bytes:
    return b"tradeapi.pii.v1:users.email:" + user_id.bytes


def _name_aad(account_id: UUID, owner_id: UUID) -> bytes:
    return b"tradeapi.pii.v1:accounts.display_name:" + account_id.bytes + owner_id.bytes


def _viewer_aad(account_id: UUID, owner_id: UUID) -> bytes:
    return b"tradeapi.pii.v1:viewer_access.email:" + account_id.bytes + owner_id.bytes


def _seal(key: bytes, plain: str, aad: bytes) -> Sealed:
    nonce = secrets.token_bytes(NONCE_BYTES)
    return Sealed(AESGCM(key).encrypt(nonce, plain.encode("utf-8"), aad), nonce)


def _open(key: bytes, sealed: Sealed, aad: bytes) -> str:
    if len(sealed.nonce) != NONCE_BYTES:
        raise PiiError
    try:
        return AESGCM(key).decrypt(sealed.nonce, sealed.ciphertext, aad).decode("utf-8")
    except (InvalidTag, ValueError, UnicodeDecodeError):
        raise PiiError from None


def wrap(kek: bytes, user_id: UUID, dek: bytes) -> WrappedKey:
    nonce = secrets.token_bytes(NONCE_BYTES)
    wrapped = AESGCM(kek).encrypt(nonce, dek, _dek_aad(user_id, KEK_VERSION))
    return WrappedKey(wrapped, nonce, KEK_VERSION)


def unwrap(kek: bytes, user_id: UUID, key: WrappedKey | None) -> bytes:
    """The user's DEK, or :class:`PiiError` (destroyed by erasure, wrong KEK or tampered row)."""
    if key is None or key.kek_version != KEK_VERSION or len(key.nonce) != NONCE_BYTES:
        raise PiiError
    try:
        dek = AESGCM(kek).decrypt(key.nonce, key.wrapped, _dek_aad(user_id, key.kek_version))
    except (InvalidTag, ValueError):
        raise PiiError from None
    if len(dek) != DEK_BYTES:
        raise PiiError
    return dek


def new_user_keys(kek: bytes, user_id: UUID) -> tuple[bytes, WrappedKey]:
    """A fresh DEK for a new user and its wrapped form (the only form that is stored)."""
    dek = secrets.token_bytes(DEK_BYTES)
    return dek, wrap(kek, user_id, dek)


def seal_email(dek: bytes, user_id: UUID, email: str) -> Sealed:
    return _seal(dek, email, _email_aad(user_id))


def open_email(dek: bytes, user_id: UUID, sealed: Sealed) -> str:
    return _open(dek, sealed, _email_aad(user_id))


def seal_viewer_email(dek: bytes, account_id: UUID, owner_id: UUID, email: str) -> Sealed:
    """TD-68: an address the account owner gave access to, under the account owner's own key."""
    return _seal(dek, email, _viewer_aad(account_id, owner_id))


def open_viewer_email(dek: bytes, account_id: UUID, owner_id: UUID, sealed: Sealed) -> str:
    return _open(dek, sealed, _viewer_aad(account_id, owner_id))


def seal_account_name(dek: bytes, account_id: UUID, owner_id: UUID, name: str) -> Sealed:
    return _seal(dek, name, _name_aad(account_id, owner_id))


def open_account_name(dek: bytes, account_id: UUID, owner_id: UUID, sealed: Sealed) -> str:
    return _open(dek, sealed, _name_aad(account_id, owner_id))


def account_name(  # noqa: PLR0913 - one argument per column of the sealed name
    kek: bytes,
    account_id: UUID,
    *,
    plain: str | None,
    sealed: Sealed | None,
    owner_id: UUID | None,
    owner_key: WrappedKey | None,
) -> str:
    """An account's display name for its members.

    A plain name exists only for an account with no owner yet. An erased owner's key is gone
    (``owner_key`` is None): the name reads :data:`ERASED_ACCOUNT`. A key or name that exists but
    does not open is an integrity failure (:class:`PiiError`), never shown as text.
    """
    if plain is not None:
        return plain
    if sealed is None or owner_id is None:
        raise PiiError
    if owner_key is None:
        return ERASED_ACCOUNT
    return open_account_name(unwrap(kek, owner_id, owner_key), account_id, owner_id, sealed)
