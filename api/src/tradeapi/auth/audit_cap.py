"""At most one audit row per (event, scope, subject) per 15 minutes for flood-prone events (TD-12).

``auth.login.throttled`` and ``auth.invitation.refused`` are written for requests anyone can send,
so a flood would otherwise grow the hash-chained audit log without bound. Only the **audit rows**
are limited: the throttle, the refusals and their responses are unchanged.

- The first event of a (event, scope, subject) in a window writes its row; ``admit`` returns how
  many events were suppressed since the previous row, which the caller writes as ``suppressed``
  (only when it is above 0, so a row with nothing suppressed looks as before).
- Every later event in the window is counted, not written.
- The subject (an email or address HMAC, or a pair of them) never reaches Redis as such: keys
  carry a tag keyed with a random per-process key that is never stored (the TD-07 rule for logs:
  nothing kept may be matched to a person, even with ``AUTH_HMAC_KEY``). A restart therefore opens
  a new window early: at most one extra row per subject, never a lost one.
- If Redis fails, the row is written (``admit`` returns 0): an audit row is never lost because the
  cap is unavailable. These requests already passed the Redis-backed rate limiter, which fails
  closed, so a Redis outage cannot be used to flood the log either.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Final

from redis.asyncio import Redis
from redis.exceptions import RedisError

from tradeapi.logging import get_logger

__all__ = ["SUPPRESSED_TTL_SECONDS", "WINDOW_SECONDS", "admit", "subject_tag"]

WINDOW_SECONDS: Final = 15 * 60
# How long an unreported suppressed count waits for the next row of the same subject.
SUPPRESSED_TTL_SECONDS: Final = 7 * 24 * 3600
_KEY: Final = secrets.token_bytes(32)  # per process, never stored or logged

log = get_logger("tradeapi.auth.audit_cap")


def subject_tag(subject: str) -> str:
    """A per-process tag for ``subject``: correlates within this process, links to nothing later."""
    return hmac.new(_KEY, subject.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


async def admit(redis: Redis, event: str, scope: str, subject: str) -> int | None:
    """Whether to write this event's audit row.

    Returns ``None`` to suppress it (it is counted), or the number of events suppressed since the
    subject's previous row (0 if none) when the row should be written.
    """
    key = f"auditcap:{event}:{scope}:{subject_tag(subject)}"
    try:
        first = await redis.set(key, 1, nx=True, ex=WINDOW_SECONDS)
        if first:
            carried = await redis.getdel(f"{key}:suppressed")
            return int(carried) if carried is not None else 0
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(f"{key}:suppressed")
            pipe.expire(f"{key}:suppressed", SUPPRESSED_TTL_SECONDS)
            await pipe.execute()
        return None
    except (RedisError, OSError, TimeoutError) as exc:
        log.warning("audit_cap_unavailable", error_type=type(exc).__name__)
        return 0
