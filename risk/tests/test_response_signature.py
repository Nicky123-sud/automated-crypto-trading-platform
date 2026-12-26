"""S4-09 F1: every answer of ``/v1/approvals`` and ``/v1/halt-check`` is signed, refusals and
errors included, with the current key and bound to the request it answers (contract v1, additive
header ``X-Risk-Response-Signature``). No database: the answers here are the ones that need none."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY
from riskengine import app as risk_app
from riskengine import auth
from riskengine.app import MAX_BODY_BYTES, create_app
from riskengine.halt import Halt

NOW = 1_800_000_000
PREVIOUS = b"p" * 40
ACCOUNT = str(uuid.uuid4())
VALID_APPROVAL = json.dumps(
    {
        "request_id": str(uuid.uuid4()),
        "account_id": ACCOUNT,
        "strategy": "signal_with_stop",
        "config_version": "v1.0.0",
        "symbol": "BTC/USDT",
        "side": "buy",
        "entry_price": "100.00000000",
        "stop_price": "98.00000000",
        "signal_ts": "2026-12-14T12:00:00+00:00",
    }
).encode()
HALT_BODY = json.dumps({"account_id": ACCOUNT, "request_id": str(uuid.uuid4())}).encode()  # TD-36


def send(path: str, raw: bytes, headers: dict[str, str]) -> Any:
    app = create_app(None, TEST_KEY, previous_key=PREVIOUS, clock=lambda: NOW)
    with TestClient(app) as client:
        return client.post(path, content=raw, headers=headers)


def signed(path: str, raw: bytes, key: bytes = TEST_KEY) -> dict[str, str]:
    return auth.signed_headers(key, "POST", path, raw, now=lambda: NOW)


def assert_signed_for(answer: Any, path: str, request_signature: str) -> None:
    found = answer.headers.get_list(auth.RESPONSE_SIGNATURE_HEADER)
    assert found == [auth.response_signature(TEST_KEY, path, request_signature, answer.content)], (
        answer.status_code
    )


async def _active(*_: object) -> bool:
    """TD-38 K-4: the account status is read in single-key mode too; active here."""
    return True


@pytest.fixture
def clear_halt(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(_engine: object, _account: object) -> Halt:
        return Halt(False, None, False, None)

    monkeypatch.setattr(risk_app, "_halt_of", fake)
    monkeypatch.setattr(risk_app, "_account_active", _active)  # TD-38 K-4


CASES = [
    # (path, body, headers builder, expected status)
    ("/v1/halt-check", HALT_BODY, "signed", 503),  # no database: halt_unknown
    ("/v1/halt-check", b'{"account_id": "nope"}', "signed", 400),
    ("/v1/halt-check", HALT_BODY, "wrong_key", 401),
    ("/v1/halt-check", HALT_BODY, "unsigned", 401),
    ("/v1/halt-check", b"x" * (MAX_BODY_BYTES + 1), "unsigned", 413),
    ("/v1/approvals", VALID_APPROVAL, "signed", 503),  # no database: not recorded
    ("/v1/approvals", b"not json", "signed", 200),  # a refusal
    ("/v1/approvals", VALID_APPROVAL, "wrong_key", 401),
    ("/v1/approvals", VALID_APPROVAL, "unsigned", 401),
    ("/v1/approvals", b"x" * (MAX_BODY_BYTES + 1), "unsigned", 413),
]


def headers_for(kind: str, path: str, raw: bytes) -> dict[str, str]:
    if kind == "signed":
        return signed(path, raw)
    if kind == "wrong_key":
        return signed(path, raw, b"w" * 40)
    return {}


@pytest.mark.parametrize(("path", "raw", "kind", "status"), CASES)
def test_every_answer_is_signed_and_bound_to_its_request(
    path: str, raw: bytes, kind: str, status: int
) -> None:
    headers = headers_for(kind, path, raw)
    answer = send(path, raw, headers)
    assert answer.status_code == status
    assert_signed_for(answer, path, headers.get(auth.SIGNATURE_HEADER, ""))


def test_a_clear_halt_answer_is_signed(clear_halt: None) -> None:
    headers = signed("/v1/halt-check", HALT_BODY)
    answer = send("/v1/halt-check", HALT_BODY, headers)
    expected = {"halted": False, "reasons": [], "request_id": json.loads(HALT_BODY)["request_id"]}
    assert (answer.status_code, answer.json()) == (200, expected)  # TD-36: the id is echoed
    assert_signed_for(answer, "/v1/halt-check", headers[auth.SIGNATURE_HEADER])


def test_answers_to_different_requests_have_different_signatures(clear_halt: None) -> None:
    """Same body, another second: another request signature, so another answer signature."""
    path = "/v1/halt-check"
    first = send(path, HALT_BODY, signed(path, HALT_BODY))
    later = auth.signed_headers(TEST_KEY, "POST", path, HALT_BODY, now=lambda: NOW + 1)
    second = send(path, HALT_BODY, later)
    assert first.content == second.content
    name = auth.RESPONSE_SIGNATURE_HEADER
    assert first.headers[name] != second.headers[name]


def test_a_request_signed_with_the_previous_key_is_answered_with_the_current_key(
    clear_halt: None,
) -> None:
    path = "/v1/halt-check"
    headers = signed(path, HALT_BODY, PREVIOUS)
    answer = send(path, HALT_BODY, headers)
    assert answer.status_code == 200
    assert_signed_for(answer, path, headers[auth.SIGNATURE_HEADER])  # TEST_KEY, the current one


def test_health_and_ready_are_not_signed() -> None:
    app = create_app(None, TEST_KEY, clock=lambda: NOW)
    with TestClient(app) as client:
        for path in ("/health", "/ready"):
            assert auth.RESPONSE_SIGNATURE_HEADER not in client.get(path).headers
