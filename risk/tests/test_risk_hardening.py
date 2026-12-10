"""TD-18 (#214), TD-19 (#215), TD-20 (#216): risk-service hardening, without a database.

- TD-18: no request makes the service read more than ``MAX_BODY_BYTES`` (plus one transport
  chunk), before the signature is checked: a correct, a false and a missing ``Content-Length``.
- TD-19: no refusal answer carries an approval id, on every refusal path.
- TD-20: the previous key is accepted (and counted) during a rotation, never otherwise; bad
  previous keys stop the service from starting; no key appears in an error.
"""

from __future__ import annotations

import asyncio
import json
import secrets
from collections.abc import MutableMapping
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY, signing_client
from riskengine import auth
from riskengine.app import MAX_BODY_BYTES, create_app, create_app_from_env

NOW = 1_800_000_000
PATH = "/v1/approvals"
CHUNK = 4096


def padded(size: int) -> bytes:
    """A JSON object of exactly ``size`` bytes (valid JSON, invalid as a request)."""
    shell = b'{"pad": ""}'
    return b'{"pad": "' + b"x" * (size - len(shell)) + b'"}'


def call(app: FastAPI, body: bytes, headers: dict[str, str]) -> tuple[int, dict[str, Any], int]:
    """Send ``body`` in CHUNK-sized ASGI messages; return status, answer and bytes consumed."""
    parts = [body[i : i + CHUNK] for i in range(0, len(body), CHUNK)] or [b""]
    consumed = 0
    sent: list[MutableMapping[str, Any]] = []

    async def receive() -> dict[str, Any]:
        nonlocal consumed
        if not parts:
            return {"type": "http.disconnect"}
        part = parts.pop(0)
        consumed += len(part)
        return {"type": "http.request", "body": part, "more_body": bool(parts)}

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": PATH,
        "raw_path": PATH.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": ("127.0.0.1", 1),
        "server": ("127.0.0.1", 8100),
    }
    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    payload = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], json.loads(payload), consumed


def signed(body: bytes) -> dict[str, str]:
    return {"content-type": "application/json"} | auth.signed_headers(
        TEST_KEY, "POST", PATH, body, now=lambda: NOW
    )


@pytest.fixture
def app() -> FastAPI:
    return create_app(None, TEST_KEY, clock=lambda: NOW)


# TD-18 --------------------------------------------------------------------------------------------


def test_a_body_of_exactly_the_limit_is_read_and_decided(app: FastAPI) -> None:
    body = padded(MAX_BODY_BYTES)
    assert len(body) == MAX_BODY_BYTES
    status, answer, _ = call(app, body, signed(body) | {"content-length": str(len(body))})
    assert status == 200  # read in full and decided (refused as an invalid request)
    assert answer["decision"] == "refuse" and answer["reasons"][0] == "invalid_request"
    assert "body_too_large" not in answer["reasons"]


def test_a_correct_content_length_over_the_limit_is_refused_without_reading(app: FastAPI) -> None:
    body = padded(MAX_BODY_BYTES + 1)
    status, answer, consumed = call(app, body, signed(body) | {"content-length": str(len(body))})
    assert status == 413
    assert answer["reasons"] == ["invalid_request", "body_too_large"]
    assert consumed == 0


def test_a_false_content_length_stops_reading_at_the_limit(app: FastAPI) -> None:
    body = b"x" * (10 * MAX_BODY_BYTES)
    status, answer, consumed = call(app, body, signed(body) | {"content-length": "100"})
    assert status == 413 and answer["reasons"][-1] == "body_too_large"
    assert consumed <= MAX_BODY_BYTES + CHUNK


def test_a_chunked_body_without_content_length_stops_at_the_limit(app: FastAPI) -> None:
    body = b"x" * (64 * MAX_BODY_BYTES)  # 1 MiB
    status, _, consumed = call(app, body, signed(body) | {"transfer-encoding": "chunked"})
    assert status == 413
    assert consumed <= MAX_BODY_BYTES + CHUNK


def test_the_limit_applies_before_the_signature(app: FastAPI) -> None:
    body = b"x" * (4 * MAX_BODY_BYTES)
    status, answer, consumed = call(app, body, {"content-type": "application/json"})
    assert status == 413 and answer["reasons"][-1] == "body_too_large"  # not 401: never read
    assert consumed <= MAX_BODY_BYTES + CHUNK
    assert app.state.auth_failures == {}  # the signature was never even looked at
    assert app.state.too_large == 1


def test_an_unreadable_content_length_is_refused_without_reading(app: FastAPI) -> None:
    status, _, consumed = call(app, b"{}", signed(b"{}") | {"content-length": "abc"})
    assert status == 413 and consumed == 0


