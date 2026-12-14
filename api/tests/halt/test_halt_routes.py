"""S4-07a: the emergency stop and the clear of the persistent halt, through the real app, database
and Redis. Users sign in with password and TOTP and confirm with software keys that sign for real.
Nothing here places, changes or cancels an order."""

from __future__ import annotations

from typing import Any

import httpx

from ..admin.conftest import admin_context
from ..auth.conftest import Services, owner_execute, owner_rows, require_services
from ..owner.conftest import KeyClient

require_services()

STOP = "halt.stop.account"
STOP_PLATFORM = "halt.stop.platform"
CLEAR = "halt.clear"
REPORT = "Reconciled by hand against the exchange; the cause is understood and fixed."


def post(client: KeyClient, path: str, action: str, payload: dict[str, Any]) -> httpx.Response:
    proof = client.proof("k1", action, payload)
    return client.post(path, {"payload": payload, "step_up": proof})


def owner_client(make_keys: Any, **kwargs: Any) -> KeyClient:
    client: KeyClient = make_keys(**kwargs)
    assert client.register("k1").status_code == 201
    return client


def platform_owner(make_keys: Any) -> KeyClient:
    owner = owner_client(make_keys, platform_role="owner", accounts=0)
    admin_context(owner)
    return owner


def halt(services: Services, account: object) -> tuple[Any, ...]:
    where = "account_id IS NULL" if account is None else "account_id = :a"
    rows = owner_rows(
        services,
        f"SELECT halted, level, set_by FROM halt_state WHERE {where}",  # noqa: S608
        a=account,
    )
    return rows[0]


def unhalt(services: Services, account: object) -> None:
    if account is None:
        owner_execute(services, "UPDATE halt_state SET halted = FALSE WHERE account_id IS NULL")
    else:
        owner_execute(
            services, "UPDATE halt_state SET halted = FALSE WHERE account_id = :a", a=account
        )


def audit(services: Services, action: str, account: object) -> list[tuple[Any, ...]]:
    where = "account_id IS NULL" if account is None else "account_id = :a"
    return owner_rows(
        services,
        f"SELECT actor_user_id, details FROM audit_log WHERE action = :x AND {where}"  # noqa: S608
        " ORDER BY chain_seq",
        x=action,
        a=account,
    )


# Emergency stop of one account ------------------------------------------------------------------


def test_the_account_owner_stops_their_own_account(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys)
    account = alice.user.accounts[0]
    unhalt(services, account)
    payload = {"account_id": str(account), "reason": "suspicious login on my exchange"}
    response = post(alice, "/halt/stop", STOP, payload)
    assert response.status_code == 200, response.text
    assert response.json() == {
        "scope": "account",
        "account_id": str(account),
        "level": "L2",
        "result": "set",
    }
    assert halt(services, account) == (True, "L2", "account owner")
    ((actor, details),) = audit(services, "halt.set", account)
    assert actor == alice.user.id
    assert details["reason"] == payload["reason"]
    again = post(alice, "/halt/stop", STOP, payload)
    assert again.json()["result"] == "unchanged"
    assert len(audit(services, "halt.set", account)) == 1  # idempotent: no second row


def test_a_stop_for_account_a_does_not_halt_account_b(make_keys: Any, services: Services) -> None:
    alice, bob = owner_client(make_keys), owner_client(make_keys)
    unhalt(services, alice.user.accounts[0])
    unhalt(services, bob.user.accounts[0])
    payload = {"account_id": str(alice.user.accounts[0]), "reason": "stop"}
    assert post(alice, "/halt/stop", STOP, payload).status_code == 200
    assert halt(services, bob.user.accounts[0])[0] is False


def test_a_stop_naming_another_account_is_refused(make_keys: Any, services: Services) -> None:
    alice, bob = owner_client(make_keys), owner_client(make_keys)
    unhalt(services, bob.user.accounts[0])
    payload = {"account_id": str(bob.user.accounts[0]), "reason": "stop"}
    assert post(alice, "/halt/stop", STOP, payload).status_code == 422
    assert halt(services, bob.user.accounts[0])[0] is False


def test_a_stop_needs_the_step_up(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys)
    account = alice.user.accounts[0]
    unhalt(services, account)
    payload = {"account_id": str(account), "reason": "stop"}
    assert alice.post("/halt/stop", {"payload": payload}).status_code == 403
    wrong = alice.proof("k1", STOP, {**payload, "reason": "another reason"})
    assert alice.post("/halt/stop", {"payload": payload, "step_up": wrong}).status_code == 403
    assert halt(services, account)[0] is False


