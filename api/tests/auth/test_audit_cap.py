"""TD-12: the audit-row cap never loses a row when Redis fails (no services needed)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from tradeapi.auth import audit_cap


@pytest.mark.parametrize("error", [RedisConnectionError("down"), OSError("reset"), TimeoutError()])
def test_redis_failure_writes_the_row(error: Exception) -> None:
    class Failing:
        async def set(self, *args: Any, **kwargs: Any) -> Any:
            raise error

    assert asyncio.run(audit_cap.admit(Failing(), "auth.login.throttled", "pair", "s")) == 0  # type: ignore[arg-type]


def test_the_window_and_carry_lifetimes() -> None:
    assert audit_cap.WINDOW_SECONDS == 15 * 60
    assert audit_cap.SUPPRESSED_TTL_SECONDS >= audit_cap.WINDOW_SECONDS