def test_through_the_http_client_one_byte_over_is_413() -> None:
    client = signing_client(create_app(None, TEST_KEY))  # real clock on both sides
    over = client.post(
        PATH, content=padded(MAX_BODY_BYTES + 1), headers={"content-type": "application/json"}
    )
    at = client.post(
        PATH, content=padded(MAX_BODY_BYTES), headers={"content-type": "application/json"}
    )
    assert (over.status_code, at.status_code) == (413, 200)


# TD-19 --------------------------------------------------------------------------------------------


def test_no_refusal_path_without_a_database_carries_an_approval_id() -> None:
    app = create_app(None, TEST_KEY)  # real clock on both sides
    client = signing_client(app)
    unsigned = TestClient(app)
    answers = [
        unsigned.post(PATH, json={}),  # 401 unauthenticated
        client.post(PATH, content=b"not json", headers={"content-type": "application/json"}),
        client.post(PATH, json={"account_id": "nope"}),  # invalid, unrecorded
        client.post(
            PATH, content=padded(MAX_BODY_BYTES + 1), headers={"content-type": "application/json"}
        ),  # 413
        client.post(
            PATH,
            json={
                "account_id": "8b0c2f1e-1111-4222-8333-944455556666",
                "request_id": "8b0c2f1e-1111-4222-8333-944455556667",
            },
        ),
    ]
    statuses = [a.status_code for a in answers]
    assert 401 in statuses and 413 in statuses
    for answer in answers:
        out = answer.json()
        assert out["decision"] == "refuse"
        assert out["approval_id"] is None, (answer.status_code, out["reasons"])


# TD-20 --------------------------------------------------------------------------------------------

NEW = secrets.token_urlsafe(32).encode()


def _incoming(key: bytes, body: bytes = b"{}") -> auth.Incoming:
    return auth.Incoming(
        "POST", PATH, auth.signed_headers(key, "POST", PATH, body, now=lambda: NOW), body
    )


def test_the_current_and_the_previous_key_are_accepted_and_neither_other_is() -> None:
    other = secrets.token_urlsafe(32).encode()
    assert auth.authenticate(NEW, _incoming(NEW), previous=TEST_KEY, now=lambda: NOW) == (
        None,
        False,
    )
    assert auth.authenticate(NEW, _incoming(TEST_KEY), previous=TEST_KEY, now=lambda: NOW) == (
        None,
        True,
    )
    assert auth.authenticate(NEW, _incoming(other), previous=TEST_KEY, now=lambda: NOW) == (
        "bad_signature",
        False,
    )


def test_without_a_previous_key_only_the_current_key_is_accepted() -> None:
    assert auth.authenticate(NEW, _incoming(TEST_KEY), now=lambda: NOW) == ("bad_signature", False)


def test_freshness_applies_to_the_previous_key_too() -> None:
    stale = _incoming(TEST_KEY)
    later = NOW + auth.MAX_SKEW_SECONDS + 1
    assert auth.authenticate(NEW, stale, previous=TEST_KEY, now=lambda: later) == ("stale", False)


def test_the_service_counts_previous_key_use_and_refuses_unknown_keys() -> None:
    app = create_app(None, NEW, previous_key=TEST_KEY)  # real clock on both sides
    old_caller = signing_client(app, key=TEST_KEY)
    new_caller = signing_client(app, key=NEW)
    stranger = signing_client(app, key=secrets.token_urlsafe(32).encode())
    assert old_caller.post(PATH, json={}).status_code == 200
    assert new_caller.post(PATH, json={}).status_code == 200
    assert stranger.post(PATH, json={}).status_code == 401
    assert app.state.previous_key_uses == 1


@pytest.mark.parametrize(
    ("previous", "message"),
    [("short", "at least"), ("same", "differ")],
)
def test_a_bad_previous_key_stops_the_service_from_starting(previous: str, message: str) -> None:
    current = secrets.token_urlsafe(32)
    value = current if previous == "same" else "x" * 10
    env = {auth.KEY_ENV: current, auth.PREVIOUS_KEY_ENV: value}
    with pytest.raises(auth.ServiceKeyError, match=message) as refused:
        auth.previous_key_from_env(env, current.encode())
    assert current not in str(refused.value) and value not in str(refused.value)
    with pytest.raises(auth.ServiceKeyError):
        create_app(None, current.encode(), previous_key=value.encode())


def test_an_unset_or_empty_previous_key_means_no_rotation() -> None:
    assert auth.previous_key_from_env({}, NEW) is None
    assert auth.previous_key_from_env({auth.PREVIOUS_KEY_ENV: ""}, NEW) is None


def test_the_factory_reads_the_previous_key(monkeypatch: pytest.MonkeyPatch) -> None:
    current, previous = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    monkeypatch.setenv(auth.KEY_ENV, current)
    monkeypatch.setenv(auth.PREVIOUS_KEY_ENV, previous)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = create_app_from_env()
    caller = signing_client(app, key=previous.encode())
    assert caller.post(PATH, json={}).status_code == 200
    assert app.state.previous_key_uses == 1
