"""Rate limits, backoff and the circuit breaker (S4-10).

- :func:`retry_after_ms`: honour ``Retry-After`` (seconds) on a 429 or 418 answer.
- :func:`weight_pause_ms`: Binance reports the request weight used this minute in
  ``X-MBX-USED-WEIGHT-1M``; at or above the soft limit, wait for the next minute.
- :class:`Backoff`: exponential backoff with full jitter, capped.
- :class:`CircuitBreaker`: after ``threshold`` failures in a row it opens, refuses calls for
  ``cooldown_ms``, and emits one L1 "exchange errors" event (ADR-007) through ``on_open``. After
  the cool-down one trial call is let through; a success closes it, a failure opens it again.

Every duration is whole milliseconds (int): no float anywhere (NEW-6). Clocks and randomness are
injected, so tests are exact.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Final

__all__ = [
    "DEFAULT_SOFT_WEIGHT",
    "EXCHANGE_ERRORS_EVENT",
    "Backoff",
    "CircuitBreaker",
    "CircuitOpenError",
    "monotonic_ms",
    "retry_after_ms",
    "weight_pause_ms",
]

MINUTE_MS: Final = 60_000
DEFAULT_SOFT_WEIGHT: Final = 4_800  # 80% of Binance spot's 6,000 request weight a minute
MAX_RETRY_AFTER_MS: Final = 5 * MINUTE_MS  # never trust a longer wait blindly; fail instead
EXCHANGE_ERRORS_EVENT: Final = "exchange_errors"


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000


def _header(headers: Mapping[str, str], name: str) -> str | None:
    wanted = name.lower()
    for key, value in headers.items():
        if key.lower() == wanted:
            return value
    return None


def retry_after_ms(headers: Mapping[str, str], default_ms: int) -> int:
    """``Retry-After`` in seconds as milliseconds; ``default_ms`` when absent or unreadable."""
    raw = _header(headers, "Retry-After")
    if raw is None or not raw.strip().isdigit():
        return default_ms
    return min(int(raw.strip()) * 1000, MAX_RETRY_AFTER_MS)


def weight_pause_ms(headers: Mapping[str, str], now_ms: int, soft_limit: int) -> int:
    """How long to wait before the next request, from the used-weight header (0 = no wait)."""
    raw = _header(headers, "X-MBX-USED-WEIGHT-1M")
    if raw is None or not raw.strip().isdigit() or int(raw.strip()) < soft_limit:
        return 0
    return MINUTE_MS - now_ms % MINUTE_MS


@dataclass
class Backoff:
    """Delay before attempt ``n`` (0-based): a random value in ``[0, min(cap, base * 2^n)]``."""

    base_ms: int = 200
    cap_ms: int = 10_000
    rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self) -> None:
        if self.base_ms <= 0 or self.cap_ms < self.base_ms:
            raise ValueError("base_ms must be positive and cap_ms at least base_ms")

    def delay_ms(self, attempt: int) -> int:
        if attempt < 0:
            raise ValueError("attempt must not be negative")
        ceiling = min(self.cap_ms, self.base_ms * (2 ** min(attempt, 30)))
        return self.rng.randrange(ceiling + 1)


class CircuitOpenError(RuntimeError):
    """The breaker is open: the exchange is failing, so no call is made."""


@dataclass
class CircuitBreaker:
    threshold: int = 5
    cooldown_ms: int = 30_000
    on_open: Callable[[Mapping[str, object]], None] = lambda event: None
    clock: Callable[[], int] = monotonic_ms
    failures: int = 0
    opened_at: int | None = None
    events: int = 0  # how many L1 events were emitted

    def __post_init__(self) -> None:
        if self.threshold < 1 or self.cooldown_ms <= 0:
            raise ValueError("threshold must be at least 1 and cooldown_ms positive")

    @property
    def is_open(self) -> bool:
        return self.opened_at is not None

    def before_call(self) -> None:
        """Raise :class:`CircuitOpenError` while open and cooling down."""
        if self.opened_at is not None and self.clock() - self.opened_at < self.cooldown_ms:
            raise CircuitOpenError("exchange circuit breaker is open")

    def success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def failure(self, reason: str) -> None:
        self.failures += 1
        if self.failures < self.threshold:
            return
        trial_failed = self.opened_at is not None
        self.opened_at = self.clock()
        if not trial_failed:
            self.events += 1
            self.on_open(
                {
                    "event_type": EXCHANGE_ERRORS_EVENT,
                    "level": "L1",
                    "failures": self.failures,
                    "reason": reason,
                }
            )
