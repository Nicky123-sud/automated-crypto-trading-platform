"""S4-02: the approval contract and the fail-closed paths that need no database."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from risk_signing import TEST_KEY, signing_client
from riskengine import pipeline
from riskengine.app import LATENCY_BUCKETS_MS, Latency, create_app
from riskengine.contracts import ApprovalRequest, ApprovalResponse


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


# The contract -------------------------------------------------------------------------------------


def test_a_valid_request_parses() -> None:
    parsed = ApprovalRequest.model_validate(body())
    assert parsed.entry_price == "64000.10" and parsed.side == "buy"


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"entry_price": 64000.1}, "entry_price"),  # a float is refused
        ({"stop_price": 63000}, "stop_price"),  # so is any JSON number
        ({"entry_price": "6.4e4"}, "entry_price"),  # no exponent
        ({"entry_price": "-1"}, "entry_price"),
        ({"stop_price": "0"}, "stop_price"),
        ({"symbol": "DOGE/USDT"}, "symbol"),
        ({"side": "sell"}, "side"),  # long only
        ({"signal_ts": "2026-12-09T00:00:00"}, "signal_ts"),  # naive time
        ({"strategy": "Bad Name"}, "strategy"),
        ({"surprise": "x"}, "surprise"),  # extra fields are refused
    ],
)
def test_invalid_requests_are_refused_by_the_contract(override: dict[str, Any], field: str) -> None:
    with pytest.raises(ValidationError) as raised:
        ApprovalRequest.model_validate(body(**override))
    assert field in {str(e["loc"][0]) for e in raised.value.errors()}


@given(st.floats(allow_nan=True, allow_infinity=True))
def test_no_float_is_ever_a_price(value: float) -> None:
    with pytest.raises(ValidationError):
        ApprovalRequest.model_validate(body(entry_price=value))


def test_the_response_always_names_its_contract() -> None:
    out = ApprovalResponse(decision="refuse", reasons=["x"]).model_dump(mode="json")
    assert out["contract_version"] == "v1" and out["quantity"] is None


# The pipeline -------------------------------------------------------------------------------------


def test_the_pipeline_refuses_everything() -> None:
    decision = pipeline.decide_safely(ApprovalRequest.model_validate(body()))
    assert (decision.decision, decision.reasons) == ("refuse", ("not_implemented",))
    assert decision.quantity is None and decision.client_order_id is None


def test_a_pipeline_exception_is_a_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_: ApprovalRequest) -> pipeline.Decision:
        raise RuntimeError("bug")

    monkeypatch.setattr(pipeline, "decide", boom)
    decision = pipeline.decide_safely(ApprovalRequest.model_validate(body()))
    assert (decision.decision, decision.reasons) == ("refuse", ("pipeline_error",))


# The service without a database: every path refuses -----------------------------------------------


@pytest.fixture
def client() -> TestClient:
    return signing_client(create_app(None, TEST_KEY))


def test_health_and_not_ready_without_a_database(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 503


@pytest.mark.parametrize("raw", [b"not json", b"[1, 2]", b"", b"x" * 20_000])
def test_a_malformed_body_is_refused(client: TestClient, raw: bytes) -> None:
    response = client.post(
        "/v1/approvals", content=raw, headers={"content-type": "application/json"}
    )
    assert response.status_code == 200
    assert response.json()["decision"] == "refuse"
    assert response.json()["reasons"] == ["invalid_request", "malformed_body"]


def test_a_request_without_valid_ids_is_refused_unrecorded(client: TestClient) -> None:
    response = client.post("/v1/approvals", json=body(account_id="nope"))
    assert response.status_code == 200
    assert response.json()["decision"] == "refuse"
    assert "invalid:account_id" in response.json()["reasons"]


def test_without_a_database_the_answer_is_503_refuse(client: TestClient) -> None:
    response = client.post("/v1/approvals", json=body())
    assert response.status_code == 503
    assert response.json()["decision"] == "refuse"
    assert response.json()["reasons"] == ["not_implemented", "decision_not_recorded"]


def test_an_unexpected_error_is_503_refuse(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from riskengine import app as app_module  # noqa: PLC0415 - patched for this test only

    async def boom(*_: object) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr(app_module, "_approve", boom)
    response = client.post("/v1/approvals", json=body())
    assert response.status_code == 503
    assert response.json() == {
        "contract_version": "v1",
        "decision": "refuse",
        "reasons": ["internal_error"],
        "quantity": None,
        "client_order_id": None,
        "risk_amount": None,
        "approval_id": None,
    }


def test_no_request_is_ever_approved(client: TestClient) -> None:
    for payload in (body(), body(side="sell"), body(entry_price=1.5), {}):
        assert client.post("/v1/approvals", json=payload).json()["decision"] == "refuse"


def test_latency_buckets() -> None:
    latency = Latency()
    _, bucket = latency.observe(0)  # a start long ago: the largest bucket
    assert bucket == "gt_1000ms" and latency.counts[bucket] == 1
    assert LATENCY_BUCKETS_MS[-1] == 1000
