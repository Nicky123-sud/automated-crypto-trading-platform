"""S4-02: the approval contract and the fail-closed paths that need no database."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from risk_signing import PAPER, TEST_KEY, signing_client
from riskengine import pipeline
from riskengine.app import LATENCY_BUCKETS_MS, Latency, create_app
from riskengine.capital import CapitalState
from riskengine.contracts import ApprovalRequest, ApprovalResponse
from riskengine.daily_loss import Daily, StartOfDay
from riskengine.gate import GateConfig, GateInputs
from riskengine.gate import evaluate as evaluate_gate
from riskengine.halt import Halt
from riskengine.limits import CEILINGS
from riskengine.pipeline import Capital
from riskengine.reconciliation import Reconciliation

# S4-12: a fresh, clean reconciliation, so these tests reach the checks after it.
RECONCILED = Reconciliation(
    datetime(2026, 12, 15, tzinfo=UTC), "clean", datetime(2026, 12, 15, tzinfo=UTC)
)

# S4-06 Part A: with every gate threshold unset and no input wired, the production gate refuses
# with each check's reason (riskengine.gate); the old single "permission_gate_not_implemented" is
# gone.
GATE_REFUSES = evaluate_gate(GateConfig(), GateInputs())
GATE = "<the production gate refusal>"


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


NOT_HALTED = Halt(False, None, False, None)


def decide(halt: Halt | None, **overrides: Any) -> pipeline.Decision:
    capital = Capital(CapitalState(Decimal(1000), Decimal(900), Decimal(1000)), Decimal(5000))
    taken = datetime(2026, 12, 9, 0, 1, tzinfo=UTC)
    daily = Daily(taken.date(), StartOfDay(Decimal(5000), taken), paused=False)  # S4-05 passes
    request = ApprovalRequest.model_validate(body(**overrides))
    return pipeline.decide_safely(
        request,
        halt,
        daily,
        capital,
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )


def test_the_pipeline_refuses_everything() -> None:
    decision = decide(NOT_HALTED)
    assert (decision.decision, decision.reasons) == ("refuse", GATE_REFUSES)
    assert decision.quantity is None and decision.client_order_id is None


@pytest.mark.parametrize(
    ("halt", "reasons"),
    [
        (Halt(True, "L1", False, None), ("account_halt:L1",)),
        (Halt(True, "L2", False, None), ("account_halt:L2",)),
        (Halt(True, "L3", False, None), ("account_halt:L3",)),
        (Halt(False, None, True, "L2"), ("platform_halt:L2",)),
        (Halt(True, "L1", True, "L2"), ("platform_halt:L2", "account_halt:L1")),
        (Halt(True, None, False, None), ("account_halt:unknown",)),  # a halt with no level
        (Halt(True, "bogus", False, None), ("account_halt:unknown",)),  # never echoes the value
    ],
)
def test_a_halt_refuses_every_entry_with_its_level(halt: Halt, reasons: tuple[str, ...]) -> None:
    decision = decide(halt)
    assert (decision.decision, decision.reasons) == ("refuse", reasons)
    assert decision.quantity is None and decision.client_order_id is None


def test_a_halt_that_could_not_be_read_refuses() -> None:
    decision = decide(None)
    assert (decision.decision, decision.reasons) == ("refuse", ("halt_unknown",))


def test_the_halt_is_checked_before_anything_else() -> None:
    """A halted account is refused for the halt, not for the pipeline being unfinished."""
    assert not set(GATE_REFUSES) & set(decide(Halt(True, "L2", False, None)).reasons)


def test_nothing_the_halt_state_holds_can_make_the_pipeline_approve() -> None:
    for halted in (True, False):
        for level in (None, "L1", "L2", "L3", "x"):
            assert decide(Halt(halted, level, False, None)).decision == "refuse"
            assert decide(Halt(False, None, halted, level)).decision == "refuse"


def test_a_pipeline_exception_is_a_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_: object) -> pipeline.Decision:
        raise RuntimeError("bug")

    monkeypatch.setattr(pipeline, "decide", boom)
    decision = decide(NOT_HALTED)
    assert (decision.decision, decision.reasons) == ("refuse", ("pipeline_error",))


# The service without a database: every path refuses -----------------------------------------------


@pytest.fixture
def client() -> TestClient:
    return signing_client(create_app(None, TEST_KEY))


def test_health_and_not_ready_without_a_database(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 503


@pytest.mark.parametrize("raw", [b"not json", b"[1, 2]", b""])  # oversized: TD-18 tests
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
    # TD-38 K-4: the account status is read first, in single-key mode too; unreadable is 503.
    assert response.json()["reasons"] == ["internal_error"]


def test_without_a_database_the_halt_is_unknown_once_the_status_reads_active(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from riskengine import app as app_module  # noqa: PLC0415 - patched for this test only

    async def active(*_: object) -> bool:
        return True

    monkeypatch.setattr(app_module, "_account_active", active)
    response = client.post("/v1/approvals", json=body())
    assert response.status_code == 503
    # S4-07a: without a database the halt cannot be read, so the refusal says so first.
    assert response.json()["reasons"] == ["halt_unknown", "decision_not_recorded"]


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
        "entry_price": None,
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
