"""Component health and the bot's state (S2-17, #290), without services."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from tradeapi.freqtrade_client import FreqtradeUnavailable
from tradeapi.system import routes as system_routes

from .conftest import all_ok, failing_check
from .test_read_endpoints_unit import BOUND, OTHER, client_for

BOT = {"FREQTRADE_DRYRUN_ACCOUNT_ID": str(BOUND), "FREQTRADE_API_URL": "http://bot-host:8080"}
CONFIG = {"state": "stopped", "dry_run": True, "strategy": "NoSignalStrategy"}


@pytest.fixture
def bot(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    answers: dict[str, Any] = {
        "show_config": dict(CONFIG),
        "health": {"last_process_ts": 1_800_000_000},
        "ping": {"status": "pong"},
    }

    async def fake(_settings: Any, path: str) -> Any:
        if path not in answers:
            raise FreqtradeUnavailable("bot unreachable")
        return answers[path]

    monkeypatch.setattr(system_routes, "get_json", fake)
    return answers


def read_bot(account: uuid.UUID = BOUND, **settings: str) -> dict[str, Any]:
    with client_for(account, **(settings or BOT)) as client:
        response = client.get("/api/v1/bot")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def test_a_stopped_practice_bot(bot: dict[str, Any]) -> None:
    body = read_bot()
    assert (body["source"], body["state"], body["mode"]) == ("simulated", "stopped", "practice")
    assert body["placeholder_strategy"] is True
    assert body["last_heartbeat"].startswith("2027-01-15T08:00:00")


def test_another_account_never_learns_the_bots_state(bot: dict[str, Any]) -> None:
    body = read_bot(OTHER, **BOT)
    assert (body["state"], body["mode"], body["source"]) == ("unknown", "unverified", "unavailable")
    assert body["last_heartbeat"] is None and body["placeholder_strategy"] is None


@pytest.mark.parametrize("dry_run", [False, None, 1, "true"])
def test_practice_needs_the_bots_own_word(bot: dict[str, Any], dry_run: object) -> None:
    bot["show_config"] = {**CONFIG, "dry_run": dry_run, "state": "running"}
    body = read_bot()
    assert body["mode"] == "unverified" and body["source"] == "unavailable"


@pytest.mark.parametrize("missing", ["show_config", "health"])
def test_a_silent_bot_is_unknown(bot: dict[str, Any], missing: str) -> None:
    del bot[missing]
    body = read_bot()
    assert body["state"] == "unknown" and body["reason"] == "bot unreachable"


def test_unexpected_answers_are_unknown(bot: dict[str, Any]) -> None:
    bot["show_config"] = []
    assert read_bot()["reason"] == "bot answered unexpected data"
    bot["show_config"] = {**CONFIG, "state": "surprise", "strategy": None}
    bot["health"] = {"last_process_ts": 10**30}
    body = read_bot()
    assert body["state"] == "unknown" and body["placeholder_strategy"] is None
    assert body["last_heartbeat"] is None


# Components ---------------------------------------------------------------------------------------


@pytest.fixture
def risk() -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200 if self.path == "/health" else 500)
            self.end_headers()

        def log_message(self, *_args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def read_health(
    checks: Any = None, **settings: str
) -> tuple[dict[str, tuple[str, str | None]], str]:
    with client_for(BOUND, **settings) as client:
        client.app.state.readiness_checks = all_ok() if checks is None else checks  # type: ignore[attr-defined]
        response = client.get("/api/v1/system/health")
    assert response.status_code == 200
    return {c["name"]: (c["state"], c["reason"]) for c in response.json()["components"]}, (
        response.text
    )


def test_everything_healthy(bot: dict[str, Any], risk: str) -> None:
    found, text = read_health(RISK_HEALTH_URL=f"{risk}/health", **BOT)
    assert len(found) == 5
    assert {state for state, _ in found.values()} == {"healthy"}
    for private in ("bot-host", "127.0.0.1", "http", str(BOUND)):
        assert private not in text


def test_nothing_configured_is_unknown_not_healthy() -> None:
    found, _ = read_health()
    for name in ("risk_service", "bot"):
        assert found[name] == ("unknown", "not configured"), name


def test_failures_are_unavailable(bot: dict[str, Any], risk: str) -> None:
    bot.clear()
    found, _ = read_health(
        {**all_ok(), "database": failing_check},
        RISK_HEALTH_URL=f"{risk}/broken",
        **BOT,
    )
    for name in ("database", "risk_service", "bot"):
        assert found[name][0] == "unavailable", name
    assert found["redis"][0] == "healthy"


def test_an_unreachable_risk_service_is_unavailable() -> None:
    found, _ = read_health(RISK_HEALTH_URL="http://127.0.0.1:1/health")
    assert found["risk_service"] == ("unavailable", "not answering")
