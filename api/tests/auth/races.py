"""Run something in the middle of a request's transaction (used by the session race tests)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Literal

import pytest

from tradeapi.auth import sessions as store

Moment = Literal["before_the_lock", "after_the_insert"]
MOMENTS: tuple[Moment, ...] = ("before_the_lock", "after_the_insert")


def during[T](monkeypatch: pytest.MonkeyPatch, moment: Moment, action: Callable[[], T]) -> Any:
    """Start ``action`` once, at ``moment`` of the next request that replaces a session.

    Before the lock it finishes first. After the insert it has to wait for the request's
    transaction, so the request goes on after a second. Returns a function giving its result."""
    name = "lock_user" if moment == "before_the_lock" else "create_session"
    real = getattr(store, name)
    started: list[Future[T]] = []

    async def run() -> None:
        if started:
            return
        started.append(ThreadPoolExecutor(1).submit(action))
        for _ in range(200 if moment == "before_the_lock" else 20):
            await asyncio.sleep(0.05)
            if started[0].done():
                return

    async def hooked(*args: Any, **kwargs: Any) -> Any:
        if moment == "before_the_lock":
            await run()
            return await real(*args, **kwargs)
        result = await real(*args, **kwargs)
        await run()
        return result

    monkeypatch.setattr(store, name, hooked)
    return lambda: started[0].result(30)
