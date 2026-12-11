"""S4-14 Part A (#72): adversarial tests for the risk service's front door, without a database.

Written from an attacker's point of view: each test names a GOAL and shows that it fails. They
cover what is merged today (TD-17 caller authentication, TD-18 body bound, TD-19 no id on a
refusal, TD-20 rotation). Public repository: these tests show that attacks fail; they never
describe a working exploit.

The pipeline is replaced by a spy, so "the request never reached a decision" is asserted directly
(the spy's call count), not inferred from the answer.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY
from riskengine import app as risk_app
from riskengine import auth
from riskengine.app import MAX_BODY_BYTES, create_app

NOW = 1_800_000_000
PATH = "/v1/approvals"
OTHER_KEY = secrets.token_urlsafe(32).encode()
PREVIOUS_KEY = secrets.token_urlsafe(32).encode()


def body_of(**overrides: Any) -> bytes:
    fields: dict[str, Any] = {
        "request_id": str(uuid.uuid4()),
        "account_id": str(uuid.uuid4()),
        "strategy": "ema_rsi_trend",
        "config_version": "v1.0.0",
        "symbol": "ETH/USDT",
        "side": "buy",
        "entry_price": "3100.05",
        "stop_price": "3050.00",
        "signal_ts": "2026-12-09T00:00:00+00:00",
    }
    fields.update(overrides)
    return json.dumps(fields).encode()


def headers_for(
    key: bytes, body: bytes, *, method: str = "POST", path: str = PATH, ts: int = NOW
) -> dict[str, str]:
    return {
        "content-type": "application/json",
        auth.TIMESTAMP_HEADER: str(ts),
        auth.SIGNATURE_HEADER: auth.sign(key, method, path, ts, body),
    }


class Spy:
    """Stands in for the decision step: counts every request that got past authentication."""

    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, *_: object, **__: object) -> Any:
        self.calls += 1
        return risk_app._refusal(["spy"])


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> Spy:
    found = Spy()
    monkeypatch.setattr(risk_app, "_approve", found)
    return found


def service(*, previous: bytes | None = None) -> FastAPI:
    return create_app(None, TEST_KEY, previous_key=previous, clock=lambda: NOW)


def post(app: FastAPI, body: bytes, headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    with TestClient(app) as client:
        answer = client.post(PATH, content=body, headers=headers)
    return answer.status_code, answer.json()


def assert_unauthenticated(status: int, out: dict[str, Any]) -> None:
    assert status == 401
    assert out["decision"] == "refuse"
    assert out["reasons"] == ["unauthenticated"]
    assert out["approval_id"] is None
    assert out["quantity"] is None


# GOAL: get a decision without knowing the service key ------------------------------------------


def test_a_signature_made_with_another_key_is_refused(spy: Spy) -> None:
    """GOAL: sign with a guessed or stolen-elsewhere key."""
    body = body_of()
    assert_unauthenticated(*post(service(), body, headers_for(OTHER_KEY, body)))
    assert spy.calls == 0


def test_a_tampered_body_under_a_valid_signature_is_refused(spy: Spy) -> None:
    """GOAL: capture a signed request and change what it asks for (another account, pair or
    price) while keeping the signature."""
    original = json.loads(body_of())
    signed = json.dumps(original).encode()
    headers = headers_for(TEST_KEY, signed)
    for field, value in (
        ("account_id", str(uuid.uuid4())),
        ("symbol", "BTC/USDT"),
        ("entry_price", "1.00"),
        ("stop_price", "0.01"),
    ):
        tampered = json.dumps(original | {field: value}).encode()
        assert_unauthenticated(*post(service(), tampered, headers))
    # One appended byte (whitespace keeps it valid JSON) is enough to fail.
    assert_unauthenticated(*post(service(), signed + b" ", headers))
    assert spy.calls == 0


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", PATH), ("POST", "/v1/approvals/"), ("POST", "/v2/approvals"), ("PUT", PATH)],
)
def test_a_signature_for_another_method_or_path_is_refused(
    spy: Spy, method: str, path: str
) -> None:
    """GOAL: reuse a signature made for another endpoint or method on the approval endpoint."""
    body = body_of()
    assert_unauthenticated(
        *post(service(), body, headers_for(TEST_KEY, body, method=method, path=path))
    )
    assert spy.calls == 0


def test_a_moved_timestamp_under_the_old_signature_is_refused(spy: Spy) -> None:
    """GOAL: refresh an old capture by rewriting only its timestamp header."""
    body = body_of()
    headers = headers_for(TEST_KEY, body, ts=NOW - 3600)
    headers[auth.TIMESTAMP_HEADER] = str(NOW)
    assert_unauthenticated(*post(service(), body, headers))
    assert spy.calls == 0


@pytest.mark.parametrize("skew", [auth.MAX_SKEW_SECONDS + 1, -(auth.MAX_SKEW_SECONDS + 1), 86_400])
def test_a_correctly_signed_but_stale_or_future_request_is_refused(spy: Spy, skew: int) -> None:
    """GOAL: replay a capture after the window, or pre-sign one for later."""
    body = body_of()
    assert_unauthenticated(*post(service(), body, headers_for(TEST_KEY, body, ts=NOW + skew)))
    assert spy.calls == 0


@pytest.mark.parametrize(
    "mangle",
    [
        lambda h: h | {auth.SIGNATURE_HEADER: h[auth.SIGNATURE_HEADER].upper()},
        lambda h: h | {auth.SIGNATURE_HEADER: h[auth.SIGNATURE_HEADER][:-1]},
        lambda h: h | {auth.SIGNATURE_HEADER: h[auth.SIGNATURE_HEADER] + "0"},
        lambda h: h | {auth.SIGNATURE_HEADER: "0" * 64},
        lambda h: h | {auth.SIGNATURE_HEADER: ""},
        lambda h: h | {auth.TIMESTAMP_HEADER: f"{NOW}.0"},
        lambda h: h | {auth.TIMESTAMP_HEADER: f"+{NOW}"},
        lambda h: h | {auth.TIMESTAMP_HEADER: f" {NOW}"},
        lambda h: h | {auth.TIMESTAMP_HEADER: "9" * 40},
        lambda h: {k: v for k, v in h.items() if k != auth.SIGNATURE_HEADER},
        lambda h: {k: v for k, v in h.items() if k != auth.TIMESTAMP_HEADER},
    ],
    ids=[
        "upper-case-hex",
        "truncated",
        "extended",
        "all-zero",
        "empty",
        "fractional-ts",
        "signed-ts",
        "padded-ts",
        "huge-ts",
        "no-signature",
        "no-timestamp",
    ],
)
def test_malformed_authentication_headers_are_refused(spy: Spy, mangle: Any) -> None:
    """GOAL: slip past the check with an encoding trick or a missing header."""
    body = body_of()
    assert_unauthenticated(*post(service(), body, mangle(headers_for(TEST_KEY, body))))
    assert spy.calls == 0


def test_a_length_extension_style_forgery_is_refused(spy: Spy) -> None:
    """GOAL: build a signature from a plain SHA-256 of key and message (no HMAC)."""
    body = body_of()
    message = f"POST\n{PATH}\n{NOW}\n".encode() + body
    naive = hashlib.sha256(TEST_KEY + message).hexdigest()
    headers = headers_for(TEST_KEY, body) | {auth.SIGNATURE_HEADER: naive}
    assert_unauthenticated(*post(service(), body, headers))
    assert spy.calls == 0


def test_the_previous_key_is_refused_once_no_rotation_is_running(spy: Spy) -> None:
    """GOAL: keep using a rotated-out key after the overlap ended (TD-20)."""
    body = body_of()
    assert_unauthenticated(*post(service(), body, headers_for(PREVIOUS_KEY, body)))
    assert spy.calls == 0


def test_rotation_does_not_widen_the_window_for_the_previous_key(spy: Spy) -> None:
    """GOAL: use the rotation overlap to get a longer replay window."""
    app = service(previous=PREVIOUS_KEY)
    body = body_of()
    stale = headers_for(PREVIOUS_KEY, body, ts=NOW - auth.MAX_SKEW_SECONDS - 1)
    assert_unauthenticated(*post(app, body, stale))
    assert spy.calls == 0
    assert post(app, body, headers_for(PREVIOUS_KEY, body))[0] == 200  # control: inside it
    assert spy.calls == 1


def test_the_signature_comparison_is_constant_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """GOAL: recover the signature byte by byte from response timing. The check uses
    ``hmac.compare_digest``; this guards against someone replacing it with ``==``."""
    calls: list[tuple[object, object]] = []
    real = hmac.compare_digest

    def counting(a: Any, b: Any) -> bool:
        calls.append((a, b))
        return real(a, b)

    monkeypatch.setattr(hmac, "compare_digest", counting)
    body = body_of()
    incoming = auth.Incoming("POST", PATH, headers_for(OTHER_KEY, body), body)
    assert auth.verify(TEST_KEY, incoming, now=lambda: NOW) == "bad_signature"
    assert len(calls) == 1


# GOAL: make the service buffer or parse something it should not ------------------------------


@pytest.mark.parametrize(
    "length", ["-1", "1e9", "0x10", " 100", str(MAX_BODY_BYTES + 1), "99999999999999999999"]
)
def test_a_lying_or_odd_content_length_is_refused_before_authentication(
    spy: Spy, length: str
) -> None:
    """GOAL: confuse the body bound with a strange ``Content-Length``. Anything that is not a
    plain number within the limit is refused as too large, signed or not."""
    app = service()
    with TestClient(app) as client:
        answer = client.post(
            PATH,
            content=b"{}",
            headers={"content-length": length, "content-type": "application/json"},
        )
    assert answer.status_code == 413
    assert answer.json()["reasons"] == ["invalid_request", "body_too_large"]
    assert answer.json()["approval_id"] is None
    assert app.state.auth_failures == {}  # refused before the signature was even looked at
    assert spy.calls == 0
