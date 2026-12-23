"""S4-06 Part A: ``GET /api/v1/not-trading-because``, the active account only."""

from __future__ import annotations

import json
import uuid
from typing import Any

from ..auth.conftest import Services, owner_execute

REASONS = ["strategy_approved_input_unavailable", "edge_not_configured"]


def refused(services: Services, account: uuid.UUID, pair: str) -> None:
    owner_execute(
        services,
        "INSERT INTO risk_events (account_id, event_type, severity, details)"
        " VALUES (:a, 'permission_gate_refusal', 'info', CAST(:d AS jsonb))",
        a=account,
        d=json.dumps({"strategy": "trend_ema_rsi", "pair": pair, "reasons": REASONS}),
    )


def test_the_active_accounts_reasons_per_strategy_and_pair(
    make_keys: Any, services: Services
) -> None:
    alice = make_keys()
    refused(services, alice.user.accounts[0], "BTC/USDT")
    response = alice.get("/not-trading-because")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    (item,) = response.json()["items"]
    assert (item["strategy"], item["pair"], item["reasons"]) == (
        "trend_ema_rsi",
        "BTC/USDT",
        REASONS,
    )


def test_another_accounts_reasons_are_never_shown(make_keys: Any, services: Services) -> None:
    alice, bob = make_keys(), make_keys()
    refused(services, bob.user.accounts[0], "ETH/USDT")
    assert alice.get("/not-trading-because").json()["items"] == []
    assert len(bob.get("/not-trading-because").json()["items"]) == 1


def test_an_anonymous_caller_is_refused(make_keys: Any) -> None:
    alice = make_keys()
    alice.http.cookies.clear()
    assert alice.get("/not-trading-because").status_code == 401
