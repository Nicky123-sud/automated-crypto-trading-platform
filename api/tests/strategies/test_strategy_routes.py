"""S3-09a: strategy configuration routes through the real app, database and Redis.

Users sign in with password and TOTP and confirm with software keys that sign for real. Nothing
here starts trading: the loader (engine) runs only configurations in force."""

from __future__ import annotations

from typing import Any

import httpx

from ..auth.conftest import Services, owner_execute, owner_rows, require_services
from ..owner.conftest import KeyClient

require_services()

APPROVE = "strategy_config.approve"
CONFIG = {"pairs": ["BTC/USDT"], "allocation": "0.25", "params": {"stop_distance": "0.02"}}


def owner_client(make_keys: Any) -> KeyClient:
    client: KeyClient = make_keys()
    assert client.register("k1").status_code == 201
    return client


def propose(
    client: KeyClient, body: dict[str, Any], strategy: str = "ema_rsi_trend"
) -> httpx.Response:
    return client.post(f"/strategies/{strategy}/configs", body)


def approve(client: KeyClient, proposed: dict[str, Any], **override: Any) -> httpx.Response:
    payload = {
        "config_id": proposed["config_id"],
        "config_hash": proposed["config_hash"],
        **override,
    }
    proof = client.proof("k1", APPROVE, payload)
    return client.post(
        f"/configs/{proposed['config_id']}/approve", {"payload": payload, "step_up": proof}
    )


def audit(services: Services, account: object) -> list[str]:
    rows = owner_rows(
        services,
        "SELECT action FROM audit_log WHERE account_id = :a AND action LIKE"
        " 'account.strategy_config.%' ORDER BY chain_seq",
        a=account,
    )
    return [r[0] for r in rows]


def test_propose_approve_and_list(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys)
    account = alice.user.accounts[0]
    response = propose(alice, CONFIG)
    assert response.status_code == 201, response.text
    proposed = response.json()
    assert proposed["risk_increasing"] is True  # from cash to trading
    assert proposed["takes_effect"] == "24 hours after approval"
    listed = alice.get("/strategies").json()
    assert listed["configs"][0]["state"] == "proposed" and listed["in_force"] == {}
    approved = approve(alice, proposed)
    assert approved.status_code == 200, approved.text
    listed = alice.get("/strategies").json()
    assert listed["configs"][0]["state"] == "pending" and listed["in_force"] == {}
    assert audit(services, account) == [
        "account.strategy_config.proposed",
        "account.strategy_config.approved",
    ]


def test_a_decrease_takes_effect_at_once(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys)
    first = propose(alice, CONFIG).json()
    assert approve(alice, first).status_code == 200
    # Make the first one in force without waiting: the table owner moves its times back.
    _backdate(services, alice.user.accounts[0], first["config_id"])
    smaller = propose(alice, {**CONFIG, "allocation": "0.10"}).json()
    assert smaller["risk_increasing"] is False and smaller["takes_effect"] == "on approval"
    assert approve(alice, smaller).status_code == 200
    listed = alice.get("/strategies").json()
    assert listed["in_force"]["ema_rsi_trend"] == smaller["config_id"]
    larger = propose(alice, {**CONFIG, "allocation": "0.50"}).json()
    assert larger["risk_increasing"] is True


def _backdate(services: Services, account: object, config: str) -> None:
    owner_execute(
        services,
        "UPDATE config_approvals SET approved_at = approved_at - interval '25 hours',"
        " effective_at = effective_at - interval '25 hours'"
        " WHERE config_id = :c AND account_id = :a",
        c=config,
        a=account,
    )


def test_cancel_inside_the_window(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys)
    proposed = propose(alice, CONFIG).json()
    path = f"/configs/{proposed['config_id']}/cancel"
    assert alice.post(path, {}).status_code == 409  # not approved yet
    assert approve(alice, proposed).status_code == 200
    response = alice.post(path, {})
    assert response.status_code == 200 and response.json()["result"] == "cancelled"
    listed = alice.get("/strategies").json()
    assert listed["configs"][0]["state"] == "cancelled" and listed["in_force"] == {}


def test_the_approval_is_bound_to_the_hash(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys)
    proposed = propose(alice, CONFIG).json()
    wrong = approve(alice, proposed, config_hash="0" * 64)
    assert wrong.status_code == 409 and wrong.json()["code"] == "config_changed"
    assert approve(alice, proposed).status_code == 200
    assert approve(alice, proposed).status_code == 409  # already approved


def test_approval_needs_the_step_up(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys)
    proposed = propose(alice, CONFIG).json()
    payload = {"config_id": proposed["config_id"], "config_hash": proposed["config_hash"]}
    path = f"/configs/{proposed['config_id']}/approve"
    assert alice.post(path, {"payload": payload}).status_code == 403
    other = {**payload, "config_id": "00000000-0000-0000-0000-000000000000"}
    assert alice.post(path, {"payload": other}).status_code == 422  # payload must name the path


def test_the_client_cannot_set_the_risk_flag_or_bad_values(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys)
    for body in (
        {**CONFIG, "risk_increasing": False},  # the server computes it
        {**CONFIG, "pairs": ["DOGE/USDT"]},
        {**CONFIG, "allocation": 0.25},  # a JSON number
        {**CONFIG, "params": {"risk_per_trade": "0.01"}},  # risk limits are not configured here
    ):
        response = propose(alice, body)
        assert response.status_code == 422, body
    assert propose(alice, CONFIG, strategy="Bad-Name").status_code == 422
    assert audit(services, alice.user.accounts[0]).count("account.strategy_config.refused") == 5


def test_another_accounts_configuration_is_not_found(make_keys: Any, services: Services) -> None:
    alice, bob = owner_client(make_keys), owner_client(make_keys)
    proposed = propose(alice, CONFIG).json()
    assert approve(bob, proposed).status_code == 404
    assert bob.post(f"/configs/{proposed['config_id']}/cancel", {}).status_code == 404
    assert bob.get("/strategies").json()["configs"] == []
