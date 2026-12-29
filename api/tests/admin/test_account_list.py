"""S2-24 (#490): the platform owner's list of every account, and switching one off and on."""

from __future__ import annotations

import uuid
from typing import Any

from ..auth.conftest import Services, owner_execute, owner_rows, require_services
from ..conftest import LogCapture
from ..halt.test_halt_routes import owner_client, platform_owner, unhalt
from .conftest import admin_context, step_up_patch

require_services()

PATH = "/platform/accounts"
FIELDS = {"id", "name", "owner_email", "status", "halted", "halt_level", "created_at"}
OFF, ON = "platform.account.disable", "platform.account.enable"


def every_account(owner: Any) -> dict[str, dict[str, Any]]:
    response = owner.get(PATH)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return {row["id"]: row for row in response.json()}


def switch(owner: Any, account: str, status: str) -> Any:
    action = OFF if status == "disabled" else ON
    payload = {"account_id": account, "status": status}
    return step_up_patch(owner, f"{PATH}/{account}", action, payload)


def test_every_account_is_listed_with_exactly_these_fields(
    make_keys: Any, services: Services
) -> None:
    alice, bob = owner_client(make_keys), owner_client(make_keys)
    ours, theirs = str(alice.user.accounts[0]), str(bob.user.accounts[0])
    unhalt(services, theirs)
    accounts = every_account(platform_owner(make_keys))
    ((total,),) = owner_rows(services, "SELECT count(*) FROM accounts")
    assert len(accounts) == total
    # Nothing else of an account: no balance, order, position, limit, key or halt reason.
    assert all(set(row) == FIELDS for row in accounts.values())
    row = accounts[ours]
    assert row["owner_email"] == alice.user.email
    assert row["name"] == f"acct-0-{alice.user.accounts[0].hex[:8]}"
    assert (row["status"], row["halted"]) == ("active", True)  # a new account starts halted
    assert (accounts[theirs]["halted"], accounts[theirs]["halt_level"]) == (False, None)


def test_switching_off_halts_and_switching_on_leaves_the_halt(
    make_keys: Any, services: Services
) -> None:
    account = str(owner_client(make_keys).user.accounts[0])
    unhalt(services, account)
    owner = platform_owner(make_keys)
    for result in ("ok", "unchanged"):  # the second time changes nothing
        answer = switch(owner, account, "disabled")
        assert (answer.status_code, answer.json()["result"]) == (200, result)
    row = every_account(owner)[account]
    assert (row["status"], row["halted"], row["halt_level"]) == ("disabled", True, "L2")
    assert switch(owner, account, "active").json()["result"] == "ok"
    row = every_account(owner)[account]
    assert (row["status"], row["halted"], row["halt_level"]) == ("active", True, "L2")


def test_an_unknown_account_or_a_bad_proof_changes_nothing(make_keys: Any) -> None:
    account = str(owner_client(make_keys).user.accounts[0])
    owner = platform_owner(make_keys)
    assert switch(owner, str(uuid.uuid4()), "disabled").status_code == 404
    payload = {"account_id": account, "status": "disabled"}
    # Made for the other action, then for another account, then one that was already used.
    assert step_up_patch(owner, f"{PATH}/{account}", ON, payload).status_code == 403
    other = owner.proof("k1", OFF, {**payload, "account_id": str(uuid.uuid4())})
    token = owner.auth.csrf_token or owner.auth.get_csrf()

    def send(proof: Any) -> int:
        owner.tick()
        response = owner.http.patch(
            f"/api/v1{PATH}/{account}",
            json={"payload": payload, "step_up": proof},
            headers={"X-CSRF-Token": token},
        )
        return int(response.status_code)

    assert send(other) == 403
    assert send(None) == 403
    assert every_account(owner)[account]["status"] == "active"
    good = owner.proof("k1", OFF, payload)
    assert send(good) == 200
    assert send(good) == 403


def test_nobody_else_may_read_the_list(make_keys: Any, make_auth: Any) -> None:
    alice = owner_client(make_keys)
    admin = owner_client(make_keys, platform_role="admin", accounts=0)
    admin_context(admin)
    owner_in_the_account_view = make_keys(platform_role="owner")
    for client in (alice, admin, owner_in_the_account_view):
        assert client.get(PATH).status_code == 403
    assert make_auth().client.get(f"/api/v1{PATH}").status_code == 401


def test_a_name_or_email_that_does_not_open_hides_no_account(
    make_keys: Any, services: Services, logs: LogCapture
) -> None:
    user = owner_client(make_keys).user
    broken = "decode(repeat('00', 40), 'hex')"
    ((sealed,),) = owner_rows(services, "SELECT email_ct FROM users WHERE id = :u", u=user.id)
    owner_execute(
        services,
        f"UPDATE accounts SET display_name_ct = {broken} WHERE id = :a",  # noqa: S608
        a=user.accounts[0],
    )
    owner_execute(services, f"UPDATE users SET email_ct = {broken} WHERE id = :u", u=user.id)  # noqa: S608
    try:
        row = every_account(platform_owner(make_keys))[str(user.accounts[0])]
    finally:  # the list of users fails on an email that does not open
        owner_execute(
            services,
            "UPDATE users SET email_ct = :c WHERE id = :u",
            c=bytes(sealed),
            u=user.id,
        )
    assert (row["name"], row["owner_email"], row["halted"]) == (None, None, True)
    assert "account_name_unreadable" in logs.text
    assert "account_owner_email_unreadable" in logs.text
    assert user.email not in logs.text
