"""S2-25 (#491): the platform owner sees the open invitations and withdraws one."""

from __future__ import annotations

import uuid
from typing import Any

from ..auth.conftest import Services, owner_execute, owner_rows, require_services
from ..conftest import LogCapture
from .conftest import Browser, accept, admin_context, invite, step_up_post
from .test_invitations import open_refusal_window, password, platform_owner

require_services()

PATH = "/platform/invitations"
WITHDRAW = "platform.invitation.withdraw"


def listed(owner: Any) -> dict[str, dict[str, Any]]:
    response = owner.get(PATH)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return {row["id"]: row for row in response.json()}


def withdraw(owner: Any, invitation: str) -> Any:
    payload = {"invitation_id": invitation}
    return step_up_post(owner, f"{PATH}/{invitation}/withdraw", WITHDRAW, payload)


def test_an_open_invitation_is_listed_without_token_or_address(make_keys: Any) -> None:
    owner = platform_owner(make_keys)
    invited = invite(owner, "Alice trading")
    response = owner.get(PATH)
    row = {r["id"]: r for r in response.json()}[invited.invitation_id]
    assert set(row) == {"id", "account_name", "created_at", "expires_at"}
    assert row["account_name"] == "Alice trading"
    assert invited.token not in response.text
    assert "@" not in response.text


def test_a_withdrawn_link_is_refused_exactly_like_an_unknown_one(
    make_keys: Any, services: Services, browser_for: Browser, logs: LogCapture
) -> None:
    owner = platform_owner(make_keys)
    invited = invite(owner)
    answer = withdraw(owner, invited.invitation_id)
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"invitation_id": invited.invitation_id, "result": "withdrawn"}
    assert invited.invitation_id not in listed(owner)

    browser = browser_for(owner)
    open_refusal_window(services)
    refused = accept(browser, invited, password())
    invited.token = "x" * 43
    unknown = accept(browser, invited, password())
    assert refused.status_code == unknown.status_code == 400
    bodies = [r.json() for r in (refused, unknown)]
    for body in bodies:
        body.pop("request_id")  # each request has its own
    assert bodies[0] == bodies[1]

    again = withdraw(owner, invited.invitation_id)
    assert (again.status_code, again.json()["result"]) == (200, "unchanged")
    rows = owner_rows(
        services,
        "SELECT actor_user_id, details FROM audit_log WHERE action = 'admin.invitation.withdrawn'"
        " AND details->>'invitation' = :i ORDER BY chain_seq",
        i=invited.invitation_id,
    )
    assert [(actor, d["result"]) for actor, d in rows] == [
        (owner.user.id, "ok"),
        (owner.user.id, "unchanged"),
    ]
    assert invited.email not in logs.server_text


def test_a_used_an_expired_and_an_unknown_invitation(
    make_keys: Any, services: Services, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    used = invite(owner)
    assert accept(browser_for(owner), used, password()).status_code == 201
    answer = withdraw(owner, used.invitation_id)
    assert (answer.status_code, answer.json()["code"]) == (409, "invitation_used")
    expired = invite(owner)
    owner_execute(
        services,
        "UPDATE invitations SET expires_at = now() WHERE id = :i",
        i=uuid.UUID(expired.invitation_id),
    )
    assert withdraw(owner, expired.invitation_id).json()["result"] == "unchanged"
    assert withdraw(owner, str(uuid.uuid4())).status_code == 404
    assert not {used.invitation_id, expired.invitation_id} & set(listed(owner))


def test_a_withdrawal_needs_its_own_step_up_for_this_invitation(make_keys: Any) -> None:
    owner = platform_owner(make_keys)
    first, second = invite(owner), invite(owner)
    path = f"{PATH}/{first.invitation_id}/withdraw"
    payload = {"invitation_id": first.invitation_id}
    assert owner.post(path, {"payload": payload}).status_code == 403
    other = owner.proof("k1", WITHDRAW, {"invitation_id": second.invitation_id})
    assert owner.post(path, {"payload": payload, "step_up": other}).status_code == 403
    mismatch = {"payload": {"invitation_id": second.invitation_id}}
    assert owner.post(path, mismatch).status_code == 422
    assert {first.invitation_id, second.invitation_id} <= set(listed(owner))


def test_nobody_else_lists_or_withdraws(make_keys: Any, make_auth: Any) -> None:
    invited = invite(platform_owner(make_keys))
    alice = make_keys()
    admin = make_keys(platform_role="admin", accounts=0)
    admin_context(admin)
    owner_in_the_account_view = make_keys(platform_role="owner")
    body = {"payload": {"invitation_id": invited.invitation_id}}
    for client in (alice, admin, owner_in_the_account_view):
        assert client.get(PATH).status_code == 403
        assert client.post(f"{PATH}/{invited.invitation_id}/withdraw", body).status_code == 403
    assert make_auth().client.get(f"/api/v1{PATH}").status_code == 401
