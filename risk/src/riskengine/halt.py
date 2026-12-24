"""Reading and raising the persistent halt from the risk service (S4-07a, migration 0013).

The service reads ``halt_state`` for the request's account and for the platform row before every
decision (:func:`read_halt`). It cannot clear a halt, and it raises one only through
``risk_halt_set`` (:func:`set_halt`), which accepts L1 or L2 for the session's account, never
lowers a halt and writes ``risk_events`` and ``audit_log`` in the same transaction.

A halt that cannot be read is not "no halt": :func:`read_halt` returns ``None`` and the pipeline
refuses with ``halt_unknown`` (fail closed).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

__all__ = ["Halt", "account_active", "read_halt", "set_halt"]

LEVELS: Final = ("L1", "L2", "L3")


@dataclass(frozen=True)
class Halt:
    """The halt state an approval is decided against. ``*_level`` is None when not halted."""

    account_halted: bool
    account_level: str | None
    platform_halted: bool
    platform_level: str | None

    @property
    def halted(self) -> bool:
        return self.account_halted or self.platform_halted

    def reasons(self) -> tuple[str, ...]:
        """Refusal reasons, platform first. Only fixed words and the level (L1 to L3)."""
        out: list[str] = []
        if self.platform_halted:
            out.append(f"platform_halt:{_level(self.platform_level)}")
        if self.account_halted:
            out.append(f"account_halt:{_level(self.account_level)}")
        return tuple(out)


def _level(level: str | None) -> str:
    return level if level in LEVELS else "unknown"


_READ = text(
    "SELECT account_id IS NULL, halted, level FROM halt_state"
    " WHERE account_id = :account_id OR account_id IS NULL"
)


async def read_halt(conn: AsyncConnection, account_id: UUID) -> Halt | None:
    """The account's and the platform's halt; ``None`` if either row is missing or unreadable."""
    await conn.execute(
        text(
            "SELECT set_config('app.account_id', :a, true),"
            " set_config('app.scope', 'platform', true)"
        ),
        {"a": str(account_id)},
    )
    rows = (await conn.execute(_READ, {"account_id": account_id})).all()
    by_scope = {bool(is_platform): (bool(halted), level) for is_platform, halted, level in rows}
    if len(rows) != 2 or set(by_scope) != {True, False}:
        return None
    account_halted, account_level = by_scope[False]
    platform_halted, platform_level = by_scope[True]
    return Halt(account_halted, account_level, platform_halted, platform_level)


async def account_active(conn: AsyncConnection, account_id: UUID) -> bool:
    """Whether the account's status is ``active`` (TD-33, migration 0022). Disabling an account
    halts it at L2, but that halt can be cleared while the account stays disabled."""
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )
    result = await conn.execute(text("SELECT risk_account_active(:a)"), {"a": account_id})
    return result.scalar_one() is True


async def set_halt(conn: AsyncConnection, account_id: UUID, level: str, reason: str) -> str:
    """Raise the account's halt to ``level`` (L1 or L2): ``set`` or ``unchanged``."""
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )
    result = await conn.execute(
        text("SELECT risk_halt_set(:account, :level, :reason)"),
        {"account": account_id, "level": level, "reason": reason},
    )
    return str(result.scalar_one())
