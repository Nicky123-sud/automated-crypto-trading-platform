"""Account lockout, computed from the append-only ``login_attempts`` log (S2-03).

Keyed on the HMAC of the email, so an unknown email locks exactly like a registered one and a
response never reveals whether an account exists. One email's lockout never affects another.

Rule: 5 failures within 15 minutes start a lockout of 15 minutes; each further lockout within
24 hours doubles it, capped at 4 hours. A success clears the failure count (not the lockout
history). Attempts made while locked are refused without being recorded, and any that are present
(a race) are ignored. A failed TOTP code counts as a failure.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

__all__ = [
    "FAILURE_WINDOW",
    "FIRST_LOCKOUT",
    "HISTORY",
    "MAX_FAILURES",
    "MAX_LOCKOUT",
    "Attempt",
    "is_locked",
    "locked_until",
    "record_attempt",
]

MAX_FAILURES = 5
FAILURE_WINDOW = timedelta(minutes=15)
FIRST_LOCKOUT = timedelta(minutes=15)
MAX_LOCKOUT = timedelta(hours=4)
HISTORY = timedelta(hours=24)

Attempt = tuple[datetime, bool]
"""(when, success), in time order."""


def lockout_length(lockouts: int) -> timedelta:
    """Length of the ``lockouts``-th lockout (1-based) within the history window."""
    length: timedelta = min(FIRST_LOCKOUT * 2 ** (lockouts - 1), MAX_LOCKOUT)
    return length


def locked_until(attempts: Sequence[Attempt], now: datetime) -> datetime | None:
    """When the current lockout ends, or None if not locked at ``now``."""
    failures: list[datetime] = []
    lockouts = 0
    until: datetime | None = None
    for at, success in attempts:
        if at < now - HISTORY:
            continue
        if until is not None and at < until:
            continue  # made while locked: ignored
        if success:
            failures.clear()
            continue
        failures = [f for f in failures if f > at - FAILURE_WINDOW]
        failures.append(at)
        if len(failures) >= MAX_FAILURES:
            lockouts += 1
            until = at + lockout_length(lockouts)
            failures.clear()
    return until if until is not None and until > now else None


async def is_locked(conn: AsyncConnection, email_hash: str) -> bool:
    now = (await conn.execute(text("SELECT now()"))).scalar_one()
    rows = await conn.execute(
        text(
            "SELECT at, success FROM login_attempts"
            " WHERE email_hash = :e AND at > now() - make_interval(hours => :h)"
            " ORDER BY at, id"
        ),
        {"e": email_hash, "h": int(HISTORY.total_seconds() // 3600)},
    )
    attempts = [(at, success) for at, success in rows]
    return locked_until(attempts, now) is not None


async def record_attempt(
    conn: AsyncConnection, email_hash: str, ip_hash: str, *, success: bool
) -> None:
    await conn.execute(
        text("INSERT INTO login_attempts (email_hash, ip_hash, success) VALUES (:e, :i, :s)"),
        {"e": email_hash, "i": ip_hash, "s": success},
    )
