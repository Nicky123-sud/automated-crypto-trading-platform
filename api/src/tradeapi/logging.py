"""Structured JSON logging with secret redaction.

Every record, from structlog or from the standard library (uvicorn), goes through the same
processor chain and is written as one JSON line. The redaction processor runs after exceptions are
formatted, so tracebacks are scrubbed too. Redaction rules:

- any key matching the sensitive pattern (``secret``, ``token``, ``password``, ``key``,
  ``authorization``, ``cookie``, ``signature``, ``credential``, ``assertion``,
  ``clientDataJSON``, ``attestationObject``; case-insensitive), at any depth, has its value
  replaced with ``[REDACTED]``; this covers header mappings and ASGI header lists of
  ``(name, value)`` pairs;
- inside every string value, ``Bearer``/``Basic`` credentials, the password part of a URL
  (``scheme://user:password@host``) and the value of any ``name=value`` or ``name: value`` pair
  whose name matches the pattern (query strings, form bodies, JSON-ish text, messages; TD-02)
  are replaced with ``[REDACTED]``. Ambiguous text is over-redacted, never under-redacted;
- any key naming personal data (``email``, ``*name``, ``ip``, ``phone``, ``address``; TD-07) has
  its value replaced too; ``*_hash`` keys (HMACs) are kept;
- if redaction itself fails, the line is dropped and a fixed ``log_redaction_error`` is written.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Mapping
from typing import Any, TextIO

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

REDACTED = "[REDACTED]"
_SENSITIVE = (
    r"secret|token|password|key|authorization|cookie|signature|credential|assertion"
    r"|clientdatajson|attestationobject"
)
SENSITIVE_KEY = re.compile(_SENSITIVE, re.IGNORECASE)
# name=value or name: value, the name containing a sensitive word (optionally quoted); the value
# runs to the next delimiter. A value already masked is left alone.
_NAME_VALUE = re.compile(
    r"(?P<head>[\"']?[\w.\-]*(?:" + _SENSITIVE + r")[\w.\-]*[\"']?\s*[=:]\s*[\"']?)"
    r"(?!\[REDACTED\])(?P<value>[^\s&,;\"'}\]]+)",
    re.IGNORECASE,
)
_AUTH_SCHEME = re.compile(r"\b(Bearer|Basic)\s+[^\s\"',;]+", re.IGNORECASE)
_URL_PASSWORD = re.compile(r"(?P<head>[a-z][a-z0-9+.\-]*://[^/\s:@]*:)[^@\s/]*(?=@)", re.IGNORECASE)
_MAX_DEPTH = 8


def scrub_text(text: str) -> str:
    """Mask credentials that can appear inside free text (messages, tracebacks, URLs)."""
    text = _AUTH_SCHEME.sub(lambda m: f"{m.group(1)} {REDACTED}", text)
    text = _URL_PASSWORD.sub(lambda m: f"{m.group('head')}{REDACTED}", text)
    return _NAME_VALUE.sub(lambda m: f"{m.group('head')}{REDACTED}", text)


# TD-07 (A48 condition 3): a key that names personal data (an email, a person's or account's name,
# an IP address, a phone number, an address) is redacted too. HMACs such as ``email_hash`` and
# ``ip_hash`` end in ``_hash`` and stay visible: they are what the logs use to correlate.
PERSONAL_KEY = re.compile(r"(e_?mail|name|phone|address)$|(^|_)ip$", re.IGNORECASE)


def _is_sensitive(key: object) -> bool:
    if isinstance(key, bytes):
        key = key.decode("latin-1")
    return isinstance(key, str) and (
        SENSITIVE_KEY.search(key) is not None or PERSONAL_KEY.search(key) is not None
    )


def _redact_sequence(value: list[Any] | tuple[Any, ...], depth: int) -> Any:
    if len(value) == 2 and _is_sensitive(value[0]):  # a (header-name, header-value) pair
        return (redact(value[0], depth + 1), REDACTED)
    return [redact(item, depth + 1) for item in value]


def redact(value: Any, depth: int = 0) -> Any:
    """Return ``value`` with sensitive keys and embedded credentials masked."""
    if depth > _MAX_DEPTH:
        result: Any = REDACTED
    elif isinstance(value, str | bytes):
        text = value.decode("latin-1") if isinstance(value, bytes) else value
        result = scrub_text(text)
    elif isinstance(value, Mapping):
        result = {
            k: REDACTED if _is_sensitive(k) else redact(v, depth + 1) for k, v in value.items()
        }
    elif isinstance(value, list | tuple):
        result = _redact_sequence(value, depth)
    else:
        result = value
    return result


def redact_processor(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    """structlog processor: apply :func:`redact` to every field of the record.

    If redaction fails, the record is replaced by a fixed one: a line that could not be
    scrubbed is never written, and the request it belongs to is not affected.
    """
    try:
        return {k: REDACTED if _is_sensitive(k) else redact(v) for k, v in event_dict.items()}
    except Exception:
        return {"event": "log_redaction_error", "level": "error"}


def _shared_processors() -> list[Processor]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.format_exc_info,
        redact_processor,
    ]


def configure_logging(level: str = "INFO", stream: TextIO | None = None) -> None:
    """Send structlog and standard-library records to ``stream`` as redacted JSON lines."""
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=_shared_processors(),
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )
    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # uvicorn's own handlers would bypass redaction; route its records through the root handler.
    for name in ("uvicorn", "uvicorn.error"):
        named = logging.getLogger(name)
        named.handlers.clear()
        named.propagate = True
    # uvicorn's access line carries the raw request path, which may hold caller data (a token in a
    # URL). The API writes its own access line with the route template instead, so this logger is
    # silenced whatever uvicorn was told (re-enabling propagation would undo --no-access-log).
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
    access.disabled = True

    structlog.configure(
        processors=[
            *_shared_processors(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(name)
    return logger
