"""S4-03: starting capital and the floor ratchet, through the real app, database and Redis.

The platform owner signs in with password and TOTP and confirms with a software key that signs
for real. Nothing here places an order or changes a risk limit."""

from __future__ import annotations

from typing import Any

import httpx

from ..admin.conftest import admin_context
from ..auth.conftest import Services, owner_rows, require_services
from ..owner.conftest import KeyClient

require_services()

STARTING = "capital.starting.set"
RATCHET = "capital.ratchet.set"


def post(client: KeyClient, path: str, action: str, payload: dict[str, Any]) -> httpx.Response:
    proof = client.proof("k1", action, payload)
    return client.post(path, {"payload": payload, "step_up": proof})


def keyed(make_keys: Any, **kwargs: Any) -> KeyClient:
    client: KeyClient = make_keys(**kwargs)
    assert client.register("k1").status_code == 201
    return client


def platform_owner(make_keys: Any) -> KeyClient:
    owner = keyed(make_keys, platform_role="owner", accounts=0)
    admin_context(owner)
    return owner


def capital(services: Services, account: object) -> tuple[Any, ...] | None:
    rows = owner_rows(
        services,
        "SELECT starting_capital::text, floor::text, ratchet_enabled, ratchet_fraction::text,"
        " label FROM capital_floor_state WHERE account_id = :a",
        a=account,
    )
    return rows[0] if rows else None


def audit(services: Services, account: object, action: str) -> list[Any]:
    rows = owner_rows(
        services,
        "SELECT details FROM audit_log WHERE action = :x AND"
        " (account_id = :a OR (:a IS NULL AND account_id IS NULL)) ORDER BY chain_seq",
        x=action,
        a=account,
    )
    return [r[0] for r in rows]


def test_the_platform_owner_sets_c0_once(make_keys: Any, services: Services) -> None:
    owner, alice = platform_owner(make_keys), keyed(make_keys)
    account = str(alice.user.accounts[0])
    payload = {"account_id": account, "starting_capital": "1000.50", "label": "testnet"}
    response = post(owner, "/capital/starting", STARTING, payload)
    assert response.status_code == 200, response.text
    assert response.json() == {
        "account_id": account,
        "starting_capital": "1000.50",
        "floor": "900.4500",
        "label": "testnet",
    }
    assert capital(services, account) == ("1000.50", "900.4500", False, None, "testnet")
    assert audit(services, account, "capital.starting.set") == [
        {"starting_capital": "1000.50", "label": "testnet"}
    ]
    again = post(owner, "/capital/starting", STARTING, {**payload, "starting_capital": "5"})
    assert again.status_code == 409 and again.json()["code"] == "already_set"
    assert capital(services, account)[0] == "1000.50"  # type: ignore[index]
    assert audit(services, account, "admin.capital.refused") == [{"reason": "already_set"}]


def test_an_account_owner_cannot_set_capital(make_keys: Any, services: Services) -> None:
    alice = keyed(make_keys)
    account = str(alice.user.accounts[0])
    payload = {"account_id": account, "starting_capital": "1000", "label": "testnet"}
    assert post(alice, "/capital/starting", STARTING, payload).status_code == 403
    assert capital(services, account) is None


def test_capital_needs_the_step_up_bound_to_the_payload(make_keys: Any, services: Services) -> None:
    owner, alice = platform_owner(make_keys), keyed(make_keys)
    account = str(alice.user.accounts[0])
    payload = {"account_id": account, "starting_capital": "1000", "label": "testnet"}
    assert owner.post("/capital/starting", {"payload": payload}).status_code == 403
    wrong = owner.proof("k1", STARTING, {**payload, "starting_capital": "999999"})
    sent = {"payload": payload, "step_up": wrong}
    assert owner.post("/capital/starting", sent).status_code == 403
    assert capital(services, account) is None


def test_bad_values_are_refused_and_audited(make_keys: Any, services: Services) -> None:
    owner, alice = platform_owner(make_keys), keyed(make_keys)
    account = str(alice.user.accounts[0])
    for bad in (
        {"starting_capital": 1000},  # a JSON number
        {"starting_capital": "0"},
        {"starting_capital": "-1"},
        {"starting_capital": "1e3"},
        {"label": "live"},
    ):
        payload = {"account_id": account, "starting_capital": "1000", "label": "testnet", **bad}
        assert post(owner, "/capital/starting", STARTING, payload).status_code == 422, bad
    assert capital(services, account) is None
    unknown = {
        "account_id": "00000000-0000-0000-0000-000000000000",
        "starting_capital": "1",
        "label": "testnet",
    }
    assert post(owner, "/capital/starting", STARTING, unknown).status_code == 404


def test_the_ratchet_is_set_and_never_lowers_the_floor(make_keys: Any, services: Services) -> None:
    owner, alice = platform_owner(make_keys), keyed(make_keys)
    account = str(alice.user.accounts[0])
    off = {"account_id": account, "enabled": False}
    early = post(owner, "/capital/ratchet", RATCHET, off)
    assert early.status_code == 409 and early.json()["code"] == "no_starting_capital"
    start = {"account_id": account, "starting_capital": "1000", "label": "simulated"}
    assert post(owner, "/capital/starting", STARTING, start).status_code == 200
    on = {"account_id": account, "enabled": True, "fraction": "0.05"}
    response = post(owner, "/capital/ratchet", RATCHET, on)
    assert response.status_code == 200, response.text
    assert response.json() == {"account_id": account, "enabled": True, "fraction": "0.05"}
    assert capital(services, account) == ("1000", "900.00", True, "0.05", "simulated")
    assert post(owner, "/capital/ratchet", RATCHET, off).status_code == 200
    assert capital(services, account)[1:3] == ("900.00", False)  # type: ignore[index]
    assert len(audit(services, account, "capital.ratchet.set")) == 2


def test_a_ratchet_outside_the_approved_range_is_refused(
    make_keys: Any, services: Services
) -> None:
    owner, alice = platform_owner(make_keys), keyed(make_keys)
    account = str(alice.user.accounts[0])
    start = {"account_id": account, "starting_capital": "1000", "label": "testnet"}
    assert post(owner, "/capital/starting", STARTING, start).status_code == 200
    for bad in ({"fraction": "0.11"}, {"fraction": "0"}, {"fraction": 0.05}, {}):
        payload = {"account_id": account, "enabled": True, **bad}
        # Validated before the step-up (the challenge itself refuses a float payload).
        assert owner.post("/capital/ratchet", {"payload": payload}).status_code == 422, bad
    assert capital(services, account)[2] is False  # type: ignore[index]
