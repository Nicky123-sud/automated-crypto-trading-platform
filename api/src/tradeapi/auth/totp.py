"""TOTP (RFC 6238) with replay protection (S2-03).

SHA-1, 6 digits, 30-second steps, accepted within one step either side of the server clock. A code
is accepted only for a time step later than the last accepted one, so it can never be used twice.
"""

from __future__ import annotations

import hashlib
import hmac
import re

import pyotp

__all__ = ["DIGITS", "INTERVAL", "WINDOW", "matching_step", "new_secret", "provisioning_uri"]

DIGITS = 6
INTERVAL = 30
WINDOW = 1
ISSUER = "Trading platform"
CODE = re.compile(r"[0-9]{6}")


def _totp(secret: str) -> pyotp.TOTP:
    return pyotp.TOTP(secret, digits=DIGITS, digest=hashlib.sha1, interval=INTERVAL)


def new_secret() -> str:
    """A random base32 secret (160 bits, the RFC 4226 recommended length)."""
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    return _totp(secret).provisioning_uri(name=email, issuer_name=ISSUER)


def code_at(secret: str, step: int) -> str:
    return _totp(secret).generate_otp(step)


def matching_step(secret: str, code: str, now: float, last_used_step: int | None) -> int | None:
    """The time step ``code`` belongs to, if it is within the window and after ``last_used_step``.

    Every candidate step is compared (constant time), whatever matches first.
    """
    if not CODE.fullmatch(code):
        return None
    current = int(now) // INTERVAL
    matched: int | None = None
    for step in range(current - WINDOW, current + WINDOW + 1):
        if hmac.compare_digest(code_at(secret, step), code) and (
            last_used_step is None or step > last_used_step
        ):
            matched = step
    return matched
