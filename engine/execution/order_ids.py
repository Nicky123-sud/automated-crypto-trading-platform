"""Deterministic client order ids (S4-10; CLAUDE.md: deterministic ids, lookup before retry).

``client_order_id = base32(sha256(namespace | source_id | attempt_scope))[:32]``

The same three parts always give the same id, so a retry or a restart re-uses the id of the
order it may already have placed, and the exchange can be asked about it. The parts may not
contain ``|``, so two different triples can never join into the same text. The result uses only
``A-Z`` and ``2-7`` (base32), 32 characters: inside Binance's ``^[.A-Z:/a-z0-9_-]{1,36}$``.
"""

from __future__ import annotations

import base64
import hashlib
import re
from typing import Final

__all__ = ["BINANCE_PATTERN", "LENGTH", "client_order_id"]

LENGTH: Final = 32
BINANCE_PATTERN: Final = re.compile(r"^[.A-Z:/a-z0-9_-]{1,36}$")
_PART: Final = re.compile(r"^[^|\x00-\x1f]{1,128}$")


def client_order_id(namespace: str, source_id: str, attempt_scope: str) -> str:
    for name, part in (
        ("namespace", namespace),
        ("source_id", source_id),
        ("attempt_scope", attempt_scope),
    ):
        if not isinstance(part, str) or not _PART.fullmatch(part):
            raise ValueError(f"{name}: 1 to 128 printable characters, no '|'")
    digest = hashlib.sha256(f"{namespace}|{source_id}|{attempt_scope}".encode()).digest()
    value = base64.b32encode(digest).decode("ascii")[:LENGTH]
    if not BINANCE_PATTERN.fullmatch(value):  # base32 cannot produce anything else; holds under -O
        raise ValueError("client order id outside Binance's allowed pattern")
    return value
