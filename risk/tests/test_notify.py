"""S6-16 Part B (#334): the one outside channel, against a server on this machine only."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

import pytest
from riskengine import notify

TOKEN = "123456:" + "a" * 35  # made up


class Server(BaseHTTPRequestHandler):
    status: ClassVar[int] = 200
    seen: ClassVar[list[tuple[str, dict[str, Any]]]] = []

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.seen.append((self.path, json.loads(body)))
        self.send_response(self.status)
        self.send_header("Location", "/other")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_: Any) -> None:
        pass


@pytest.fixture
def base() -> Iterator[str]:
    Server.status, Server.seen = 200, []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_a_message_holds_fixed_words_only(base: str) -> None:
    words = notify.message("bot_silent", "critical", 0)
    assert notify.Telegram(TOKEN, "42", base).send(words) is True
    expected = "AfrikaFX practice, critical: the trading bot is silent."
    assert Server.seen == [(f"/bot{TOKEN}/sendMessage", {"chat_id": "42", "text": expected})]
    assert notify.message("bot_silent", "critical", 3).startswith("AfrikaFX practice, critical (ag")
    assert "look at the dashboard" in notify.message("new_kind", "warning", 0)
    assert not any(c.isdigit() for words in notify.WORDS.values() for c in words)


@pytest.mark.parametrize("status", [302, 401, 429, 500])
def test_anything_but_ok_is_not_delivered_and_no_redirect_is_followed(
    base: str, status: int
) -> None:
    Server.status = status
    assert notify.Telegram(TOKEN, "42", base).send("x") is False
    assert len(Server.seen) == 1


def said(capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture) -> str:
    """Everything logged or printed since the last look: which of the two depends on whether another
    test has set up the service's logging."""
    printed = capsys.readouterr()
    logged = caplog.text
    caplog.clear()
    return printed.out + printed.err + logged


def test_a_dead_channel_answers_false_and_never_names_the_token(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    assert notify.Telegram(TOKEN, "42", "http://127.0.0.1:1").send("x") is False
    printed = said(capsys, caplog)
    assert "alert_channel_failed" in printed and TOKEN not in printed


def test_the_channel_is_off_unless_both_settings_are_right(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    names = (notify.TOKEN_ENV, notify.CHAT_ENV)
    assert notify.channel_from_env({}) is None
    assert notify.channel_from_env(dict.fromkeys(names, "")) is None
    assert said(capsys, caplog) == ""
    for token, chat in ((TOKEN, ""), ("", "42"), ("x/../y", "42"), (TOKEN, "@everyone")):
        assert notify.channel_from_env({names[0]: token, names[1]: chat}) is None
        printed = said(capsys, caplog)
        assert "alert_channel_settings_invalid" in printed and TOKEN not in printed
    channel = notify.channel_from_env({names[0]: TOKEN, names[1]: "-42"})
    assert isinstance(channel, notify.Telegram)
    assert channel._base.geturl() == "https://api.telegram.org"