def test_only_an_account_owner_may_stop_an_account(make_keys: Any, services: Services) -> None:
    admin = owner_client(make_keys, platform_role="admin", accounts=0)
    payload = {"account_id": str(admin.user.id), "reason": "stop"}
    assert admin.post("/halt/stop", {"payload": payload}).status_code == 403  # no account role


# Emergency stop of the platform -----------------------------------------------------------------


def test_the_platform_owner_stops_the_platform(make_keys: Any, services: Services) -> None:
    owner = platform_owner(make_keys)
    unhalt(services, None)
    response = post(owner, "/halt/platform/stop", STOP_PLATFORM, {"reason": "exchange incident"})
    assert response.status_code == 200, response.text
    assert response.json()["scope"] == "platform"
    assert halt(services, None) == (True, "L2", "platform owner")
    assert len(audit(services, "halt.set", None)) >= 1
    assert post(owner, "/halt/platform/stop", STOP_PLATFORM, {"reason": "x"}).json()["result"] == (
        "unchanged"
    )


def test_an_account_owner_cannot_stop_the_platform(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys)
    unhalt(services, None)
    response = post(alice, "/halt/platform/stop", STOP_PLATFORM, {"reason": "x"})
    assert response.status_code == 403
    assert halt(services, None)[0] is False


# Clear ------------------------------------------------------------------------------------------


def clear_payload(account: object, report: str = REPORT) -> dict[str, Any]:
    return {"account_id": None if account is None else str(account), "incident_report": report}


def test_the_platform_owner_clears_an_account_halt_with_a_report(
    make_keys: Any, services: Services
) -> None:
    owner = platform_owner(make_keys)
    alice = owner_client(make_keys)
    account = alice.user.accounts[0]
    assert halt(services, account)[0] is True  # a new account starts halted
    response = post(owner, "/halt/clear", CLEAR, clear_payload(account))
    assert response.status_code == 200, response.text
    assert response.json()["result"] == "cleared"
    assert response.json()["reconciliation_run"] == "not available"
    assert halt(services, account)[0] is False
    ((actor, details),) = audit(services, "halt.clear", account)
    assert actor == owner.user.id
    assert details["incident_report"] == REPORT
    assert details["reconciliation_run"] == "not available"
    again = post(owner, "/halt/clear", CLEAR, clear_payload(account))
    assert again.json()["result"] == "not_halted"


def test_the_platform_owner_clears_the_platform_halt(make_keys: Any, services: Services) -> None:
    owner = platform_owner(make_keys)
    response = post(
        owner, "/halt/stop".replace("stop", "platform/stop"), STOP_PLATFORM, {"reason": "x"}
    )
    assert response.status_code == 200
    cleared = post(owner, "/halt/clear", CLEAR, clear_payload(None))
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["scope"] == "platform"
    assert halt(services, None)[0] is False


def test_a_clear_without_a_valid_report_changes_nothing_and_is_audited(
    make_keys: Any, services: Services
) -> None:
    owner = platform_owner(make_keys)
    account = owner_client(make_keys).user.accounts[0]
    for report in ("", "too short", " " * 40):
        assert post(owner, "/halt/clear", CLEAR, clear_payload(account, report)).status_code == 422
    missing = {"account_id": str(account)}
    assert post(owner, "/halt/clear", CLEAR, missing).status_code == 422
    assert halt(services, account)[0] is True
    refused = owner_rows(
        services,
        "SELECT count(*) FROM audit_log WHERE action = 'admin.halt.clear_refused'"
        " AND actor_user_id = :u",
        u=owner.user.id,
    )
    assert refused == [(4,)]


def test_a_clear_without_the_step_up_changes_nothing(make_keys: Any, services: Services) -> None:
    owner = platform_owner(make_keys)
    account = owner_client(make_keys).user.accounts[0]
    payload = clear_payload(account)
    assert owner.post("/halt/clear", {"payload": payload}).status_code == 403
    other = owner.proof("k1", CLEAR, clear_payload(account, REPORT + " (edited)"))
    assert owner.post("/halt/clear", {"payload": payload, "step_up": other}).status_code == 403
    assert halt(services, account)[0] is True


def test_nobody_but_the_platform_owner_clears(make_keys: Any, services: Services) -> None:
    """The matrix: an account owner (even of the halted account) and a platform admin cannot."""
    alice = owner_client(make_keys)
    account = alice.user.accounts[0]
    admin = owner_client(make_keys, platform_role="admin", accounts=0)
    admin_context(admin)
    for client in (alice, admin):
        assert post(client, "/halt/clear", CLEAR, clear_payload(account)).status_code == 403
    assert halt(services, account)[0] is True
