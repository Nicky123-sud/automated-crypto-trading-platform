"""Invitations, acceptance, viewers and disabling, over HTTP against the real database (S2-13a).

Acceptance criteria: an invited user creates a login and sees only their own empty account; a
reused or expired token is refused and audited; a disabled user's next request gets 401; two
invited users cannot see each other's accounts. Logs and audit rows never hold a token or email.
"""

from __future__ import annotations

import secrets
import uuid
from typing import Any

import pytest
import redis as sync_redis

from tradeapi.admin import routes as admin_routes
from tradeapi.auth.crypto import seal_totp_secret

from ..auth.conftest import Services, owner_execute, owner_rows, require_services, seed_user
from ..conftest import LogCapture
from ..owner.conftest import KeyClient
from .conftest import (
    Browser,
    Invited,
    accept,
    admin_context,
    as_seeded,
    invite,
    invite_email,
    step_up_patch,
    step_up_post,
)

require_services()


def open_refusal_window(services: Services) -> None:
    """Expire the TD-12 refusal-audit window now, as 15 minutes passing would. Tests that read one
    audit row per refusal from the same address call it before each refusal."""
    r = sync_redis.Redis.from_url(services.redis_url)
    for key in r.scan_iter("auditcap:auth.invitation.refused:*"):
        if not key.endswith(b":suppressed"):
            r.delete(key)


AUTH = "/api/v1/auth"


def platform_owner(make_keys: Any) -> KeyClient:
    owner: KeyClient = make_keys(platform_role="owner", accounts=0)
    assert owner.register("k1").status_code == 201
    admin_context(owner)
    return owner


def password() -> str:
    return "pw-" + secrets.token_urlsafe(18)


def audit(services: Services, prefix: str) -> list[tuple[Any, ...]]:
    return owner_rows(
        services,
        "SELECT action, actor_user_id, account_id, details FROM audit_log"
        " WHERE action LIKE :p ORDER BY chain_seq",
        p=f"{prefix}%",
    )


def sign_up(owner: KeyClient, browser_for: Browser, name: str = "New account") -> tuple[Any, Any]:
    """Invite, accept and sign in a new user; returns (browser, user)."""
    invited = invite(owner, name)
    browser = browser_for(owner)
    pw = password()
    response = accept(browser, invited, pw)
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    user = as_seeded(response.json(), invited.email, pw)
    browser.clock.now += 61
    browser.sign_in(user)
    return browser, user


# Invitation and acceptance -----------------------------------------------------------------------


