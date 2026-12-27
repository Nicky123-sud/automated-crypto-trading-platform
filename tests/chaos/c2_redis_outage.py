"""C2 (S7-02 Part A, #94): Redis is gone for 60 seconds and then comes back.

Expected outcome:

- for the whole time no price is shown as live: each pair is ``unavailable`` without a number, or
  marked ``stale``;
- signing in is refused with 503 for the whole time (fail closed), and works again afterwards;
- live prices come back, newer than the outage;
- all of that without a manual step: the script only starts Redis again.

Needs Binance's public prices. Without a live price first, an outage proves nothing: NOT RUN.

Run it from the repository root, on the owner's computer only:

    uv run --locked python tests/chaos/c2_redis_outage.py
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Final, Protocol

import chaos_stack as chaos

OUTAGE_SECONDS: Final = 60
RECOVERY_SECONDS: Final = 180
PRICES: Final = "/api/v1/prices"
READY: Final = "/api/v1/ready"


class Client(Protocol):
    def request(self, method: str, path: str) -> tuple[int, dict[str, Any]]: ...


class Stack(Protocol):
    def must(self, step: str, *args: str) -> str: ...
    def sign_in(self) -> tuple[int, Client]: ...


def shown_as_live(body: Mapping[str, Any]) -> list[str]:
    """The pairs whose price a person could take for a current one."""
    wrong = []
    for price in body.get("prices", []):
        numbers = [price.get(name) for name in ("bid", "ask", "last")]
        if price.get("source") == "unavailable":
            if any(number is not None for number in numbers):
                wrong.append(str(price.get("symbol")))
        elif price.get("stale") is not True:
            wrong.append(str(price.get("symbol")))
    return wrong


def all_live(client: Client, since: datetime | None = None) -> bool:
    """Every pair has a current live price, from after ``since``."""
    status, body = client.request("GET", PRICES)
    prices = body.get("prices", [])
    return (
        status == 200
        and bool(prices)
        and all(
            price.get("source") == "live"
            and price.get("stale") is False
            and (since is None or datetime.fromisoformat(price["exchange_ts"]) > since)
            for price in prices
        )
    )


def scenario(
    stack: Stack,
    until: chaos.Until = chaos.until,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> None:
    status, client = stack.sign_in()
    if status != 200 or until(lambda: all_live(client), RECOVERY_SECONDS) is None:
        raise chaos.NotRunError("there was no sign-in or no live price before the outage")

    stack.must("Stopping Redis", "stop", "redis")
    began, looks = clock(), 0
    while looks == 0 or clock() - began < OUTAGE_SECONDS:
        status, body = client.request("GET", READY)
        if status != 503 or body.get("checks", {}).get("redis") != "fail":
            raise chaos.NotRunError("Redis was not away for the whole time")
        status, body = client.request("GET", PRICES)
        wrong = shown_as_live(body)
        if status == 200 and (wrong or not body.get("prices")):
            raise chaos.FailedError(
                f"a price was shown as live without Redis: {wrong or 'no pairs'}"
            )
        if status not in (200, 503):
            raise chaos.FailedError(f"the prices answered {status} without Redis")
        if (status := stack.sign_in()[0]) != 503:
            raise chaos.FailedError(f"signing in answered {status} without Redis, expected 503")
        looks += 1
        sleep(3)
    chaos.expect(f"no live price and no sign-in in {looks} looks over the outage", True)

    back = now()
    stack.must("Starting Redis again", "start", "redis")
    signed: list[Client] = []

    def can_sign_in() -> bool:
        found, session = stack.sign_in()
        if found == 200:
            signed.append(session)
        return found == 200

    chaos.expect("signing in works again", until(can_sign_in, RECOVERY_SECONDS) is not None)
    took = until(lambda: all_live(signed[0], since=back), RECOVERY_SECONDS)
    chaos.expect("live prices are back, newer than the outage", took is not None)


if __name__ == "__main__":
    sys.exit(chaos.main("C2: Redis is stopped for 60 seconds, then started.", scenario))
