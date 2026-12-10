"""S3-09a: strategy configuration routes through the real app, database and Redis.

Users sign in with password and TOTP and confirm with software keys that sign for real. Nothing
here starts trading: the loader (engine) runs only configurations in force."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest

from ..auth.conftest import Services, owner_execute, owner_rows, require_services
from ..owner.conftest import KeyClient

require_services()

APPROVE = "strategy_config.approve"
CONFIG = {"pairs": ["BTC/USDT"], "allocation": "0.25", "params": {"stop_distance": "0.02"}}


@pytest.fixture(autouse=True)
def platform_running(services: Services) -> Iterator[None]:
    """A risk-increasing approval is refused while the platform is halted (it starts halted, 0001):
    clear it for each test and put the previous state back afterwards."""
    before = owner_rows(services, "SELECT halted FROM halt_state WHERE account_id IS NULL")[0][0]
    owner_execute(services, "UPDATE halt_state SET halted = FALSE WHERE account_id IS NULL")
    yield
    owner_execute(
        services, "UPDATE halt_state SET halted = :h WHERE account_id IS NULL", h=bool(before)
    )


def set_account_halt(services: Services, account: object, *, halted: bool) -> None:
    owner_execute(
        services,
        "UPDATE halt_state SET halted = :h, level = CASE WHEN :h THEN 'L2' END"
        " WHERE account_id = :a",
        h=halted,
        a=account,
    )


def owner_client(make_keys: Any, services: Services) -> KeyClient:
    client: KeyClient = make_keys()
    assert client.register("k1").status_code == 201
    set_account_halt(services, client.user.accounts[0], halted=False)  # new accounts start halted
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
    alice = owner_client(make_keys, services)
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
    alice = owner_client(make_keys, services)
    first = propose(alice, CONFIG).json()
    assert approve(alice, first).status_code == 200
    # Make the first one in force without waiting: the table owner moves its times back.
    _backdate(services, alice.user.accounts[0], first["config_id"])
    smaller = propose(alice, {**CONFIG, "allocation": "0.10"}).json()
    assert smaller["risk_increasing"] is False and smaller["takes_effect"] == "on approval"
    approved = approve(alice, smaller)
    assert approved.status_code == 200 and approved.json()["risk_increasing"] is False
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
    alice = owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    path = f"/configs/{proposed['config_id']}/cancel"
    assert alice.post(path, {}).status_code == 409  # not approved yet
    assert approve(alice, proposed).status_code == 200
    response = alice.post(path, {})
    assert response.status_code == 200 and response.json()["result"] == "cancelled"
    listed = alice.get("/strategies").json()
    assert listed["configs"][0]["state"] == "cancelled" and listed["in_force"] == {}


def test_the_approval_is_bound_to_the_hash(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    wrong = approve(alice, proposed, config_hash="0" * 64)
    assert wrong.status_code == 409 and wrong.json()["code"] == "config_changed"
    assert approve(alice, proposed).status_code == 200
    assert approve(alice, proposed).status_code == 409  # already approved


def test_approval_needs_the_step_up(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    payload = {"config_id": proposed["config_id"], "config_hash": proposed["config_hash"]}
    path = f"/configs/{proposed['config_id']}/approve"
    assert alice.post(path, {"payload": payload}).status_code == 403
    other = {**payload, "config_id": "00000000-0000-0000-0000-000000000000"}
    assert alice.post(path, {"payload": other}).status_code == 422  # payload must name the path


def test_the_client_cannot_set_the_risk_flag_or_bad_values(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys, services)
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
    alice, bob = owner_client(make_keys, services), owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    assert approve(bob, proposed).status_code == 404
    assert bob.post(f"/configs/{proposed['config_id']}/cancel", {}).status_code == 404
    assert bob.get("/strategies").json()["configs"] == []


def _delay(response: httpx.Response) -> timedelta:
    body = response.json()
    return datetime.fromisoformat(body["effective_at"]) - datetime.fromisoformat(
        body["approved_at"]
    )


def test_a_stale_proposal_gets_the_full_delay(make_keys: Any, services: Services) -> None:
    """Review of #197: 0.5 proposed while 0.5 was in force, then the active value cut to 0.05.
    Approving the 0.5 proposal is judged against 0.05: an increase, 24 hours."""
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    first = propose(alice, {**CONFIG, "allocation": "0.5"}).json()
    assert approve(alice, first).status_code == 200
    _backdate(services, account, first["config_id"])
    stale = propose(alice, {**CONFIG, "allocation": "0.5"}).json()
    assert stale["risk_increasing"] is False  # true when it was proposed
    cut = propose(alice, {**CONFIG, "allocation": "0.05"}).json()
    assert _delay(approve(alice, cut)) == timedelta(0)
    approved = approve(alice, stale)
    assert approved.status_code == 200, approved.text
    assert approved.json()["risk_increasing"] is True
    assert _delay(approved) == timedelta(hours=24)
    listed = alice.get("/strategies").json()
    assert listed["in_force"]["ema_rsi_trend"] == cut["config_id"]  # 0.5 is pending, not in force


def test_a_risk_increase_is_refused_while_the_account_is_halted(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    proposed = propose(alice, CONFIG).json()
    set_account_halt(services, account, halted=True)
    refused = approve(alice, proposed)
    assert refused.status_code == 409 and refused.json()["code"] == "halted"
    assert audit(services, account)[-1] == "account.strategy_config.refused"
    set_account_halt(services, account, halted=False)
    assert approve(alice, proposed).status_code == 200  # not consumed by the refusal


def test_a_stored_config_that_no_longer_validates_is_refused(
    make_keys: Any, services: Services
) -> None:
    """Revalidated at approval under today's rules (here: a risk-limit name in the stored row)."""
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    proposed = propose(alice, CONFIG).json()
    owner_execute(
        services,
        'UPDATE strategy_configs SET params = \'{"risk_per_trade": "0.01"}\''
        " WHERE id = :c AND account_id = :a",
        c=proposed["config_id"],
        a=account,
    )
    refused = approve(alice, proposed)
    assert refused.status_code == 409 and refused.json()["code"] == "config_invalid"
    rows = owner_rows(
        services,
        "SELECT details->>'result' FROM audit_log WHERE account_id = :a"
        " AND action = 'account.strategy_config.refused' ORDER BY chain_seq DESC LIMIT 1",
        a=account,
    )
    assert rows == [("config_invalid",)]
    approvals = owner_rows(
        services,
        "SELECT count(*) FROM config_approvals WHERE config_id = :c",
        c=proposed["config_id"],
    )
    assert approvals == [(0,)]
