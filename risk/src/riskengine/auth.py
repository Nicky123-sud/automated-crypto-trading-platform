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
import json
import re
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Literal
from uuid import UUID

from riskengine.contracts import canonical_uuid, unique_keys

__all__ = [
    "KEY_ENV",
    "KEY_ID_HEADER",
    "KEY_MAP_ENV",
    "MAX_SKEW_SECONDS",
    "MIN_KEY_LENGTH",
    "PREVIOUS_KEY_ENV",
    "RESPONSE_SIGNATURE_HEADER",
    "SIGNATURE_HEADER",
    "TIMESTAMP_HEADER",
    "AuthFailure",
    "CallerKey",
    "Incoming",
    "ServiceKeyError",
    "authenticate",
    "authenticate_caller",
    "key_from_env",
    "key_map_from_env",
    "parse_key_map",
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

AuthFailure = Literal[
    "missing",
    "malformed",
    "stale",
    "bad_signature",
    "missing_key_id",
    "unknown_key_id",
    "key_disabled",
]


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


def _message(
    method: str, path: str, timestamp: str, body: bytes, key_id: str | None = None
) -> bytes:
    """The signed message. TD-33: with a per-account key the key id is a line of its own, so the
    signature covers it (a request cannot be re-labelled with another key id)."""
    head = f"{method.upper()}\n{path}\n{timestamp}\n"
    if key_id is not None:
        head += f"{key_id}\n"
    return head.encode() + body


def sign(  # noqa: PLR0913 - each argument is one part of the signed message
    key: bytes, method: str, path: str, timestamp: int, body: bytes, *, key_id: str | None = None
) -> str:
    """The signature header value for one request."""
    message = _message(method, path, str(timestamp), body, key_id)
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def signed_headers(  # noqa: PLR0913 - each argument is one part of the signed message
    key: bytes,
    method: str,
    path: str,
    body: bytes,
    *,
    now: Callable[[], int] = unix_seconds,
    key_id: str | None = None,
) -> dict[str, str]:
    """The headers for a request made now (for callers and tests); TD-33 adds the key id."""
    timestamp = now()
    headers = {
        TIMESTAMP_HEADER: str(timestamp),
        SIGNATURE_HEADER: sign(key, method, path, timestamp, body, key_id=key_id),
    }
    if key_id is not None:
        headers[KEY_ID_HEADER] = key_id
    return headers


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
    key: bytes,
    incoming: Incoming,
    *,
    now: Callable[[], int] = unix_seconds,
    key_id: str | None = None,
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
    message = _message(incoming.method, incoming.path, timestamp, incoming.body, key_id)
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
    key_id: str | None = None,
) -> tuple[AuthFailure | None, bool]:
    """``(failure, used_previous)``: the current key first, then the previous one if configured.

    Every check other than the signature (headers, format, freshness) is the same for both keys,
    so rotation never widens the timestamp window or the replay rules."""
    failure = verify(current, incoming, now=now, key_id=key_id)
    if failure != "bad_signature" or previous is None:
        return failure, False
    if verify(previous, incoming, now=now, key_id=key_id) is None:
        return None, True
    return "bad_signature", False


# TD-33 (#261): per-account caller keys ---------------------------------------------------------

KEY_ID_HEADER: Final = "x-risk-key-id"
KEY_MAP_ENV: Final = "RISK_SERVICE_KEYS_FILE"
_KEY_ID: Final = re.compile(r"^[a-z0-9][a-z0-9-]{2,62}$")


@dataclass(frozen=True)
class CallerKey:
    """One caller's key, mapped by the service's own configuration to exactly one account."""

    account_id: UUID
    current: bytes = field(repr=False)
    previous: bytes | None = field(default=None, repr=False)
    enabled: bool = True


