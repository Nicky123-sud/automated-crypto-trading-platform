"""What the research store keeps about every object besides its bytes (S3-10)."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Final, Literal, get_args

__all__ = [
    "KINDS",
    "IntegrityError",
    "Kind",
    "Manifest",
    "StoreError",
    "sha256_hex",
]

Kind = Literal["dataset", "report", "params", "model", "log"]
KINDS: Final = frozenset(get_args(Kind))
_HEX64: Final = re.compile(r"^[0-9a-f]{64}$")
_COMMIT: Final = re.compile(r"^[0-9a-f]{40}$")


class StoreError(Exception):
    """The store could not complete an operation (never falls back to another backend)."""


class IntegrityError(StoreError):
    """The bytes read do not hash to the address they were stored under: never returned."""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check_hex64(name: str, value: str | None, *, optional: bool) -> None:
    if value is None and optional:
        return
    if value is None or not _HEX64.match(value):
        raise ValueError(f"{name} must be 64 lowercase hex characters")


@dataclass(frozen=True)
class Manifest:
    """The object's address, kind and size, when it was stored (UTC) and what produced it."""

    sha256: str
    kind: Kind
    size: int
    created_at: str  # ISO 8601, UTC
    inputs_hash: str | None = None
    code_commit: str | None = None

    def __post_init__(self) -> None:
        _check_hex64("sha256", self.sha256, optional=False)
        _check_hex64("inputs_hash", self.inputs_hash, optional=True)
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {sorted(KINDS)}")
        if self.size < 0:
            raise ValueError("size must not be negative")
        if self.code_commit is not None and not _COMMIT.match(self.code_commit):
            raise ValueError("code_commit must be a 40-character git commit hash")
        if not self.created_at.endswith("+00:00"):
            raise ValueError("created_at must be UTC")

    @classmethod
    def new(
        cls,
        data: bytes,
        kind: Kind,
        *,
        inputs_hash: str | None = None,
        code_commit: str | None = None,
        now: datetime | None = None,
    ) -> Manifest:
        stamp = (now or datetime.now(UTC)).astimezone(UTC).isoformat()
        return cls(sha256_hex(data), kind, len(data), stamp, inputs_hash, code_commit)

    def to_json(self) -> bytes:
        return json.dumps(asdict(self), sort_keys=True).encode("utf-8")

    @classmethod
    def from_json(cls, raw: bytes) -> Manifest:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise IntegrityError("manifest is not an object")
        try:
            return cls(**data)
        except (TypeError, ValueError) as exc:
            raise IntegrityError("manifest is not valid") from exc
