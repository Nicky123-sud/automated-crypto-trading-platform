"""S1-10 testnet runner: mocked HTTP only; the real run needs the owner's testnet key."""

import hashlib
import hmac
import io
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

import pytest

from engine.keycheck.__main__ import TESTNET_HOST, fetch_account, main, signed_query

FAKE_KEY = "test-key-placeholder"
FAKE_SECRET = "test-secret-placeholder"  # noqa: S105 - not a credential
ENV = {"BINANCE_TESTNET_API_KEY": FAKE_KEY, "BINANCE_TESTNET_API_SECRET": FAKE_SECRET}
SAFE = {"canTrade": True, "canWithdraw": False, "permissions": ["SPOT"]}


def opener_returning(body: object, seen: list[urllib.request.Request]) -> Callable[..., Any]:
    def opener(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        seen.append(request)
        return io.BytesIO(json.dumps(body).encode())

    return opener


def test_signature_is_hmac_sha256_of_query() -> None:
    query = signed_query(FAKE_SECRET, 1700000000000)
    base, signature = query.rsplit("&signature=", 1)
    assert base == "timestamp=1700000000000&recvWindow=5000"
    assert signature == hmac.new(FAKE_SECRET.encode(), base.encode(), hashlib.sha256).hexdigest()


def test_request_goes_to_testnet_with_key_header_only() -> None:
    seen: list[urllib.request.Request] = []
    fetch_account(FAKE_KEY, FAKE_SECRET, opener=opener_returning(SAFE, seen), clock=lambda: 1.0)
    assert seen[0].full_url.startswith(f"{TESTNET_HOST}/api/v3/account?timestamp=1000&")
    assert seen[0].get_header("X-mbx-apikey") == FAKE_KEY
    assert FAKE_SECRET not in seen[0].full_url


def test_safe_testnet_key_is_accepted(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(ENV, opener=opener_returning(SAFE, [])) == 0
    out = capsys.readouterr()
    assert "ACCEPTED" in out.out
    assert FAKE_KEY not in out.out + out.err
    assert FAKE_SECRET not in out.out + out.err


@pytest.mark.parametrize(
    "body",
    [
        {**SAFE, "canWithdraw": True},
        {**SAFE, "permissions": ["SPOT", "MARGIN"]},
        {**SAFE, "canTrade": False},
        {"permissions": ["SPOT"]},
        [],
    ],
)
def test_unsafe_or_unreadable_accounts_are_refused(
    body: object, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(ENV, opener=opener_returning(body, [])) == 1
    assert "REFUSED" in capsys.readouterr().err


def test_missing_key_and_network_errors_fail_closed(capsys: pytest.CaptureFixture[str]) -> None:
    assert main({}) == 1

    def failing(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        raise urllib.error.URLError(f"boom {request.full_url}")

    assert main(ENV, opener=failing) == 1
    err = capsys.readouterr().err
    assert "URLError" in err
    assert "signature" not in err


def test_missing_env_message_is_unchanged(capsys: pytest.CaptureFixture[str]) -> None:
    """Issue #29: the message became a literal; its text must not change."""
    assert main({}) == 1
    assert capsys.readouterr().err == (
        "REFUSED: set BINANCE_TESTNET_API_KEY and BINANCE_TESTNET_API_SECRET (testnet key only)\n"
    )


def test_missing_env_message_never_contains_a_value(capsys: pytest.CaptureFixture[str]) -> None:
    assert main({"BINANCE_TESTNET_API_SECRET": FAKE_SECRET}) == 1
    assert FAKE_SECRET not in capsys.readouterr().err
