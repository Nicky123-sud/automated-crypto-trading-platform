"""S6-18 (#499): email is off unless switched on, and the mailbox file never in production."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest
from pydantic import ValidationError

from tradeapi.mail.sender import Mail, MailboxSender, build_sender
from tradeapi.settings import load_settings

from .conftest import make_settings

ON = {
    "env": "local",
    "mail_mode": "mailbox",
    "mail_mailbox": "/tmp/mailbox.jsonl",  # noqa: S108 - never opened here
    "public_origin": "http://localhost:3000",
}


def test_email_is_off_by_default_and_with_empty_values(
    monkeypatch: pytest.MonkeyPatch, settings_env: None
) -> None:
    assert build_sender(load_settings()) is None
    monkeypatch.setenv("API_MAIL_MODE", "")  # as compose passes a value that is not set
    monkeypatch.setenv("API_PUBLIC_ORIGIN", "")
    assert build_sender(load_settings()) is None


def test_a_bad_mail_setting_is_named(
    monkeypatch: pytest.MonkeyPatch, settings_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("API_MAIL_MODE", "mailbox")
    with pytest.raises(SystemExit):
        load_settings()
    assert "API_MAIL_MODE" in capsys.readouterr().err


@pytest.mark.parametrize(
    "change",
    [
        {"env": "production", "public_origin": "https://app.example.invalid"},
        {"mail_mailbox": None},
        {"public_origin": None},
        {"public_origin": "http://app.example.invalid"},
        {"public_origin": "https://app.example.invalid/path"},
        {"mail_mode": "ses"},
    ],
)
def test_a_mailbox_that_is_not_safe_stops_the_start(change: dict[str, str | None]) -> None:
    with pytest.raises(ValidationError):
        make_settings(**{**ON, **change})


def test_the_mailbox_adds_one_line_for_each_email(tmp_path: Path) -> None:
    path = tmp_path / "mailbox.jsonl"
    sender = build_sender(make_settings(**{**ON, "mail_mailbox": str(path)}))
    assert isinstance(sender, MailboxSender)
    for number in ("one", "two"):
        sender.send(Mail("a@example.invalid", number, "Hello\nthere"))
    lines = [json.loads(line) for line in path.read_text(encoding="ascii").splitlines()]
    assert [line["subject"] for line in lines] == ["one", "two"]
    assert lines[0] == {"to": "a@example.invalid", "subject": "one", "text": "Hello\nthere"}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
