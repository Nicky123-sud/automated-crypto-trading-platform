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

**Rotation (TD-20, #216).** For a bounded overlap the service also accepts a **previous** key
(``RISK_SERVICE_KEY_PREVIOUS``). Callers always sign with the current key. A request signed with
the previous key is accepted and counted as ``previous_key`` (no key material is logged). The
previous key must differ from the current one and meet the same length rule, or the service does
not start. The timestamp window, replay handling and ``request_id_reuse`` apply to both keys
alike: :func:`authenticate` only chooses which key's signature matched. The procedure is in
``docs/security/SECRETS_MANAGEMENT.md`` section 6 and ``docs/operations/RUNBOOK.md``.

**Answers (S4-09 F1, contract v1, additive).** Every answer of ``/v1/approvals`` and
``/v1/halt-check`` (refusals and errors included) carries ``X-Risk-Response-Signature``: lower-case
hex ``HMAC-SHA-256(RISK_SERVICE_KEY, "RESPONSE\\n" PATH "\\n" REQUEST_SIGNATURE "\\n" + body)``,
always with the **current** key. ``REQUEST_SIGNATURE`` is the request's own ``X-Risk-Signature``
as received (empty when absent), so an answer is bound to the one request it answers: a caller
refuses an answer that is unsigned, signed with another key, changed, or taken from another
request. The ``RESPONSE`` prefix keeps an answer's signature from ever being a request's.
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
    "PREVIOUS_KEY_ENV",
    "RESPONSE_SIGNATURE_HEADER",
    "SIGNATURE_HEADER",
    "TIMESTAMP_HEADER",
    "AuthFailure",
    "Incoming",
    "ServiceKeyError",
    "authenticate",
    "key_from_env",
    "previous_key_from_env",
    "response_signature",
    "sign",
    "signed_headers",
    "unix_seconds",
    "verify",
]

KEY_ENV: Final = "RISK_SERVICE_KEY"
PREVIOUS_KEY_ENV: Final = "RISK_SERVICE_KEY_PREVIOUS"
MIN_KEY_LENGTH: Final = 32
MAX_SKEW_SECONDS: Final = 30
TIMESTAMP_HEADER: Final = "x-risk-timestamp"
SIGNATURE_HEADER: Final = "x-risk-signature"
RESPONSE_SIGNATURE_HEADER: Final = "x-risk-response-signature"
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


def previous_key_from_env(environ: Mapping[str, str], current: bytes) -> bytes | None:
    """``RISK_SERVICE_KEY_PREVIOUS`` as bytes, or None when unset or empty.

    Raises :class:`ServiceKeyError` (the service does not start) when it is set but too short or
    equal to the current key. The message never shows either key."""
    value = environ.get(PREVIOUS_KEY_ENV, "")
    if not value:
        return None
    previous = value.encode("utf-8")
    if len(value) < MIN_KEY_LENGTH:
        raise ServiceKeyError(f"{PREVIOUS_KEY_ENV} must be at least {MIN_KEY_LENGTH} characters")
    if hmac.compare_digest(previous, current):
        raise ServiceKeyError(f"{PREVIOUS_KEY_ENV} must differ from {KEY_ENV}")
    return previous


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


def response_signature(key: bytes, path: str, request_signature: str, body: bytes) -> str:
    """The ``X-Risk-Response-Signature`` of one answer (S4-09 F1).

    ``request_signature`` is the header as received; Starlette decodes headers as Latin-1, so
    encoding it back as Latin-1 signs the exact bytes the caller sent."""
    message = b"\n".join(
        (b"RESPONSE", path.encode("latin-1"), request_signature.encode("latin-1"), body)
    )
    return hmac.new(key, message, hashlib.sha256).hexdigest()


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


def authenticate(
    current: bytes,
    incoming: Incoming,
    *,
    previous: bytes | None = None,
    now: Callable[[], int] = unix_seconds,
) -> tuple[AuthFailure | None, bool]:
    """``(failure, used_previous)``: the current key first, then the previous one if configured.

    Every check other than the signature (headers, format, freshness) is the same for both keys,
    so rotation never widens the timestamp window or the replay rules."""
    failure = verify(current, incoming, now=now)
    if failure != "bad_signature" or previous is None:
        return failure, False
    if verify(previous, incoming, now=now) is None:
        return None, True
    return "bad_signature", False
