"""TD-30 (#245): the stricter contract through the service and PostgreSQL, as ``risk_login``.

A refused notation is answered 200 ``invalid_request``, recorded as a refusal with only the
allow-listed fields, and never approved; an id in another notation names no row; a documented
form still reaches the last merged step.
Needs ``DATABASE_URL``; skips without it unless ``REQUIRE_DB=1``.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
import test_risk_service_db as base
from riskengine.gate import GateConfig, GateInputs
from riskengine.gate import evaluate as evaluate_gate
from sqlalchemy import Engine
from test_risk_service_db import a_day, new_account, request, rows

# The fixtures of the S4-02..S4-05 database suite, shared by name.
owner = base.owner
risk_url = base.risk_url
platform_clear = base.platform_clear
client = base.client

PATH = "/v1/approvals"
FULL_WIDTH_3100 = "".join(chr(0xFF10 + d) for d in (3, 1, 0, 0))


def ready_account(owner: Engine, risk_url: str) -> uuid.UUID:
    """An account that passes every merged check, so only the contract can refuse."""
    account_id = new_account(owner)
    a_day(owner, risk_url, account_id, "10000", "10000")
    return account_id


def assert_refusal(out: dict[str, Any]) -> None:
    assert out["decision"] == "refuse"
    assert out["approval_id"] is None and out["quantity"] is None
    assert out["client_order_id"] is None and out["risk_amount"] is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("entry_price", FULL_WIDTH_3100),
        ("stop_price", "03050"),
        ("signal_ts", 1765000000),
        ("signal_ts", "1765000000"),
    ],
)
def test_a_refused_notation_is_a_recorded_contract_refusal(
    client: Any, owner: Engine, risk_url: str, field: str, value: object
) -> None:
    account_id = ready_account(owner, risk_url)
    answer = client.post(PATH, json=request(account_id) | {field: value})
    assert answer.status_code == 200  # the contract refused it, not a database error
    out = answer.json()
    assert_refusal(out)
    assert out["reasons"] == ["invalid_request", f"invalid:{field}"]
    (row,) = rows(owner, account_id)
    assert row["decision"] == "refuse" and row["entry_price"] is None and row["quantity"] is None


def test_an_id_in_another_notation_names_no_row(client: Any, owner: Engine, risk_url: str) -> None:
    account_id = ready_account(owner, risk_url)
    payload = request(account_id)
    payload["request_id"] = payload["request_id"].upper()
    out = client.post(PATH, json=payload).json()
    assert_refusal(out)
    assert "invalid:request_id" in out["reasons"]
    assert rows(owner, account_id) == []


def test_a_duplicate_key_records_nothing(client: Any, owner: Engine, risk_url: str) -> None:
    account_id, other = ready_account(owner, risk_url), ready_account(owner, risk_url)
    raw = json.dumps(request(account_id))[:-1] + f', "account_id": "{other}"}}'
    answer = client.post(PATH, content=raw, headers={"content-type": "application/json"})
    assert answer.status_code == 200
    assert answer.json()["reasons"] == ["invalid_request", "malformed_body"]
    assert rows(owner, account_id) == [] and rows(owner, other) == []


def test_documented_forms_still_reach_the_pipeline(
    client: Any, owner: Engine, risk_url: str
) -> None:
    account_id = ready_account(owner, risk_url)
    for overrides in (
        {"signal_ts": "2026-12-09T00:00:00Z"},
        {"entry_price": "0.5", "stop_price": "0.000000000000000001"},
        {"entry_price": "3100.050"},
    ):
        out = client.post(PATH, json=request(account_id) | overrides).json()
        assert_refusal(out)
        # past every merged check, as before TD-30 (S4-04 Part A ends at the permission gate)
        assert out["reasons"] == list(
            evaluate_gate(GateConfig(), GateInputs(config_effective=False))
        )
