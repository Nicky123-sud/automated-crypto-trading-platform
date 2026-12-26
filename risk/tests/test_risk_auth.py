"""TD-17: caller authentication of the risk service, without a database.

Every approval request must be signed with the service key over the method, path, timestamp and
exact body; anything else is a 401 refusal that records nothing (no database is reached)."""

from __future__ import annotations

import json
import secrets
import uuid
from typing import Any

import pytest
import structlog
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY
from riskengine import auth
from riskengine.app import create_app, create_app_from_env

NOW = 1_800_000_000
PATH = "/v1/approvals"


def body() -> bytes:
    return json.dumps(
        {
            "request_id": str(uuid.uuid4()),
            "account_id": str(uuid.uuid4()),
            "strategy": "ema_rsi_trend",
            "config_version": "v1.0.0",
            "symbol": "BTC/USDT",
            "side": "buy",
            "entry_price": "64000.10",
            "stop_price": "63000.00",
            "signal_ts": "2026-12-09T00:00:00+00:00",
        }
    ).encode()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(None, TEST_KEY, clock=lambda: NOW))


def post(client: TestClient, data: bytes, headers: dict[str, str]) -> Any:
    return client.post(PATH, content=data, headers={"Content-Type": "application/json", **headers})


def headers_for(
    data: bytes, *, key: bytes = TEST_KEY, at: int = NOW, path: str = PATH
) -> dict[str, str]:
    return auth.signed_headers(key, "POST", path, data, now=lambda: at)


def test_a_signed_request_reaches_the_pipeline(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from riskengine import app as app_module  # noqa: PLC0415 - patched for this test only

    async def active(*_: object) -> bool:  # TD-38 K-4: the status is read in this mode too
        return True

    monkeypatch.setattr(app_module, "_account_active", active)
    data = body()
    response = post(client, data, headers_for(data))
    # No database here: the signed request is decided (and refused) but cannot be recorded.
    assert response.status_code == 503
    assert response.json()["reasons"][-1] == "decision_not_recorded"


def unauthenticated(response: Any) -> None:
    assert response.status_code == 401
    out = response.json()
    assert (out["decision"], out["reasons"]) == ("refuse", ["unauthenticated"])
    assert out["approval_id"] is None and out["quantity"] is None


@pytest.mark.parametrize(
    "case",
    [
        "missing_both",
        "missing_signature",
        "missing_timestamp",
        "wrong_key",
        "altered_body",
        "altered_path",
        "stale",
        "future",
        "malformed_timestamp",
        "malformed_signature",
        "upper_case_signature",
    ],
)
def test_anything_but_a_valid_fresh_signature_is_a_401_refusal(
    client: TestClient, case: str
) -> None:
    data = body()
    good = headers_for(data)
    headers: dict[str, str] = {
        "missing_both": {},
        "missing_signature": {auth.TIMESTAMP_HEADER: good[auth.TIMESTAMP_HEADER]},
        "missing_timestamp": {auth.SIGNATURE_HEADER: good[auth.SIGNATURE_HEADER]},
        "wrong_key": headers_for(data, key=secrets.token_urlsafe(32).encode()),
        "altered_body": good,
        "altered_path": headers_for(data, path="/v1/other"),
        "stale": headers_for(data, at=NOW - auth.MAX_SKEW_SECONDS - 1),
        "future": headers_for(data, at=NOW + auth.MAX_SKEW_SECONDS + 1),
        "malformed_timestamp": {**good, auth.TIMESTAMP_HEADER: "-1"},
        "malformed_signature": {**good, auth.SIGNATURE_HEADER: "zz" * 32},
        "upper_case_signature": {
            **good,
            auth.SIGNATURE_HEADER: good[auth.SIGNATURE_HEADER].upper(),
        },
    }[case]
    sent = data.replace(b"64000.10", b"64000.11") if case == "altered_body" else data
    unauthenticated(post(client, sent, headers))


def test_the_window_edges_are_inclusive(client: TestClient) -> None:
    for skew in (-auth.MAX_SKEW_SECONDS, auth.MAX_SKEW_SECONDS):
        data = body()
        assert post(client, data, headers_for(data, at=NOW + skew)).status_code == 503


def test_failures_are_counted_and_logged_without_body_signature_or_key(client: TestClient) -> None:
    data = body()
    headers = headers_for(data, key=secrets.token_urlsafe(32).encode())
    with structlog.testing.capture_logs() as logs:
        response = post(client, data, headers)
        post(client, data, {})
    unauthenticated(response)
    assert client.app.state.auth_failures == {"bad_signature": 1, "missing": 1}  # type: ignore[attr-defined]
    text = json.dumps(logs) + response.text
    for secret in (TEST_KEY.decode(), headers[auth.SIGNATURE_HEADER], data.decode()[:40]):
        assert secret not in text
    assert [e["reason"] for e in logs if e["event"] == "approval_unauthenticated"] == [
        "bad_signature",
        "missing",
    ]


def test_health_and_ready_stay_open(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503  # no database, but not 401


def test_the_service_does_not_start_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(auth.KEY_ENV, raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(auth.ServiceKeyError) as raised:
        create_app_from_env()
    short = "x" * (auth.MIN_KEY_LENGTH - 1)
    monkeypatch.setenv(auth.KEY_ENV, short)
    with pytest.raises(auth.ServiceKeyError) as too_short:
        create_app_from_env()
    assert short not in str(too_short.value) and auth.KEY_ENV in str(raised.value)
    with pytest.raises(auth.ServiceKeyError):
        create_app(None, b"short")


def test_the_service_starts_with_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(auth.KEY_ENV, TEST_KEY.decode())
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert create_app_from_env().state.auth_failures == {}


def test_sign_and_verify_agree() -> None:
    data = body()
    incoming = auth.Incoming("POST", PATH, headers_for(data), data)
    assert auth.verify(TEST_KEY, incoming, now=lambda: NOW) is None
    assert auth.verify(TEST_KEY, incoming, now=lambda: NOW + 31) == "stale"
