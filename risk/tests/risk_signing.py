"""A TestClient that signs every POST like a real caller (TD-17), for the risk service tests."""

from __future__ import annotations

import secrets
from typing import Any, Final

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from riskengine.auth import signed_headers

from tradecore.environment import Environment

PAPER = Environment("paper")  # a verified environment, for tests of the other checks


def paper() -> Environment:
    return PAPER


TEST_KEY: Final = secrets.token_urlsafe(32).encode()  # per run, never a real key


def signing_client(app: FastAPI, key: bytes = TEST_KEY, **kwargs: Any) -> TestClient:
    """``TestClient(app)`` whose POST requests carry valid TD-17 signature headers."""

    def sign(request: httpx.Request) -> None:
        if request.method == "POST":
            request.headers.update(
                signed_headers(key, request.method, request.url.path, request.content)
            )

    client = TestClient(app, **kwargs)
    client.event_hooks["request"] = [sign]
    return client
