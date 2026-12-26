"""TD-30 (#245): the approval contract accepts only its documented notations.

Positive (every documented form), negative (each other notation), boundary (the digit limits) and
adversarial cases through the service (no database: the decision step is never reached for a
refused notation, and a refusal keeps TD-19's shape).
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from risk_signing import TEST_KEY, signing_client
from riskengine import app as risk_app
from riskengine import pipeline
from riskengine.app import MAX_BODY_BYTES, create_app
from riskengine.contracts import ApprovalRequest, canonical_uuid

PATH = "/v1/approvals"


def body(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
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
    fields.update(overrides)
    return fields


def refused_field(**override: Any) -> set[str]:
    with pytest.raises(ValidationError) as raised:
        ApprovalRequest.model_validate(body(**override))
    return {str(e["loc"][0]) for e in raised.value.errors()}


def digits(base: int, text: str) -> str:
    """``text`` (ASCII digits and dots) with its digits moved to another Unicode digit block."""
    return "".join(chr(base + int(c)) if c.isdigit() else c for c in text)


# Money --------------------------------------------------------------------------------------------

ACCEPTED_MONEY = [
    "1",
    "0.5",
    "3100.050",  # trailing zeros are the same value (store compares as Decimal)
    "64000.10",
    "0.000000000000000001",  # the smallest: 18 fractional digits
    "9" * 20,  # 20 integer digits
    "9" * 20 + "." + "9" * 18,  # both limits at once
    "10",
    "100.0",
]


@pytest.mark.parametrize("value", ACCEPTED_MONEY)
def test_every_documented_money_form_is_accepted(value: str) -> None:
    parsed = ApprovalRequest.model_validate(body(entry_price=value, stop_price=value))
    assert parsed.entry_price == value


REFUSED_MONEY = [
    digits(0xFF10, "3100.05"),  # full-width
    digits(0x0660, "3100.05"),  # Arabic-Indic
    digits(0x06F0, "3100.05"),  # extended Arabic-Indic
    digits(0x0966, "3100.05"),  # Devanagari
    "3100." + digits(0xFF10, "05"),  # only the fraction non-ASCII
    "3" + digits(0xFF10, "100"),  # an ASCII first digit, then non-ASCII ones
    "3" + digits(0x0660, "100.05"),
    "0100",  # superfluous leading zero
    "01",
    "00.5",
    "+1",
    "-1",
    "1e3",
    "1E3",
    " 1",
    "1 ",
    "1\n",
    "1_000",
    "1,000",
    "1.",
    ".5",
    "0",
    "0.0",
    "0.000000000000000000",
    "1" * 21,  # 21 integer digits
    "1." + "1" * 19,  # 19 fractional digits
    "",
    "NaN",
    "Infinity",
    "0x10",
]


@pytest.mark.parametrize("value", REFUSED_MONEY)
def test_every_other_money_notation_is_refused(value: str) -> None:
    assert "entry_price" in refused_field(entry_price=value)
    assert "stop_price" in refused_field(stop_price=value)


@given(st.text(min_size=1, max_size=40).filter(lambda t: not t.isascii()))
def test_no_price_with_a_non_ascii_character_is_accepted(value: str) -> None:
    with pytest.raises(ValidationError):
        ApprovalRequest.model_validate(body(entry_price=value))


# The signal time ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-09T00:00:00+00:00",
        "2026-12-09T00:00:00Z",
        "2026-12-09T05:30:00+05:30",
        "2026-12-08T19:00:00-05:00",
        "2026-12-09T00:00:00.123456Z",
        "2026-12-09T00:00:00.1+14:00",
    ],
)
def test_every_documented_signal_time_is_accepted(value: str) -> None:
    parsed = ApprovalRequest.model_validate(body(signal_ts=value))
    assert parsed.signal_ts.tzinfo is not None


@pytest.mark.parametrize(
    "value",
    [
        1765000000,  # a Unix time as a JSON number
        1765000000.5,
        "1765000000",  # and as a numeric string
        "2026-12-09",
        "2026-12-09T00:00:00",  # no offset
        "2026-12-09t00:00:00z",
        "2026-12-09 00:00:00+00:00",
        "2026-12-09T00:00:00+0000",
        "2026-12-09T00:00+00:00",
        "2026-12-09T00:00:00.1234567Z",
        "2026-12-09T00:00:00+00:00\n",
        " 2026-12-09T00:00:00Z",
        digits(0xFF10, "2026-12-09") + "T00:00:00Z",
        "2026-13-01T00:00:00Z",  # the form is right, the date is not
        "2026-12-09T00:00:00+25:00",
        None,
        True,
    ],
)
def test_every_other_signal_time_is_refused(value: object) -> None:
    assert "signal_ts" in refused_field(signal_ts=value)


# Identifiers --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [str(uuid.uuid4()), str(uuid.uuid5(uuid.NAMESPACE_URL, "approval")), str(uuid.uuid1())],
)
def test_canonical_ids_are_accepted(value: str) -> None:
    parsed = ApprovalRequest.model_validate(body(request_id=value, account_id=value))
    assert str(parsed.request_id) == value == str(parsed.account_id)
    assert canonical_uuid(value) == uuid.UUID(value)


ONE = str(uuid.uuid4())
REFUSED_IDS: list[object] = [
    ONE.replace("-", ""),
    ONE.upper(),
    "{" + ONE + "}",
    "urn:uuid:" + ONE,
    uuid.UUID(ONE).int,
    "00000000-0000-0000-0000-000000000000",  # the nil UUID
    ONE + "\n",
    " " + ONE,
    ONE[:-1] + "g",
    digits(0xFF10, ONE),
    None,
]


@pytest.mark.parametrize("value", REFUSED_IDS)
def test_every_other_id_notation_is_refused(value: object) -> None:
    assert "request_id" in refused_field(request_id=value)
    assert "account_id" in refused_field(account_id=value)
    assert canonical_uuid(value) is None


# Through the service (no database) ----------------------------------------------------------------


class Spy:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, *_: object, **__: object) -> Any:
        self.calls += 1
        raise AssertionError("a refused notation must not reach a decision")


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> Spy:
    found = Spy()
    monkeypatch.setattr(risk_app, "decide_safely", found)
    return found


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    async def active(*_: object) -> bool:  # TD-38 K-4: read in single-key mode too
        return True

    monkeypatch.setattr(risk_app, "_account_active", active)
    return signing_client(create_app(None, TEST_KEY))


def assert_refusal(out: dict[str, Any]) -> None:
    assert out["decision"] == "refuse"
    assert out["approval_id"] is None and out["quantity"] is None
    assert out["client_order_id"] is None and out["risk_amount"] is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("entry_price", digits(0xFF10, "3100")),
        ("stop_price", "03050"),
        ("signal_ts", 1765000000),
        ("request_id", ONE.upper()),
    ],
)
def test_a_refused_notation_never_reaches_a_decision(
    client: TestClient, spy: Spy, field: str, value: object
) -> None:
    answer = client.post(PATH, json=body(**{field: value}))
    # Without a database a refusal with valid ids cannot be recorded (503); the database suite
    # shows the recorded 200. Either way the contract refused it and no decision step ran.
    assert answer.status_code in (200, 503)
    assert_refusal(answer.json())
    assert answer.json()["reasons"][0] == "invalid_request"
    assert f"invalid:{field}" in answer.json()["reasons"]
    assert spy.calls == 0


def test_a_duplicate_key_is_a_malformed_body(client: TestClient, spy: Spy) -> None:
    """GOAL: a reader that keeps the first value and one that keeps the last would see two
    different accounts. Neither is possible: the body is refused."""
    fields = body()
    other = str(uuid.uuid4())
    raw = json.dumps(fields)[:-1] + f', "account_id": "{other}"}}'
    answer = client.post(PATH, content=raw, headers={"content-type": "application/json"})
    assert answer.status_code == 200
    assert answer.json()["reasons"] == ["invalid_request", "malformed_body"]
    assert_refusal(answer.json())
    assert spy.calls == 0


def test_a_duplicate_key_inside_a_nested_object_is_malformed_too(
    client: TestClient, spy: Spy
) -> None:
    raw = json.dumps(body())[:-1] + ', "extra": {"a": 1, "a": 2}}'
    answer = client.post(PATH, content=raw, headers={"content-type": "application/json"})
    assert answer.json()["reasons"] == ["invalid_request", "malformed_body"]
    assert spy.calls == 0


@pytest.mark.parametrize("opener", ["[", '{"a":'])
def test_the_deepest_body_within_the_limit_is_a_malformed_body_not_an_error(
    client: TestClient, spy: Spy, opener: str
) -> None:
    """GOAL: exhaust the parser with nesting. The size bound (TD-18) keeps every document
    shallow enough to parse, and a document that is not an approval object is malformed."""
    closer = "]" if opener == "[" else "}"
    inner = "[]" if opener == "[" else "1"
    depth = (MAX_BODY_BYTES - len(inner)) // (len(opener) + 1)
    raw = opener * depth + inner + closer * depth
    assert len(raw) <= MAX_BODY_BYTES
    answer = client.post(PATH, content=raw, headers={"content-type": "application/json"})
    assert answer.status_code == 200  # parsed and refused; never 503 internal_error
    assert answer.json()["reasons"][0] == "invalid_request"
    assert_refusal(answer.json())
    assert spy.calls == 0


def test_a_recursion_error_in_the_parser_is_a_malformed_body_not_an_error(
    client: TestClient, spy: Spy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TD-34: on a CPython with a lower C recursion limit (Windows), the deepest body above
    exhausts the JSON decoder. Forced here on every platform: the parse raises RecursionError
    for this body, and the answer is the same 200 malformed-body refusal, never 503."""
    real = json.loads
    raw = "[" * 64 + "]" * 64

    def exhausted(data: Any, *args: Any, **kwargs: Any) -> Any:
        if data == raw.encode():
            raise RecursionError("maximum recursion depth exceeded while decoding a JSON array")
        return real(data, *args, **kwargs)

    monkeypatch.setattr(json, "loads", exhausted)  # the module riskengine.app parses with
    answer = client.post(PATH, content=raw, headers={"content-type": "application/json"})
    assert answer.status_code == 200
    assert answer.json()["reasons"] == ["invalid_request", "malformed_body"]
    assert_refusal(answer.json())
    assert spy.calls == 0


def test_a_valid_request_still_reaches_the_decision(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Control: the stricter contract still lets the documented form through to the pipeline
    (which, without a database, refuses and cannot record: 503)."""
    seen: list[object] = []
    real = pipeline.decide_safely

    def counting(*args: Any, **kwargs: Any) -> Any:
        seen.append(args[0])
        return real(*args, **kwargs)

    monkeypatch.setattr(risk_app, "decide_safely", counting)
    answer = client.post(PATH, json=body(signal_ts="2026-12-09T00:00:00Z", entry_price="0.5"))
    assert len(seen) == 1
    assert answer.status_code == 503
    assert_refusal(answer.json())
