"""Caller authentication for the risk service (TD-17, #191; A57: before S4-03 can approve).

Every ``POST /v1/approvals`` carries two headers:

- ``X-Risk-Timestamp``: whole seconds since the Unix epoch (UTC), within :data:`MAX_SKEW_SECONDS`
  of the service's clock, in either direction.
- ``X-Risk-Signature``: lower-case hex ``HMAC-SHA-256(RISK_SERVICE_KEY, message)``, where
  ``message`` is ``METHOD \\n PATH \\n TIMESTAMP \\n`` followed by the exact body bytes.

The key is a per-deployment secret from the environment (``RISK_SERVICE_KEY``, at least
:data:`MIN_KEY_LENGTH` characters); it is never in Git and never logged. A replay inside the window
reaches the first decision through the ``(account_id, request_id)`` uniqueness and is never a new
approval. Comparison is constant-time (:func:`hmac.compare_digest`).

:func:`sign` is what a caller (the engine's risk client, S4-09) uses to produce the headers.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final, Literal

__all__ = [
    "KEY_ENV",
    "MAX_SKEW_SECONDS",
    "MIN_KEY_LENGTH",
    "SIGNATURE_HEADER",
    "TIMESTAMP_HEADER",
    "AuthFailure",
    "Incoming",
    "ServiceKeyError",
    "key_from_env",
    "sign",
    "signed_headers",
    "unix_seconds",
    "verify",
]

KEY_ENV: Final = "RISK_SERVICE_KEY"
MIN_KEY_LENGTH: Final = 32
MAX_SKEW_SECONDS: Final = 30
TIMESTAMP_HEADER: Final = "x-risk-timestamp"
SIGNATURE_HEADER: Final = "x-risk-signature"
_SIGNATURE_LENGTH: Final = 64  # hex of SHA-256
_MAX_TIMESTAMP_DIGITS: Final = 12

AuthFailure = Literal["missing", "malformed", "stale", "bad_signature"]


class ServiceKeyError(RuntimeError):
    """The service key is missing or too short: the service must not start (fail closed)."""


def key_from_env(environ: Mapping[str, str]) -> bytes:
    """``RISK_SERVICE_KEY`` as bytes; else :class:`ServiceKeyError`, which never shows it."""
    value = environ.get(KEY_ENV, "")
    if len(value) < MIN_KEY_LENGTH:
        raise ServiceKeyError(f"{KEY_ENV} must be set to at least {MIN_KEY_LENGTH} characters")
    return value.encode("utf-8")


def unix_seconds() -> int:
    """The clock: whole seconds since the Unix epoch (integer arithmetic only, NEW-6)."""
    return time.time_ns() // 1_000_000_000


def _message(method: str, path: str, timestamp: str, body: bytes) -> bytes:
    return f"{method.upper()}\n{path}\n{timestamp}\n".encode() + body


def sign(key: bytes, method: str, path: str, timestamp: int, body: bytes) -> str:
    """The signature header value for one request."""
    return hmac.new(key, _message(method, path, str(timestamp), body), hashlib.sha256).hexdigest()


def signed_headers(
    key: bytes, method: str, path: str, body: bytes, *, now: Callable[[], int] = unix_seconds
) -> dict[str, str]:
    """Both headers for a request made now (for callers and tests)."""
    timestamp = now()
    return {
        TIMESTAMP_HEADER: str(timestamp),
        SIGNATURE_HEADER: sign(key, method, path, timestamp, body),
    }


@dataclass(frozen=True)
class Incoming:
    """What the signature covers, as received: method, path, headers and the exact body bytes."""

    method: str
    path: str
    headers: Mapping[str, str]
    body: bytes


def verify(
    key: bytes, incoming: Incoming, *, now: Callable[[], int] = unix_seconds
) -> AuthFailure | None:
    """``None`` if the request is signed with ``key`` and fresh, else why it is not."""
    timestamp = incoming.headers.get(TIMESTAMP_HEADER)
    signature = incoming.headers.get(SIGNATURE_HEADER)
    if timestamp is None or signature is None:
        return "missing"
    if (
        not timestamp.isascii()
        or not timestamp.isdigit()
        or len(timestamp) > _MAX_TIMESTAMP_DIGITS
        or len(signature) != _SIGNATURE_LENGTH
        or not all(c in "0123456789abcdef" for c in signature)
    ):
        return "malformed"
    if abs(now() - int(timestamp)) > MAX_SKEW_SECONDS:
        return "stale"
    message = _message(incoming.method, incoming.path, timestamp, incoming.body)
    expected = hmac.new(key, message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return "bad_signature"
    return None
