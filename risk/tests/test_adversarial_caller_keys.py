"""S4-14 Part C (#72): adversarial tests for the per-account caller keys (TD-33) and the halt
check's request id (TD-36), against the risk service without a database.

Each test names a GOAL and shows that it fails. The halt read is a spy, so "account B's state was
never read for A's key" is asserted directly, not inferred from the answer.
Every key here is a throwaway generated per test run.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from riskengine import app as risk_app
from riskengine import auth
from riskengine.app import create_app
from riskengine.halt import Halt
from test_caller_keys import KEY_A, KEY_B, KEYS, NOW, PATHS, SHARED, A, B, body_for, halt_body


@pytest.fixture(autouse=True)
def halt_reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every account whose halt was read. Both accounts are active and not halted, so only the
    controls under test can refuse."""
    seen: list[str] = []

    async def halt_of(_engine: object, account_id: object) -> Halt:
        seen.append(str(account_id))
        return Halt(False, None, False, None)

    async def active(*_: object) -> bool:
        return True

    monkeypatch.setattr(risk_app, "_halt_of", halt_of)
    monkeypatch.setattr(risk_app, "_account_active", active)
    return seen


def send(path: str, body: bytes, headers: Any) -> Any:
    app = create_app(None, SHARED, key_map=KEYS, clock=lambda: NOW)
    with TestClient(app) as client:
        return client.post(path, content=body, headers=headers)


def as_a(path: str, body: bytes) -> dict[str, str]:
    return auth.signed_headers(KEY_A.encode(), "POST", path, body, now=lambda: NOW, key_id="bot-a")


# GOAL: act for another account by writing its id differently -----------------------------------

NOTATIONS: dict[str, Callable[[str], object]] = {
    "upper case": str.upper,
    "no dashes": lambda a: a.replace("-", ""),
    "braces": lambda a: "{" + a + "}",
    "urn": lambda a: "urn:uuid:" + a,
    "trailing space": lambda a: a + " ",
    "newline": lambda a: a + "\n",
    "list": lambda a: [a],
    "object": lambda a: {"id": a},
}


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("notation", NOTATIONS)
def test_another_notation_of_an_account_never_reaches_it(
    path: str, notation: str, halt_reads: list[str]
) -> None:
    """GOAL: get past the key-to-account match with an id that only a later step normalises."""
    body = json.loads(body_for(path, B))
    body["account_id"] = NOTATIONS[notation](B)
    raw = json.dumps(body).encode()
    answer = send(path, raw, as_a(path, raw))
    out = answer.json()
    assert out.get("halted") is True or out.get("decision") == "refuse"
    assert halt_reads == []


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("first", [A, B])
def test_an_account_named_twice_never_reaches_either(
    path: str, first: str, halt_reads: list[str]
) -> None:
    """GOAL: name the key's own account for the check and another for the decision."""
    second = B if first == A else A
    raw = body_for(path, first)
    raw = raw[:-1] + b', "account_id": "' + second.encode() + b'"}'
    out = send(path, raw, as_a(path, raw)).json()
    assert out.get("halted") is True or out.get("decision") == "refuse"
    assert halt_reads == []


# GOAL: act for another account through the key id ------------------------------------------------


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("order", [("bot-a", "bot-b"), ("bot-b", "bot-a")])
def test_two_key_ids_never_act_for_the_other_account(
    path: str, order: tuple[str, str], halt_reads: list[str]
) -> None:
    """GOAL: send two key-id headers, hoping one is verified and the other names the account."""
    raw = body_for(path, B)
    signed = as_a(path, raw)
    others = [(k, v) for k, v in signed.items() if k != auth.KEY_ID_HEADER]
    answer = send(path, raw, others + [(auth.KEY_ID_HEADER, key_id) for key_id in order])
    assert answer.status_code in (401, 403)
    assert halt_reads == []


# GOAL: move a captured request to another endpoint or account ------------------------------------


def test_a_captured_halt_check_cannot_be_turned_on_another_account(halt_reads: list[str]) -> None:
    """GOAL: keep A's signature and rewrite only the account, or only the request id."""
    path = "/v1/halt-check"
    raw = halt_body(A)
    headers = as_a(path, raw)
    assert send(path, raw, headers).status_code == 200
    assert halt_reads == [A]  # the control: the untouched request is answered, for A only
    sent = json.loads(raw)
    for change in ({"account_id": B}, {"request_id": str(uuid.uuid4())}):
        assert send(path, json.dumps({**sent, **change}).encode(), headers).status_code == 401
    assert halt_reads == [A]


def test_the_echoed_id_is_always_the_signed_one(halt_reads: list[str]) -> None:
    """GOAL: obtain a "not halted" answer that a different check would accept. The echo is the
    signed request's own id, and the answer verifies only with that caller's key."""
    path = "/v1/halt-check"
    raw = halt_body(A)
    headers = as_a(path, raw)
    answer = send(path, raw, headers)
    assert answer.json()["request_id"] == json.loads(raw)["request_id"]
    given = answer.headers[auth.RESPONSE_SIGNATURE_HEADER]
    signature = headers[auth.SIGNATURE_HEADER]
    assert given == auth.response_signature(KEY_A.encode(), path, signature, answer.content)
    assert given != auth.response_signature(KEY_B.encode(), path, signature, answer.content)
    assert halt_reads == [A]
