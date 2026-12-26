"""S4-09 / TD-21 (A1.3): ``POST /v1/halt-check`` without a database: authentication, the body
rules, and fail-closed answers. The database cases are in ``test_halt_check_db.py``."""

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
PATH = "/v1/halt-check"
ACCOUNT = str(uuid.uuid4())
REQUEST = str(uuid.uuid4())  # TD-36: every halt check carries a fresh request id


def body(account: object = ACCOUNT, request_id: object = REQUEST, **extra: Any) -> bytes:
    return json.dumps({"account_id": account, "request_id": request_id, **extra}).encode()


def old_body(account: object = ACCOUNT) -> bytes:
    """The S4-09 shape before TD-36: no request id."""
    return json.dumps({"account_id": account}).encode()


def post(raw: bytes, headers: dict[str, str] | None = None, *, at: int = NOW) -> tuple[int, Any]:
    app = create_app(None, TEST_KEY, clock=lambda: NOW)
    signed = (
        headers
        if headers is not None
        else auth.signed_headers(TEST_KEY, "POST", PATH, raw, now=lambda: at)
    )
    with TestClient(app) as client:
        answer = client.post(PATH, content=raw, headers=signed)
    return answer.status_code, answer.json()


async def _active(*_: object) -> bool:
    """TD-38 K-4: the account status is read in single-key mode too; active here."""
    return True


