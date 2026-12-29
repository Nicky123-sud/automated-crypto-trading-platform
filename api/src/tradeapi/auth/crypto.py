"""Tokens, keyed hashes and TOTP-secret encryption (S2-03).

- Session and CSRF tokens are 32 random bytes; only the SHA-256 hex of a session token is stored.
- Emails and IP addresses are stored only as HMAC-SHA-256 under ``AUTH_HMAC_KEY``, with a purpose
  label for domain separation. A plain hash of an email could be reversed by guessing.
- TOTP secrets are sealed with AES-256-GCM under ``TOTP_KEK``: a fresh 96-bit nonce per secret, and
  the user id in the associated data, so a ciphertext copied to another user's row fails to open.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

__all__ = [
    "KEY_VERSION",
    "DecryptionError",
    "Sealed",
    "authenticator_token_hash",
    "email_hash",
    "invitation_token_hash",
    "ip_hash",
    "keyed_hash",
    "new_token",
    "normalise_email",
    "open_totp_secret",
    "reset_token_hash",
    "seal_totp_secret",
    "token_hash",
]

KEY_VERSION = 1
NONCE_BYTES = 12
TOKEN_BYTES = 32
_AAD_PREFIX = b"tradeapi.totp.v1:"

Purpose = Literal["email", "ip", "invitation", "device", "password-reset", "authenticator-reset"]


class DecryptionError(Exception):
    """A sealed TOTP secret could not be opened. Carries no key, nonce or ciphertext."""


@dataclass(frozen=True)
class Sealed:
    ciphertext: bytes
    nonce: bytes
    key_version: int


def new_token() -> str:
    """A URL-safe random token (32 bytes of entropy)."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def token_hash(token: str) -> str:
    """The stored form of a session token: SHA-256 hex."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def keyed_hash(key: bytes, purpose: Purpose, value: str) -> str:
    message = purpose.encode("ascii") + b"\x00" + value.encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def normalise_email(email: str) -> str:
    return email.strip().lower()


def email_hash(key: bytes, email: str) -> str:
    return keyed_hash(key, "email", normalise_email(email))


def ip_hash(key: bytes, ip: str) -> str:
    return keyed_hash(key, "ip", ip)


def invitation_token_hash(key: bytes, token: str) -> str:
    """S2-13a: the stored form of an invitation token, an HMAC under ``AUTH_HMAC_KEY``."""
    return keyed_hash(key, "invitation", token)


def reset_token_hash(key: bytes, token: str) -> str:
    """TD-54: the stored form of a password-reset token, an HMAC under ``AUTH_HMAC_KEY``."""
    return keyed_hash(key, "password-reset", token)


def authenticator_token_hash(key: bytes, token: str) -> str:
    """TD-70: the stored form of a lost-authenticator token, an HMAC under ``AUTH_HMAC_KEY``."""
    return keyed_hash(key, "authenticator-reset", token)


def _aad(user_id: UUID) -> bytes:
    return _AAD_PREFIX + user_id.bytes


def seal_totp_secret(kek: bytes, user_id: UUID, secret: str) -> Sealed:
    nonce = secrets.token_bytes(NONCE_BYTES)
    ciphertext = AESGCM(kek).encrypt(nonce, secret.encode("ascii"), _aad(user_id))
    return Sealed(ciphertext=ciphertext, nonce=nonce, key_version=KEY_VERSION)


def open_totp_secret(kek: bytes, user_id: UUID, sealed: Sealed) -> str:
    """Decrypt a TOTP secret, or raise :class:`DecryptionError` (wrong key, user or version)."""
    if sealed.key_version != KEY_VERSION or len(sealed.nonce) != NONCE_BYTES:
        raise DecryptionError
    try:
        plain = AESGCM(kek).decrypt(sealed.nonce, sealed.ciphertext, _aad(user_id))
    except (InvalidTag, ValueError):
        raise DecryptionError from None
    return plain.decode("ascii")