def parse_key_map(document: object, *, shared: Collection[bytes] = ()) -> dict[str, CallerKey]:
    """``{key_id: {"account_id", "key", "previous_key"?, "enabled"?}}``; raises
    :class:`ServiceKeyError` naming the problem, never a key.

    K-1: every secret, current or previous, of an enabled or a disabled entry, belongs to one
    entry only and is none of ``shared`` (the service's own keys). Otherwise the holder of one
    account's key could name another account's key id and be believed."""
    if not isinstance(document, dict) or not document:
        raise ServiceKeyError("the key map must be a non-empty JSON object")
    out: dict[str, CallerKey] = {}
    accounts: set[UUID] = set()
    taken = set(shared)
    for key_id, entry in document.items():
        if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
            raise ServiceKeyError("a key id must be 3 to 63 lower-case letters, digits or '-'")
        if not isinstance(entry, dict) or set(entry) - {
            "account_id",
            "key",
            "previous_key",
            "enabled",
        }:
            raise ServiceKeyError(f"key {key_id}: unknown or missing fields")
        account = canonical_uuid(entry.get("account_id"))
        if account is None:
            raise ServiceKeyError(f"key {key_id}: account_id must be a canonical uuid")
        if account in accounts:
            raise ServiceKeyError(f"key {key_id}: an account has one caller key")
        accounts.add(account)
        current = entry.get("key")
        previous = entry.get("previous_key")
        enabled = entry.get("enabled", True)
        if not isinstance(current, str) or len(current) < MIN_KEY_LENGTH:
            raise ServiceKeyError(f"key {key_id}: key must be at least {MIN_KEY_LENGTH} characters")
        if previous is not None and (
            not isinstance(previous, str)
            or len(previous) < MIN_KEY_LENGTH
            or hmac.compare_digest(previous.encode(), current.encode())
        ):
            raise ServiceKeyError(f"key {key_id}: previous_key must be long enough and differ")
        if not isinstance(enabled, bool):
            raise ServiceKeyError(f"key {key_id}: enabled must be true or false")
        caller = CallerKey(
            account, current.encode(), None if previous is None else previous.encode(), enabled
        )
        secrets = {caller.current} if caller.previous is None else {caller.current, caller.previous}
        if secrets & taken:
            raise ServiceKeyError(f"key {key_id}: a secret is used by another entry or {KEY_ENV}")
        taken |= secrets
        out[key_id] = caller
    return out


def key_map_from_env(environ: Mapping[str, str]) -> dict[str, CallerKey] | None:
    """The key map from the file ``RISK_SERVICE_KEYS_FILE`` names (a secret, never in Git), or
    None when unset (single-key mode, TD-17). An unreadable or invalid file stops the service;
    so does a repeated key at any depth (K-2: the last one would win, so a revoked key id could
    come back enabled) and a secret equal to ``RISK_SERVICE_KEY`` or its previous key (K-1)."""
    path = environ.get(KEY_MAP_ENV, "")
    if not path:
        return None
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    except (OSError, ValueError, RecursionError):
        raise ServiceKeyError(
            f"{KEY_MAP_ENV} names a file that cannot be read as JSON or repeats a key"
        ) from None
    shared = {environ.get(name, "").encode() for name in (KEY_ENV, PREVIOUS_KEY_ENV)}
    return parse_key_map(document, shared=shared)


def authenticate_caller(
    keys: Mapping[str, CallerKey],
    incoming: Incoming,
    *,
    now: Callable[[], int] = unix_seconds,
) -> tuple[AuthFailure | None, CallerKey | None, bool]:
    """TD-33: ``(failure, the caller's key, used_previous)``. Once per-account keys exist every
    request must name its key id; there is no fallback to the shared key."""
    key_id = incoming.headers.get(KEY_ID_HEADER)
    if key_id is None:
        return "missing_key_id", None, False
    if not _KEY_ID.fullmatch(key_id):
        return "malformed", None, False
    entry = keys.get(key_id)
    if entry is None:
        return "unknown_key_id", None, False
    if not entry.enabled:
        return "key_disabled", None, False
    failure, used_previous = authenticate(
        entry.current, incoming, previous=entry.previous, now=now, key_id=key_id
    )
    return failure, (entry if failure is None else None), used_previous