@pytest.fixture
def halt_reads(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Replaces the halt read; records the account each call asked about."""
    seen: list[object] = []
    state: dict[str, Halt | None] = {"halt": Halt(False, None, False, None)}

    async def fake(_engine: object, account_id: object) -> Halt | None:
        seen.append(account_id)
        return state["halt"]

    monkeypatch.setattr(risk_app, "_halt_of", fake)
    monkeypatch.setattr(risk_app, "_account_active", _active)  # TD-38 K-4
    seen.append(state)  # the first element lets a test change the answer
    return seen


def answer_with(halt_reads: list[object], halt: Halt | None) -> None:
    halt_reads[0]["halt"] = halt  # type: ignore[index]


def test_a_clear_halt_is_200_not_halted(halt_reads: list[object]) -> None:
    assert post(body()) == (200, {"halted": False, "reasons": [], "request_id": REQUEST})
    assert halt_reads[1:] == [uuid.UUID(ACCOUNT)]


@pytest.mark.parametrize(
    ("halt", "reasons"),
    [
        (Halt(True, "L2", False, None), ["account_halt:L2"]),
        (Halt(False, None, True, "L1"), ["platform_halt:L1"]),
        (Halt(True, "L1", True, "L2"), ["platform_halt:L2", "account_halt:L1"]),
        (Halt(True, "weird", False, None), ["account_halt:unknown"]),  # fixed words only
    ],
)
def test_a_halt_is_200_halted_with_fixed_words(
    halt_reads: list[object], halt: Halt, reasons: list[str]
) -> None:
    answer_with(halt_reads, halt)
    assert post(body()) == (200, {"halted": True, "reasons": reasons, "request_id": REQUEST})


def test_an_unreadable_halt_is_503_halt_unknown(halt_reads: list[object]) -> None:
    answer_with(halt_reads, None)
    assert post(body()) == (503, {"halted": True, "reasons": ["halt_unknown"]})


def test_without_a_database_the_halt_is_unknown() -> None:
    assert post(body()) == (503, {"halted": True, "reasons": ["halt_unknown"]})


def test_an_error_while_reading_is_503_halt_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(*_: object) -> Halt:
        raise RuntimeError("boom")

    monkeypatch.setattr(risk_app, "_halt_of", broken)
    assert post(body()) == (503, {"halted": True, "reasons": ["halt_unknown"]})


def test_an_unsigned_request_is_401_and_reads_nothing(halt_reads: list[object]) -> None:
    assert post(body(), headers={}) == (401, {"halted": True, "reasons": ["unauthenticated"]})
    assert halt_reads[1:] == []


def test_a_request_signed_with_another_key_is_401(halt_reads: list[object]) -> None:
    raw = body()
    wrong = auth.signed_headers(b"x" * 40, "POST", PATH, raw, now=lambda: NOW)
    assert post(raw, headers=wrong)[0] == 401
    assert halt_reads[1:] == []


def test_a_replay_outside_the_window_is_refused(halt_reads: list[object]) -> None:
    status, out = post(body(), at=NOW - auth.MAX_SKEW_SECONDS - 1)
    assert (status, out) == (401, {"halted": True, "reasons": ["unauthenticated"]})
    assert halt_reads[1:] == []


def test_an_approval_signature_cannot_be_used_for_a_halt_check(halt_reads: list[object]) -> None:
    raw = body()
    other_path = auth.signed_headers(TEST_KEY, "POST", "/v1/approvals", raw, now=lambda: NOW)
    assert post(raw, headers=other_path)[0] == 401


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        b"[]",
        json.dumps({}).encode(),
        body("not-a-uuid"),
        body(ACCOUNT.upper()),  # TD-30: canonical lower-case only
        body("00000000-0000-0000-0000-000000000000"),
        body(ACCOUNT, extra="x"),
        b'{"account_id": "%s", "account_id": "%s", "request_id": "%s"}'
        % (ACCOUNT.encode(), str(uuid.uuid4()).encode(), REQUEST.encode()),
        # TD-36 (#267): the old shape and every bad request id
        old_body(),
        body(ACCOUNT, "not-a-uuid"),
        body(ACCOUNT, REQUEST.upper()),
        body(ACCOUNT, "00000000-0000-0000-0000-000000000000"),
        body(ACCOUNT, None),
        body(ACCOUNT, 7),
        b'{"account_id": "%s", "request_id": "%s", "request_id": "%s"}'
        % (ACCOUNT.encode(), REQUEST.encode(), str(uuid.uuid4()).encode()),
    ],
)
def test_an_invalid_body_is_400_halted(halt_reads: list[object], raw: bytes) -> None:
    assert post(raw) == (400, {"halted": True, "reasons": ["invalid_request", "malformed_body"]})
    assert halt_reads[1:] == []


def test_an_oversized_body_is_413_before_the_signature(halt_reads: list[object]) -> None:
    raw = b" " * (MAX_BODY_BYTES + 1)
    assert post(raw, headers={})[0] == 413
    assert halt_reads[1:] == []


def test_a_recursion_error_in_the_parser_is_400_invalid_request(
    halt_reads: list[object], monkeypatch: pytest.MonkeyPatch
) -> None:
    """TD-34 (#262): a body nested deeply enough to exhaust the JSON decoder (possible within the
    limit on Windows CPython) is refused as invalid, never 503 and never a halt read. Forced here
    on every platform."""
    raw = b"[" * 64 + b"]" * 64
    real = json.loads

    def exhausted(data: Any, *args: Any, **kwargs: Any) -> Any:
        if data == raw:
            raise RecursionError("maximum recursion depth exceeded")
        return real(data, *args, **kwargs)

    monkeypatch.setattr(json, "loads", exhausted)
    assert post(raw) == (400, {"halted": True, "reasons": ["invalid_request", "malformed_body"]})
    assert halt_reads[1:] == []


def test_td36_the_answer_echoes_each_requests_own_id(halt_reads: list[object]) -> None:
    first, second = str(uuid.uuid4()), str(uuid.uuid4())
    assert post(body(request_id=first))[1]["request_id"] == first
    assert post(body(request_id=second))[1]["request_id"] == second


def test_td36_two_same_second_checks_carry_different_signatures() -> None:
    """The replay N1 closed: with a request id in the signed body, two checks for the same
    account in the same second no longer have the same request signature."""
    one = auth.signed_headers(
        TEST_KEY, "POST", PATH, body(request_id=str(uuid.uuid4())), now=lambda: NOW
    )
    two = auth.signed_headers(
        TEST_KEY, "POST", PATH, body(request_id=str(uuid.uuid4())), now=lambda: NOW
    )
    assert one["x-risk-timestamp"] == two["x-risk-timestamp"]
    assert one["x-risk-signature"] != two["x-risk-signature"]
