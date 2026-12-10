"""Login throttling without unauthenticated lockout (TD-03; owner decision, 8 Dec 2026, 09:37 UTC).

This replaces the S2-03 email-wide lockout (5 failures locked the email for 15 minutes to 4 hours
for everyone), which let anyone who knew an email lock that person out without credentials.
Nothing here locks an account. Every rule is computed from the append-only ``login_attempts`` log
(HMACs only) and answers a delay (``Retry-After``) or nothing:

- **Pair** (email HMAC, client-address HMAC): after 5 failures within 15 minutes, each attempt from
  that pair waits ``60 s x 2^(failures - 5)``, capped at 1 hour, counted from the pair's last
  failure. A success from the pair clears its count. Another address is not affected.
- **Address** (client-address HMAC, across emails): after 20 failures within 15 minutes, the same
  progressive delay, capped at 1 hour, for that address only (one address guessing many emails).
- **Email** (email HMAC, across addresses), for clients **without** a valid device cookie only:
  after 10 failures within 15 minutes, ``2 s x 2^(failures - 10)``, capped at 60 seconds
  (distributed guessing on one email). A client with a valid device cookie is never delayed by
  other people's failures: its pair is (email, device) instead of (email, address), and the address
  and email rules do not apply to it.

A failed TOTP code is a pair failure. TD-12: after ``PENDING_TOTP_FAILURES`` failures from the
session's own pair since a ``pending_totp`` session began, that session is revoked and the password
is needed again (``pair_failures_since``). Only the pair counts, never the email alone, so nobody
elsewhere can end another person's pending session (A49). Attempts refused by a delay are not
recorded, so a delay bounds the attempt rate.

Unknown and registered emails are treated identically: nothing here reads whether the email
exists (a valid device cookie can only exist for a registered user, and only the user's own
browser holds one). The per-address request limit (20 per minute, ``ratelimit.py``) stays.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final, Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

__all__ = [
    "ADDRESS",
    "EMAIL",
    "HISTORY",
    "PAIR",
    "PENDING_TOTP_FAILURES",
    "Attempt",
    "Decision",
    "Rule",
    "decide",
    "load_attempts",
    "pair_failures_since",
    "record_attempt",
    "retry_after",
]

Scope = Literal["pair", "address", "email"]


@dataclass(frozen=True)
class Rule:
    threshold: int  # failures within ``window`` that start the delay
    window: timedelta
    base: timedelta  # delay at the threshold; doubles with each further failure
    cap: timedelta


PAIR: Final = Rule(5, timedelta(minutes=15), timedelta(seconds=60), timedelta(hours=1))
ADDRESS: Final = Rule(20, timedelta(minutes=15), timedelta(seconds=60), timedelta(hours=1))
EMAIL: Final = Rule(10, timedelta(minutes=15), timedelta(seconds=2), timedelta(seconds=60))
HISTORY: Final = timedelta(hours=24)  # how far back the progression counts
PENDING_TOTP_FAILURES: Final = 5  # wrong codes that end one pending_totp session (TD-12)


@dataclass(frozen=True)
class Attempt:
    at: datetime
    success: bool
    email_hash: str
    ip_hash: str
    device_hash: str | None = None


@dataclass(frozen=True)
class Decision:
    scope: Scope
    retry_after: int  # whole seconds, at least 1


def retry_after(failures: Sequence[datetime], rule: Rule, now: datetime) -> int | None:
    """Seconds to wait under ``rule`` given the failure times (oldest first), or None.

    The delay starts once ``rule.threshold`` failures fall within ``rule.window`` of each other,
    grows by doubling with every failure after that (within ``HISTORY``), is capped, and runs from
    the last failure.
    """
    recent = [f for f in failures if f > now - HISTORY]
    n = rule.threshold
    if len(recent) < n:
        return None
    if not any(recent[i + n - 1] - recent[i] <= rule.window for i in range(len(recent) - n + 1)):
        return None
    excess = len(recent) - n
    delay = rule.cap if excess >= 32 else min(rule.base * 2**excess, rule.cap)
    remaining = (recent[-1] + delay - now).total_seconds()
    return max(1, math.ceil(remaining)) if remaining > 0 else None


def _since_last_success(attempts: Sequence[Attempt]) -> list[datetime]:
    failures: list[datetime] = []
    for attempt in attempts:
        if attempt.success:
            failures.clear()
        else:
            failures.append(attempt.at)
    return failures


def decide(
    attempts: Sequence[Attempt],
    *,
    email_hash: str,
    ip_hash: str,
    device_hash: str | None,
    now: datetime,
) -> Decision | None:
    """The longest delay that applies to this client for this email, or None (oldest first)."""
    ordered = sorted(attempts, key=lambda a: a.at)
    if device_hash is not None:
        mine = [a for a in ordered if a.email_hash == email_hash and a.device_hash == device_hash]
        wait = retry_after(_since_last_success(mine), PAIR, now)
        return Decision("pair", wait) if wait is not None else None

    anonymous = [a for a in ordered if a.device_hash is None]
    pair = [a for a in anonymous if a.email_hash == email_hash and a.ip_hash == ip_hash]
    address = [a.at for a in anonymous if a.ip_hash == ip_hash and not a.success]
    email = [a.at for a in anonymous if a.email_hash == email_hash and not a.success]
    candidates: list[Decision] = []
    for scope, failures, rule in (
        ("pair", _since_last_success(pair), PAIR),
        ("address", address, ADDRESS),
        ("email", email, EMAIL),
    ):
        wait = retry_after(failures, rule, now)
        if wait is not None:
            candidates.append(Decision(scope, wait))  # type: ignore[arg-type]
    return max(candidates, key=lambda d: d.retry_after, default=None)


async def load_attempts(
    conn: AsyncConnection, email_hash: str, ip_hash: str, device_hash: str | None
) -> tuple[list[Attempt], datetime]:
    """Every attempt of the last ``HISTORY`` for this email, address or device, and the time."""
    now: datetime = (await conn.execute(text("SELECT now()"))).scalar_one()
    rows = await conn.execute(
        text(
            "SELECT at, success, email_hash, ip_hash, device_hash FROM login_attempts"
            " WHERE at > now() - make_interval(hours => :h)"
            " AND (email_hash = :e OR ip_hash = :i OR device_hash = :d)"
            " ORDER BY at, id"
        ),
        {
            "h": int(HISTORY.total_seconds() // 3600),
            "e": email_hash,
            "i": ip_hash,
            "d": device_hash,
        },
    )
    return [Attempt(at, bool(ok), str(e), str(i), d) for at, ok, e, i, d in rows], now


async def record_attempt(
    conn: AsyncConnection,
    email_hash: str,
    ip_hash: str,
    *,
    success: bool,
    device_hash: str | None = None,
) -> None:
    await conn.execute(
        text(
            "INSERT INTO login_attempts (email_hash, ip_hash, success, device_hash)"
            " VALUES (:e, :i, :s, :d)"
        ),
        {"e": email_hash, "i": ip_hash, "s": success, "d": device_hash},
    )


async def pair_failures_since(
    conn: AsyncConnection,
    email_hash: str,
    ip_hash: str,
    device_hash: str | None,
    since: datetime,
) -> int:
    """Failures of this client's pair (email with device, else email with address) since ``since``.

    The same pair ``decide`` uses: a device-cookie holder counts its device's failures only; any
    other client counts the (email, address) failures made without a device cookie.
    """
    query = _DEVICE_FAILURES if device_hash is not None else _ADDRESS_FAILURES
    result = await conn.execute(
        query, {"e": email_hash, "i": ip_hash, "d": device_hash, "s": since}
    )
    return int(result.scalar_one())


_DEVICE_FAILURES: Final = text(
    "SELECT count(*) FROM login_attempts"
    " WHERE email_hash = :e AND NOT success AND at >= :s AND device_hash = :d"
)
_ADDRESS_FAILURES: Final = text(
    "SELECT count(*) FROM login_attempts"
    " WHERE email_hash = :e AND NOT success AND at >= :s"
    " AND device_hash IS NULL AND ip_hash = :i"
)
