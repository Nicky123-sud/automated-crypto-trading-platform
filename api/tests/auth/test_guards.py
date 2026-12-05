"""CSRF, the rate limiter and fail-closed behaviour, without a database or Redis (S2-03)."""

from __future__ import annotations

import asyncio
from types import TracebackType
from typing import Any

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.requests import Request

from tradeapi.app import Resources
from tradeapi.auth.csrf import CSRF_COOKIE, CSRF_HEADER, csrf_ok
from tradeapi.auth.ratelimit import LIMIT, RateLimiter

from ..conftest import DB_URL, AppFactory, LogCapture, make_settings


def request_with(cookie: str | None, header: str | None) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if cookie is not None:
        headers.append((b"cookie", f"{CSRF_COOKIE}={cookie}".encode()))
    if header is not None:
        headers.append((CSRF_HEADER.lower().encode(), header.encode()))
    return Request({"type": "http", "method": "POST", "path": "/", "headers": headers})


@pytest.mark.parametrize(
    ("cookie", "header", "ok"),
    [
        ("abc", "abc", True),
        ("abc", "abd", False),
        ("abc", None, False),
        (None, "abc", False),
        ("", "", False),
        (None, None, False),
    ],
)
def test_csrf_double_submit(cookie: str | None, header: str | None, ok: bool) -> None:
    assert csrf_ok(request_with(cookie, header)) is ok


class FakePipeline:
    def __init__(self, store: dict[str, int], log: list[tuple[str, Any]]) -> None:
        self.store, self.log = store, log
        self.ops: list[tuple[str, str, int | None]] = []

    async def __aenter__(self) -> FakePipeline:
        return self

    async def __aexit__(
        self, t: type[BaseException] | None, e: BaseException | None, tb: TracebackType | None
    ) -> None:
        return None

    def incr(self, key: str) -> None:
        self.ops.append(("incr", key, None))

    def expire(self, key: str, seconds: int) -> None:
        self.ops.append(("expire", key, seconds))

    async def execute(self) -> list[int | bool]:
        results: list[int | bool] = []
        for op, key, arg in self.ops:
            self.log.append((op, (key, arg)))
            if op == "incr":
                self.store[key] = self.store.get(key, 0) + 1
                results.append(self.store[key])
            else:
                results.append(True)
        return results


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}
        self.log: list[tuple[str, Any]] = []

    def pipeline(self, transaction: bool = True) -> FakePipeline:
        assert transaction
        return FakePipeline(self.store, self.log)


def test_rate_limiter_fixed_window() -> None:
    now = [1_800_000_000.0]
    redis = FakeRedis()
    limiter = RateLimiter(redis, clock=lambda: now[0])  # type: ignore[arg-type]

    def allow(client: str) -> bool:
        return asyncio.run(limiter.allow(client))

    assert [allow("client") for _ in range(LIMIT + 1)] == [True] * LIMIT + [False]
    assert allow("another-client") is True  # per client
    now[0] += 60  # the next window starts afresh
    assert allow("client") is True
    keys = {args[0] for op, args in redis.log if op == "expire"}
    assert all(k.startswith("tradeapi:rl:auth:") for k in keys)
    assert all(args[1] == 65 for op, args in redis.log if op == "expire")


def test_auth_routes_answer_503_without_resources(client_for: AppFactory) -> None:
    client = client_for()  # injected readiness checks, no database or Redis
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"


def test_redis_down_fails_closed_and_other_routes_are_unaffected(
    client_for: AppFactory, logs: LogCapture
) -> None:
    # Nothing listens on port 1: every Redis call fails. The engine is never used.
    redis = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)
    resources = Resources(engine=create_async_engine(DB_URL), redis=redis)
    client = client_for(resources=resources)
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"
    response = client.post("/api/v1/auth/login", json={"email": "a@b.c", "password": "x"})
    assert response.status_code == 503
    assert client.get("/api/v1/health").status_code == 200
    assert "rate_limiter_unavailable" in logs.server_text


def test_settings_placeholder_hmac_key_is_long_enough() -> None:
    assert len(make_settings().auth_secrets.auth_hmac_key_bytes) >= 32
