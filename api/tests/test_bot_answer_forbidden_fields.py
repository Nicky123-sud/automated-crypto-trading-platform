"""``GET /api/v1/bot`` never shows where the bot runs or whose it is (S2-17, #290).

A small HTTP server stands in for the bot, so the real client, its errors and its fixed reasons are
used. The bot's own answers carry markers that must not come back.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from tradeapi.system.routes import BotOut

from .test_read_endpoints_unit import BOUND, OTHER, PLACEHOLDER, client_for

FIELDS = {
    "source",
    "checked_at",
    "state",
    "mode",
    "placeholder_strategy",
    "last_heartbeat",
    "reason",
}
USERNAME = "marker-username"
MARKERS = {
    "bot_name": "marker-bot-name",
    "exchange": "marker-exchange",
    "strategy": "marker-strategy",
    "url": "http://marker-host.internal:18080",
    "listen_ip_address": "10.99.98.97",
    "listen_port": 18080,
    "key": "marker-key",
    "account_id": str(BOUND),
}


class FakeBot:
    """What the stand-in bot answers, and the paths it was asked for."""

    def __init__(self) -> None:
        self.port = 0
        self.status = 200
        self.asked: list[str] = []
        self.answers: dict[str, bytes] = {
            "/api/v1/show_config": json.dumps(
                {"state": "running", "dry_run": True, **MARKERS}
            ).encode(),
            "/api/v1/health": json.dumps({"last_process_ts": 1_800_000_000, **MARKERS}).encode(),
        }


@pytest.fixture
def bot() -> Iterator[FakeBot]:
    fake = FakeBot()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            fake.asked.append(self.path)
            self.send_response(fake.status)
            self.end_headers()
            self.wfile.write(fake.answers[self.path])

        def log_message(self, *_args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    fake.port = server.server_port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield fake
    server.shutdown()
    server.server_close()


def read_bot(port: int, account: Any = BOUND) -> dict[str, Any]:
    """The bot's state as the account sees it, after the checks that hold for every answer."""
    settings = {
        "FREQTRADE_DRYRUN_ACCOUNT_ID": str(BOUND),
        "FREQTRADE_API_URL": f"http://127.0.0.1:{port}",
        "FREQTRADE_API_USERNAME": USERNAME,
        "FREQTRADE_API_PASSWORD": PLACEHOLDER,
    }
    with client_for(account, **settings) as client:
        response = client.get("/api/v1/bot")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    assert set(body) == FIELDS
    # The time of the check holds random digits, which could equal a port by chance.
    seen = json.dumps({**body, "checked_at": None})
    private = [
        *(str(value) for value in MARKERS.values()),
        "marker",
        "://",
        "127.0.0.1",
        "localhost",
        str(port),
        str(BOUND),
        BOUND.hex,
        str(OTHER),
        USERNAME,
        PLACEHOLDER,
    ]
    assert [value for value in private if value in seen] == []
    return body


def test_the_answer_has_only_the_agreed_fields() -> None:
    assert set(BotOut.model_json_schema()["properties"]) == FIELDS


def test_a_working_bot_shows_nothing_private(bot: FakeBot) -> None:
    body = read_bot(bot.port)
    assert bot.asked == ["/api/v1/show_config", "/api/v1/health"]
    assert (body["state"], body["mode"], body["reason"]) == ("running", "practice", None)
    assert body["last_heartbeat"] is not None


def test_a_bot_that_refuses_shows_nothing_private(bot: FakeBot) -> None:
    bot.status = 401
    body = read_bot(bot.port)
    assert (body["state"], body["reason"]) == ("unknown", "bot answered HTTP 401")


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (b"marker-host.internal is not JSON", "bot answered invalid JSON"),
        (json.dumps([MARKERS]).encode(), "bot answered unexpected data"),
    ],
)
def test_an_unreadable_answer_shows_nothing_private(
    bot: FakeBot, answer: bytes, reason: str
) -> None:
    bot.answers["/api/v1/show_config"] = answer
    body = read_bot(bot.port)
    assert (body["state"], body["reason"]) == ("unknown", reason)


def test_a_state_the_api_does_not_know_is_not_repeated(bot: FakeBot) -> None:
    config = {"state": "marker-host.internal:18080", "dry_run": True}
    bot.answers["/api/v1/show_config"] = json.dumps(config).encode()
    assert read_bot(bot.port)["state"] == "unknown"


def test_an_unreachable_bot_shows_nothing_private() -> None:
    server = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    port = server.server_port
    server.server_close()  # nothing listens there any more
    body = read_bot(port)
    assert (body["state"], body["reason"]) == ("unknown", "bot unreachable")


def test_another_account_is_not_told_whose_bot_it_is(bot: FakeBot) -> None:
    body = read_bot(bot.port, OTHER)
    assert (body["state"], body["reason"]) == ("unknown", "no simulated account bound")
    assert bot.asked == []
