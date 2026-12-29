"""Is a password on a public list of leaked passwords? (TD-31 Part B, #254, A82)

The list is a file of this package: 46,296 entries of 12 characters or more, each as the first
8 bytes of its SHA-256, sorted. It holds no readable password. The script
``api/scripts/build_leaked_passwords.py`` builds it and names its source. Nothing is asked over
the network.

- A password is compared as it was typed and in small letters.
- Callers ask only once the invitation, the link or the current password (and the code) was right,
  so nobody without them learns anything here.
- Never log or store which password was asked about. A list this size cannot know every leaked
  password, so "not on it" never means "safe".
"""

from __future__ import annotations

import hashlib
from bisect import bisect_left
from pathlib import Path
from typing import Final

__all__ = ["DIGEST_BYTES", "LIST_FILE", "LIST_SHA256", "LeakedPasswords", "digest", "load"]

DIGEST_BYTES: Final = 8
LIST_FILE: Final = Path(__file__).with_name("leaked_passwords.bin")
LIST_SHA256: Final = "3b5a989ca465d740612273bc17e8998ccb4ab9c3d6e7b52ab56896dbf5233b17"


def digest(password: str) -> bytes:
    # Not how a password is stored (that is Argon2id, in ``passwords``): a public list's entries.
    return hashlib.sha256(password.encode("utf-8", "surrogatepass")).digest()[:DIGEST_BYTES]


class LeakedPasswords:
    """The list, sorted, in memory (0.4 MB)."""

    def __init__(self, raw: bytes) -> None:
        if not raw or len(raw) % DIGEST_BYTES:
            raise ValueError("the list of leaked passwords is empty or cut off")
        self._raw = raw

    def __len__(self) -> int:
        return len(self._raw) // DIGEST_BYTES

    def _has(self, wanted: bytes) -> bool:
        def at(index: int) -> bytes:
            return self._raw[index * DIGEST_BYTES : (index + 1) * DIGEST_BYTES]

        found = bisect_left(range(len(self)), wanted, key=at)
        return found < len(self) and at(found) == wanted

    def __contains__(self, password: str) -> bool:
        return self._has(digest(password)) or self._has(digest(password.lower()))


def load(path: Path = LIST_FILE) -> LeakedPasswords:
    """Read the list, or raise: the API does not start with a list that is missing or changed."""
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != LIST_SHA256:
        raise ValueError("the list of leaked passwords is not the pinned one")
    return LeakedPasswords(raw)