def test_an_invited_user_signs_in_and_sees_only_their_own_new_halted_account(
    make_keys: Any, services: Services, logs: LogCapture, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    invited = invite(owner, "Alice trading")
    browser = browser_for(owner)
    pw = password()
    accepted = accept(browser, invited, pw)
    assert accepted.status_code == 201, accepted.text
    body = accepted.json()
    assert body["next"] == "login"
    assert body["totp_uri"].startswith("otpauth://totp/")
    user = as_seeded(body, invited.email, pw)

    browser.clock.now += 61
    browser.sign_in(user)
    session = browser.client.get(f"{AUTH}/session")
    assert session.status_code == 200, session.text
    accounts = session.json()["accounts"]
    assert accounts == [
        {"account_id": body["account_id"], "display_name": "Alice trading", "role": "account_owner"}
    ]
    halt = browser.client.get("/api/v1/halt")
    assert halt.status_code == 200, halt.text
    assert halt.json()["account"]["halted"] is True  # a new account starts halted

    # Audited with ids only; neither the token nor the email reaches a log or an audit row.
    created = audit(services, "admin.invitation.created")[-1]
    assert created[1] == owner.user.id and created[2] is None
    assert created[3]["invitation"] == invited.invitation_id
    acceptance = audit(services, "auth.invitation.accepted")[-1]
    assert acceptance[1] == user.id
    assert acceptance[3] == {"account": body["account_id"], "invitation": invited.invitation_id}
    every_detail = str(owner_rows(services, "SELECT details FROM audit_log"))
    for secret in (invited.token, invited.email, pw):
        assert secret not in logs.server_text
        assert secret not in every_detail


def test_the_invitation_needs_the_platform_owners_step_up(
    make_keys: Any, services: Services
) -> None:
    owner = platform_owner(make_keys)
    before = owner_rows(services, "SELECT count(*) FROM invitations")[0][0]
    payload = {"email": "someone@example.invalid", "account_display_name": "X"}
    missing = owner.post("/platform/invitations", {"payload": payload})
    assert missing.status_code == 403
    assert missing.json()["code"] == "step_up_required"
    proof = owner.proof("k1", "platform.invite", payload, confirmation="NOT THE PHRASE")
    wrong = owner.post("/platform/invitations", {"payload": payload, "step_up": proof})
    assert wrong.status_code == 403
    assert owner_rows(services, "SELECT count(*) FROM invitations")[0][0] == before


def test_a_step_up_for_one_email_cannot_invite_another(make_keys: Any) -> None:
    owner = platform_owner(make_keys)
    signed = {"email": "a@example.invalid", "account_display_name": "X"}
    proof = owner.proof("k1", "platform.invite", signed)
    swapped = {"email": "b@example.invalid", "account_display_name": "X"}
    response = owner.post("/platform/invitations", {"payload": swapped, "step_up": proof})
    assert response.status_code == 403
    assert response.json()["code"] == "step_up_failed"


def test_a_reused_token_is_refused_and_audited(
    make_keys: Any, services: Services, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    invited = invite(owner)
    browser = browser_for(owner)
    assert accept(browser, invited, password()).status_code == 201
    users_before = owner_rows(services, "SELECT count(*) FROM users")[0][0]
    again = accept(browser, invited, password())
    assert again.status_code == 400
    assert again.json() == {
        "code": "invalid_invitation",
        "message": "This invitation cannot be used",
        "request_id": again.json()["request_id"],
    }
    assert owner_rows(services, "SELECT count(*) FROM users")[0][0] == users_before
    refused = audit(services, "auth.invitation.refused")[-1]
    assert refused[1] is None
    assert refused[3] == {"reason": "used", "invitation": invited.invitation_id}


def test_an_expired_token_is_refused_and_audited(
    make_keys: Any, services: Services, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    invited = invite(owner)
    owner_execute(
        services,
        "UPDATE invitations SET expires_at = now() - interval '1 second' WHERE id = :i",
        i=invited.invitation_id,
    )
    response = accept(browser_for(owner), invited, password())
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_invitation"
    assert audit(services, "auth.invitation.refused")[-1][3]["reason"] == "expired"


def test_a_tampered_token_or_another_email_is_refused_with_the_same_answer(
    make_keys: Any, services: Services, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    invited = invite(owner)
    browser = browser_for(owner)
    tampered = invited.__class__(invited.token[:-2] + "xx", invited.email, invited.invitation_id)
    answers = []
    for token, email in ((tampered, None), (invited, f"{uuid.uuid4().hex}@example.invalid")):
        open_refusal_window(services)  # TD-12: one refusal row per address per 15 minutes
        answers.append(accept(browser, token, password(), email=email))
    assert [a.status_code for a in answers] == [400, 400]
    assert {a.json()["code"] for a in answers} == {"invalid_invitation"}
    reasons = [r[3]["reason"] for r in audit(services, "auth.invitation.refused")[-2:]]
    assert reasons == ["unknown", "email_mismatch"]
    # Neither attempt used the invitation up: the invited person can still accept it.
    assert accept(browser, invited, password()).status_code == 201


def test_every_acceptance_refusal_is_byte_identical_and_does_the_same_work(
    make_keys: Any, services: Services, browser_for: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = platform_owner(make_keys)
    browser = browser_for(owner)
    service = getattr(browser.client.app, "state").auth  # noqa: B009 - typed as an ASGI app
    work = {"hash": 0, "seal": 0}
    real_hash, real_seal = service.passwords.hash, seal_totp_secret

    def counting_hash(password: str) -> str:
        work["hash"] += 1
        return str(real_hash(password))

    def counting_seal(*args: Any) -> Any:
        work["seal"] += 1
        return real_seal(*args)

    monkeypatch.setattr(service.passwords, "hash", counting_hash)
    monkeypatch.setattr(admin_routes, "seal_totp_secret", counting_seal)

    used = invite(owner)
    assert accept(browser, used, password()).status_code == 201
    expired = invite(owner)
    owner_execute(
        services,
        "UPDATE invitations SET expires_at = now() - interval '1 second' WHERE id = :i",
        i=expired.invitation_id,
    )
    mismatch = invite(owner)
    registered = seed_user(services, accounts=0)
    taken = invite_email(owner, registered.email)
    unknown = Invited("x" * 43, f"{uuid.uuid4().hex}@example.invalid", "")
    cases = {
        "used": (used, None),
        "expired": (expired, None),
        "unknown": (unknown, None),
        "email_mismatch": (mismatch, f"{uuid.uuid4().hex}@example.invalid"),
        "email_taken": (taken, None),
    }
    answers = {}
    for label, (invited, email) in cases.items():
        open_refusal_window(services)  # TD-12: one refusal row per address per 15 minutes
        before = dict(work)
        browser.clock.now += 61
        response = browser.post(
            "/accept-invitation",
            {"token": invited.token, "email": email or invited.email, "password": password()},
            headers={"X-Request-ID": "same-request-id"},
        )
        answers[label] = (response.status_code, response.content, sorted(response.headers.items()))
        # The same work before the database answers: one Argon2 hash and one TOTP sealing.
        assert (work["hash"] - before["hash"], work["seal"] - before["seal"]) == (1, 1), label
    first = answers["used"]
    assert first[0] == 400
    for label, answer in answers.items():
        assert answer == first, label
    reasons = [r[3]["reason"] for r in audit(services, "auth.invitation.refused")[-5:]]
    assert reasons == list(cases)


def test_two_invited_users_cannot_see_each_others_accounts(
    make_keys: Any, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    alice_browser, alice = sign_up(owner, browser_for, "Alice")
    bob_browser, bob = sign_up(owner, browser_for, "Bob")
    alice_accounts = alice_browser.client.get(f"{AUTH}/session").json()["accounts"]
    bob_accounts = bob_browser.client.get(f"{AUTH}/session").json()["accounts"]
    assert [a["account_id"] for a in alice_accounts] == [str(alice.accounts[0])]
    assert [a["account_id"] for a in bob_accounts] == [str(bob.accounts[0])]
    # Alice cannot make Bob's account her active one.
    alice_browser.clock.now += 61
    switch = alice_browser.post("/account", {"account_id": str(bob.accounts[0])})
    assert switch.status_code == 403


# Disabling ---------------------------------------------------------------------------------------


def test_a_disabled_users_next_request_is_refused_with_401(
    make_keys: Any, services: Services, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    browser, user = sign_up(owner, browser_for)
    assert browser.client.get(f"{AUTH}/session").status_code == 200
    payload = {"user_id": str(user.id), "disabled": True}
    response = step_up_patch(owner, f"/platform/users/{user.id}", "platform.user.disable", payload)
    assert response.status_code == 200, response.text
    assert response.json()["sessions_revoked"] >= 1
    assert browser.client.get(f"{AUTH}/session").status_code == 401
    browser.clock.now += 61
    assert browser.login(user).status_code == 401  # and cannot sign in again
    row = audit(services, "admin.user.disabled")[-1]
    assert row[3]["target"] == str(user.id) and row[3]["result"] == "ok"

    enable = {"user_id": str(user.id), "disabled": False}
    response = step_up_patch(owner, f"/platform/users/{user.id}", "platform.user.enable", enable)
    assert response.status_code == 200, response.text
    browser.clock.now += 61
    browser.sign_in(user)
    assert browser.client.get(f"{AUTH}/session").status_code == 200


def test_the_platform_owner_cannot_disable_themself(make_keys: Any) -> None:
    owner = platform_owner(make_keys)
    payload = {"user_id": str(owner.user.id), "disabled": True}
    path = f"/platform/users/{owner.user.id}"
    response = step_up_patch(owner, path, "platform.user.disable", payload)
    assert response.status_code == 409
    assert response.json()["code"] == "cannot_change_self"


def test_the_path_and_the_signed_payload_must_name_the_same_user(make_keys: Any) -> None:
    owner = platform_owner(make_keys)
    payload = {"user_id": str(uuid.uuid4()), "disabled": True}
    response = step_up_patch(
        owner, f"/platform/users/{uuid.uuid4()}", "platform.user.disable", payload
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_payload"


def test_disabling_an_account_halts_it_and_enabling_does_not_clear_the_halt(
    make_keys: Any, services: Services, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    browser, user = sign_up(owner, browser_for)
    account = user.accounts[0]
    owner_execute(  # the table owner clears the new account's halt, to see it set again
        services, "UPDATE halt_state SET halted = FALSE WHERE account_id = :a", a=account
    )
    path = f"/platform/accounts/{account}"
    off = {"account_id": str(account), "status": "disabled"}
    response = step_up_patch(owner, path, "platform.account.disable", off)
    assert response.status_code == 200, response.text
    assert response.json()["halted"] is True
    on = {"account_id": str(account), "status": "active"}
    assert step_up_patch(owner, path, "platform.account.enable", on).status_code == 200
    halted = owner_rows(
        services, "SELECT halted, level FROM halt_state WHERE account_id = :a", a=account
    )
    assert halted == [(True, "L2")]
    rows = [r for r in audit(services, "admin.account.") if r[2] == account]
    assert [r[0] for r in rows] == ["admin.account.disabled", "admin.account.enabled"]
    del browser


def test_a_disabled_account_disappears_from_its_owners_session(
    make_keys: Any, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    browser, user = sign_up(owner, browser_for)
    account = user.accounts[0]
    off = {"account_id": str(account), "status": "disabled"}
    path = f"/platform/accounts/{account}"
    assert step_up_patch(owner, path, "platform.account.disable", off).status_code == 200
    assert browser.client.get(f"{AUTH}/session").json()["accounts"] == []
    assert browser.client.get("/api/v1/halt").status_code == 403


def test_platform_users_lists_status_only(make_keys: Any, browser_for: Browser) -> None:
    owner = platform_owner(make_keys)
    _, user = sign_up(owner, browser_for)
    response = owner.get("/platform/users")
    assert response.status_code == 200, response.text
    rows = {r["id"]: r for r in response.json()}
    assert set(rows[str(user.id)]) == {
        "id",
        "email",
        "platform_role",
        "disabled",
        "erased",  # TD-07
        "created_at",
    }
    assert rows[str(user.id)]["disabled"] is False
    assert rows[str(user.id)]["email"] == user.email  # opened under the user's data key


# Viewers (owner decision, 8 Dec 2026: no account-existence disclosure) ----------------------------


def membership(services: Services, account: object, user_id: object) -> list[tuple[Any, ...]]:
    return owner_rows(
        services,
        "SELECT role FROM account_memberships WHERE account_id = :a AND user_id = :u",
        a=account,
        u=user_id,
    )


def test_an_account_owner_grants_and_revokes_a_viewer(make_keys: Any, services: Services) -> None:
    alice: KeyClient = make_keys()
    assert alice.register("k1").status_code == 201
    account = alice.user.accounts[0]
    bob = seed_user(services, accounts=0)
    path = f"/accounts/{account}/viewers"
    grant = {"account_id": str(account), "email": bob.email, "access": "grant"}
    response = step_up_post(alice, path, "account.viewer.grant", grant)
    assert response.status_code == 202, response.text
    assert response.json() == {
        "status": "request_recorded",
        "account_id": str(account),
        "access": "grant",
    }
    assert membership(services, account, bob.id) == [("viewer",)]
    row = audit(services, "account.viewer.granted")[-1]
    assert (row[1], row[2], row[3]["viewer"], row[3]["result"]) == (
        alice.user.id,
        account,
        str(bob.id),
        "ok",
    )

    revoke = {"account_id": str(account), "email": bob.email, "access": "revoke"}
    assert step_up_post(alice, path, "account.viewer.revoke", revoke).status_code == 202
    assert membership(services, account, bob.id) == []


def test_a_viewer_grant_is_only_for_the_sessions_own_account(
    make_keys: Any, services: Services
) -> None:
    alice: KeyClient = make_keys()
    assert alice.register("k1").status_code == 201
    other = seed_user(services).accounts[0]
    bob = seed_user(services, accounts=0)
    payload = {"account_id": str(other), "email": bob.email, "access": "grant"}
    response = alice.post(f"/accounts/{other}/viewers", {"payload": payload})
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


def test_the_viewer_answer_does_not_reveal_whether_an_email_is_registered(
    make_keys: Any, services: Services
) -> None:
    alice: KeyClient = make_keys()
    assert alice.register("k1").status_code == 201
    account = alice.user.accounts[0]
    path = f"/accounts/{account}/viewers"
    registered = seed_user(services, accounts=0).email
    cases = {
        "registered": registered,
        "unknown": f"nobody-{uuid.uuid4().hex[:8]}@example.invalid",
        "self": alice.user.email,
    }
    answers = {}
    for label, email in cases.items():
        payload = {"account_id": str(account), "email": email, "access": "grant"}
        response = step_up_post(alice, path, "account.viewer.grant", payload)
        answers[label] = (
            response.status_code,
            response.content,
            response.headers.get("cache-control"),
        )
    assert answers["registered"] == answers["unknown"] == answers["self"]
    assert answers["unknown"][0] == 202
    # The audit rows keep the true outcomes.
    results = [r[3]["result"] for r in audit(services, "account.viewer.granted")[-3:]]
    assert results == ["ok", "not_found", "self"]


def test_viewer_changes_are_limited_to_ten_per_account_owner_per_hour(make_keys: Any) -> None:
    alice: KeyClient = make_keys()
    assert alice.register("k1").status_code == 201
    account = alice.user.accounts[0]
    path = f"/accounts/{account}/viewers"
    codes = []
    for i in range(11):  # no step-up: each attempt still counts, before the step-up check
        payload = {
            "account_id": str(account),
            "email": f"probe-{i}@example.invalid",
            "access": "grant",
        }
        codes.append(alice.post(path, {"payload": payload}).status_code)
    assert codes == [403] * 10 + [429]
