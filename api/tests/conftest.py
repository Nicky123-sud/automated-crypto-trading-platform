from __future__ import annotations

import io
import json
from collections.abc import Callable, Iterator, Mapping
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tradeapi.app import Resources, create_app
from tradeapi.health import Check
from tradeapi.logging import configure_logging
from tradeapi.settings import Settings

# Placeholders only: nothing listens on these and the password is not a real credential.
DB_URL = "postgresql+psycopg://api_test:placeholder-pw@127.0.0.1:1/none"
REDIS_URL = "redis://127.0.0.1:1/0"
# Placeholders, deliberately not random: base64 of 32 zero bytes, and a labelled filler string.
TOTP_KEK = "A" * 43 + "="
AUTH_HMAC_KEY = "placeholder-hmac-key-for-tests-only"
SETTING_VARS = (
    "DATABASE_URL",
    "REDIS_URL",
    "TOTP_KEK",
    "AUTH_HMAC_KEY",
    "API_ENV",
    "API_LOG_LEVEL",
    "API_MIGRATIONS_DIR",
    "API_READINESS_TIMEOUT_SECONDS",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test starts with none of the API's settings in the environment."""
    for name in SETTING_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("REDIS_URL", REDIS_URL)
    monkeypatch.setenv("TOTP_KEK", TOTP_KEK)
    monkeypatch.setenv("AUTH_HMAC_KEY", AUTH_HMAC_KEY)


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "DATABASE_URL": DB_URL,
        "REDIS_URL": REDIS_URL,
        "TOTP_KEK": TOTP_KEK,
        "AUTH_HMAC_KEY": AUTH_HMAC_KEY,
        "env": "test",
    }
    values.update(overrides)
    return Settings.model_validate(values)


async def ok_check() -> None:
    return None


async def failing_check() -> None:
    raise ConnectionError("could not connect to postgresql+psycopg://u:leaked-pw@db:5432/x")


def all_ok() -> dict[str, Check]:
    return {"database": ok_check, "redis": ok_check, "migrations": ok_check}


class LogCapture:
    def __init__(self) -> None:
        self.stream = io.StringIO()

    @property
    def text(self) -> str:
        return self.stream.getvalue()

    def records(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.text.splitlines() if line.strip()]

    @property
    def server_text(self) -> str:
        """Log lines written by the API, without the test client's own ``httpx`` request lines."""
        server = [r for r in self.records() if not str(r.get("logger", "")).startswith("httpx")]
        return "\n".join(json.dumps(r) for r in server)


@pytest.fixture
def logs() -> LogCapture:
    return LogCapture()


AppFactory = Callable[..., TestClient]


@pytest.fixture
def client_for(logs: LogCapture) -> Iterator[AppFactory]:
    """Build a started TestClient; logging is redirected into ``logs`` after app creation."""
    clients: list[TestClient] = []

    def build(
        checks: Mapping[str, Check] | None = None,
        settings: Settings | None = None,
        extra: Callable[[FastAPI], None] | None = None,
        resources: Resources | None = None,
    ) -> TestClient:
        app = create_app(
            settings or make_settings(),
            checks=all_ok() if checks is None else checks,
            resources=resources,
        )
        configure_logging("INFO", stream=logs.stream)
        if extra is not None:
            extra(app)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)
