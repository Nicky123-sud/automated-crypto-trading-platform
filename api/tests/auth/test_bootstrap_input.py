"""Bootstrap CLI: settings and input are refused before any database work (S2-03)."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from argon2 import PasswordHasher

from tradeapi import bootstrap_owner
from tradeapi.auth.passwords import Passwords
from tradeapi.bootstrap_owner import EXIT_BAD_INPUT, main

DEAD_DB_URL = "postgresql+psycopg://nobody:placeholder-pw@127.0.0.1:1/none"
GOOD_ENV = {
    "DATABASE_URL": DEAD_DB_URL,
    "TOTP_KEK": "A" * 43 + "=",
    "AUTH_HMAC_KEY": "placeholder-hmac-key-for-tests-only",
    "PII_KEK": "B" * 43 + "=",  # TD-07; placeholder, base64 of 32 bytes
}
FAST = Passwords(PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))
GOOD_REPLY = "a-long-enough-reply"


def answers(*values: str) -> Callable[[str], str]:
    remaining: Iterator[str] = iter(values)
    return lambda _prompt: next(remaining)


def no_prompt(_prompt: str) -> str:
    raise AssertionError("the password must not be asked for")


def run(
    env: dict[str, str], prompt: Callable[[str], str], *extra: str, email: str = "o@example.invalid"
) -> int:
    return main(["--email", email, *extra], env=env, prompt=prompt, passwords=FAST)


def test_missing_settings_are_named_without_values(capsys: pytest.CaptureFixture[str]) -> None:
    assert run({}, no_prompt) == EXIT_BAD_INPUT
    err = capsys.readouterr().err
    for name in ("DATABASE_URL", "TOTP_KEK", "AUTH_HMAC_KEY", "PII_KEK"):
        assert name in err


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TOTP_KEK", "dG9vLXNob3J0LW11c3Qtbm90LWxlYWs="),  # 23 bytes
        ("AUTH_HMAC_KEY", "short-value-must-not-leak"),
        ("PII_KEK", "dG9vLXNob3J0LW11c3Qtbm90LWxlYWs="),  # TD-07: 23 bytes
        ("DATABASE_URL", "mysql://u:value-must-not-leak@h/d"),
    ],
)
def test_invalid_settings_never_echo_the_value(
    capsys: pytest.CaptureFixture[str], name: str, value: str
) -> None:
    assert run({**GOOD_ENV, name: value}, no_prompt) == EXIT_BAD_INPUT
    captured = capsys.readouterr()
    assert name in captured.err
    assert value not in captured.err + captured.out
    assert "must-not-leak" not in captured.err + captured.out


@pytest.mark.parametrize(
    "email", ["not-an-email", "a@b", "a b@example.invalid", "x" * 330 + "@e.io"]
)
def test_bad_email_is_refused(email: str) -> None:
    assert run(GOOD_ENV, no_prompt, email=email) == EXIT_BAD_INPUT


@pytest.mark.parametrize(
    "replies",
    [
        ("short-pw",),  # under 12 characters
        ("x" * 1025,),  # over the maximum
        (GOOD_REPLY, GOOD_REPLY + "-different"),  # the repeat does not match
    ],
)
def test_bad_passwords_are_refused_and_never_printed(
    capsys: pytest.CaptureFixture[str], replies: tuple[str, ...]
) -> None:
    assert run(GOOD_ENV, answers(*replies)) == EXIT_BAD_INPUT
    captured = capsys.readouterr()
    for reply in replies:
        assert reply not in captured.out + captured.err


def test_a_leaked_password_is_refused_and_never_printed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A82: also for the platform owner, whose password is set with this command."""
    known = "Qwerty" * 2
    assert run(GOOD_ENV, answers(known, known)) == EXIT_BAD_INPUT
    captured = capsys.readouterr()
    assert "public list of leaked passwords" in captured.err
    assert known not in captured.out + captured.err


def test_an_unreachable_database_is_reported_without_the_url(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bootstrap_owner, "CONNECT_TIMEOUT_SECONDS", 1)
    assert run(GOOD_ENV, answers(GOOD_REPLY, GOOD_REPLY)) == EXIT_BAD_INPUT
    captured = capsys.readouterr()
    assert "cannot connect to the database" in captured.err
    assert "placeholder-pw" not in captured.out + captured.err
    assert GOOD_REPLY not in captured.out + captured.err
