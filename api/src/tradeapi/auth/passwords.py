"""Argon2id password hashing (S2-03).

Parameters: RFC 9106, section 4, the second recommended option ("low memory"): Argon2id, 64 MiB,
3 passes, 4 lanes, 16-byte salt, 32-byte tag. This is above the OWASP Password Storage Cheat Sheet
minimum for Argon2id (19 MiB, 2 passes, 1 lane).

An unknown email still costs one full verification against a fixed dummy hash, so the response time
does not reveal whether an account exists. Rehashing on login is out of scope (``api_app`` cannot
UPDATE ``users``).
"""

from __future__ import annotations

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.profiles import RFC_9106_LOW_MEMORY

__all__ = ["ARGON2_PROFILE", "MAX_PASSWORD_LENGTH", "MIN_PASSWORD_LENGTH", "Passwords"]

ARGON2_PROFILE = RFC_9106_LOW_MEMORY
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024


class Passwords:
    """Hash and verify passwords. ``hasher`` is replaceable for fast tests only."""

    def __init__(self, hasher: PasswordHasher | None = None) -> None:
        self._hasher = hasher or PasswordHasher.from_parameters(ARGON2_PROFILE)
        self._dummy = self._hasher.hash(secrets.token_urlsafe(32))

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, stored: str | None, password: str) -> bool:
        """True only if ``stored`` is a valid hash of ``password``.

        With ``stored`` None (unknown user) the dummy hash is verified instead and the result is
        always False, so both paths do the same work.
        """
        target = self._dummy if stored is None else stored
        ok: bool
        try:
            ok = self._hasher.verify(target, password)
        except (VerificationError, InvalidHashError):
            ok = False
        return ok and stored is not None
