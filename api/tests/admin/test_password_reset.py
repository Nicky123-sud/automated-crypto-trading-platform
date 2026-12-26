"""TD-54 (#381): the platform owner makes a one-time link, the person sets a new password."""

from __future__ import annotations

import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from tradeapi.auth.totp import INTERVAL

from ..auth.conftest import (
    AUTH,
    AuthClient,
    SeededUser,
    Services,
    audit_actions,
    owner_execute,
    owner_rows,
    require_services,
    seed_user,
    set_local,
)
from ..auth.races import MOMENTS, Moment, during
from ..conftest import LogCapture
from ..owner.conftest import KeyClient
from .conftest import Browser, admin_context, step_up_post

require_services()

ACTION = "platform.user.password_reset"
REFUSED = (400, "invalid_reset")


@pytest.fixture
def owner(make_keys: Any) -> KeyClient:
    client: KeyClient = make_keys(platform_role="owner", accounts=0)
    assert client.register("k1").status_code == 201
    admin_context(client)
    return client


def ask(owner: KeyClient, user_id: object) -> httpx.Response:
    path = f"/platform/users/{user_id}/password-reset"
    return step_up_post(owner, path, ACTION, {"user_id": str(user_id)})


def link(owner: KeyClient, user: SeededUser) -> str:
    response = ask(owner, user.id)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["reset_path"] == f"/reset#token={body['token']}"
    return str(body["token"])


def reset(
    browser: AuthClient,
    user: SeededUser,
    token: str,
    new: str,
    **change: str | None,
) -> httpx.Response:
    browser.clock.now += 61  # a fresh code and a fresh rate-limit window
    return browser.post(
        "/reset-password",
        {
            "token": token,
            "email": change.get("email") or user.email,
            "new_password": new,
            "code": change.get("code") or browser.code(user),
        },
    )


def wrong_code(browser: AuthClient, user: SeededUser) -> str:
    browser.clock.now += 61
    good = int(browser.code(user))
    browser.clock.now -= 61
    return f"{(good + 1) % 1_000_000:06d}"


def outcome(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, str(response.json().get("code"))


def new_password() -> str:
    return secrets.token_urlsafe(18)


def test_the_link_sets_a_new_password_once_and_ends_every_session(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user, new = seed_user(services), new_password()
    before, guest = browser_for(owner), browser_for(owner)
    before.sign_in(user)
    token = link(owner, user)
    assert before.client.get(f"{AUTH}/session").status_code == 200  # a link alone ends nothing

    response = reset(guest, user, token, new)
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "changed", "next": "login"}
    assert response.headers["cache-control"] == "no-store"
    assert guest.client.get(f"{AUTH}/session").status_code == 401  # it does not sign in
    assert before.client.get(f"{AUTH}/session").status_code == 401
    assert guest.login(user).status_code == 401
    assert guest.login(user, new).status_code == 200
    live = "SELECT count(*) FROM login_devices WHERE user_id = :u AND revoked_at IS NULL"
    assert owner_rows(services, live, u=user.id) == [(0,)]
    assert outcome(reset(guest, user, token, new_password())) == REFUSED


@pytest.mark.parametrize(
    "case", ["unknown", "replaced", "expired", "other email", "unknown email", "disabled", "code"]
)
def test_every_refusal_is_the_same_and_changes_nothing(
    owner: KeyClient, browser_for: Browser, services: Services, case: str
) -> None:
    user, other = seed_user(services), seed_user(services)
    guest = browser_for(owner)
    token = link(owner, user)
    email = {"other email": other.email, "unknown email": f"{uuid.uuid4().hex}@example.invalid"}
    if case == "unknown":
        token = secrets.token_urlsafe(32)
    elif case == "replaced":
        link(owner, user)
    elif case == "expired":
        with services.owner.begin() as conn:
            set_local(conn, "app.scope", "platform")
            conn.execute(
                text(
                    "UPDATE password_resets SET created_at = now() - interval '25 hours',"
                    " expires_at = now() - interval '1 hour' WHERE user_id = :u"
                ),
                {"u": user.id},
            )
    elif case == "disabled":
        owner_execute(services, "UPDATE users SET disabled_at = now() WHERE id = :u", u=user.id)
    code = wrong_code(guest, user) if case == "code" else None
    request_id = {"X-Request-ID": "same"}
    guest.client.headers.update(request_id)
    refused = reset(guest, user, token, new_password(), email=email.get(case), code=code)
    baseline = browser_for(owner)
    baseline.client.headers.update(request_id)
    unknown = reset(baseline, other, secrets.token_urlsafe(32), new_password())
    assert outcome(refused) == REFUSED
    assert refused.content == unknown.content
    if case != "disabled":
        assert browser_for(owner).login(user).status_code == 200  # the old password still works


def test_a_wrong_code_leaves_the_link_and_the_fifth_ends_it(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user = seed_user(services)
    token = link(owner, user)
    for _ in range(4):  # another address each time, so the throttle is not what stops it
        guest = browser_for(owner)
        code = wrong_code(guest, user)
        assert outcome(reset(guest, user, token, new_password(), code=code)) == REFUSED
    assert owner_open_links(services, user) == 1
    guest = browser_for(owner)
    code = wrong_code(guest, user)
    assert outcome(reset(guest, user, token, new_password(), code=code)) == REFUSED
    assert owner_open_links(services, user) == 0
    reasons = owner_rows(
        services,
        "SELECT details->>'reason', details->>'link_ended' FROM audit_log"
        " WHERE actor_user_id = :u AND action = 'auth.password.reset_refused' ORDER BY id",
        u=user.id,
    )
    assert reasons == [("code", None)] * 4 + [("code", "true")]


def owner_open_links(services: Services, user: SeededUser) -> int:
    counted = owner_rows(
        services, "SELECT count(*) FROM password_resets WHERE user_id = :u", u=user.id
    )
    return int(counted[0][0])


def test_guessing_is_slowed_like_a_sign_in(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user, guest = seed_user(services), browser_for(owner)
    token = secrets.token_urlsafe(32)
    answers = []
    for _ in range(6):
        body = {"token": token, "email": user.email, "new_password": new_password()}
        answers.append(guest.post("/reset-password", {**body, "code": "000000"}).status_code)
    assert answers == [400] * 5 + [429]


def test_of_two_uses_at_once_exactly_one_succeeds(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user = seed_user(services)
    token = link(owner, user)
    first, second = browser_for(owner), browser_for(owner)
    for client in (first, second):
        client.get_csrf()
    codes = []
    for client in (first, second):  # two different codes, both good
        client.clock.now += INTERVAL
        codes.append(client.code(user))
    bodies = [
        {"token": token, "email": user.email, "new_password": new_password(), "code": code}
        for code in codes
    ]
    with ThreadPoolExecutor(2) as pool:
        tries = [
            pool.submit(client.post, "/reset-password", body)
            for client, body in zip((first, second), bodies, strict=True)
        ]
        assert sorted(t.result().status_code for t in tries) == [200, 400]


@pytest.mark.parametrize("moment", MOMENTS)
def test_a_session_being_replaced_does_not_outlive_the_reset(
    owner: KeyClient,
    browser_for: Browser,
    services: Services,
    monkeypatch: pytest.MonkeyPatch,
    moment: Moment,
) -> None:
    user = seed_user(services)
    other, guest = browser_for(owner), browser_for(owner)
    other.sign_in(user)
    token = link(owner, user)
    guest.get_csrf()
    done = during(monkeypatch, moment, lambda: reset(guest, user, token, new_password()))
    switched = other.post("/account", {"account_id": str(user.accounts[0])})
    assert done().status_code == 200
    assert switched.status_code == (401 if moment == "before_the_lock" else 200)
    assert other.client.get(f"{AUTH}/session").status_code == 401


def test_only_the_platform_owner_with_a_key_can_make_a_link(
    make_keys: Any, owner: KeyClient, services: Services
) -> None:
    user = seed_user(services)
    path = f"/platform/users/{user.id}/password-reset"
    bare = owner.post(path, {"payload": {"user_id": str(user.id)}})
    assert bare.status_code in {403, 422}
    proof = owner.proof("k1", ACTION, {"user_id": str(user.id)})
    other = seed_user(services)
    swapped = owner.post(
        f"/platform/users/{other.id}/password-reset",
        {"payload": {"user_id": str(user.id)}, "step_up": proof},
    )
    assert outcome(swapped) == (422, "invalid_payload")
    for role in ("admin", "none"):
        client = make_keys(platform_role=role)
        assert client.register("k1").status_code == 201
        if role == "admin":
            admin_context(client)
        refused = client.post(path, {"payload": {"user_id": str(user.id)}, "step_up": proof})
        assert refused.status_code == 403
    assert owner_open_links(services, user) == 0


def test_no_link_for_an_owner_a_disabled_or_an_unknown_user(
    owner: KeyClient, services: Services
) -> None:
    disabled = seed_user(services, disabled=True)
    assert outcome(ask(owner, owner.user.id)) == (409, "cannot_reset_owner")
    assert outcome(ask(owner, disabled.id)) == (409, "user_not_active")
    assert outcome(ask(owner, uuid.uuid4())) == (404, "not_found")


def test_both_steps_are_audited_and_nothing_secret_is_written(
    owner: KeyClient, browser_for: Browser, services: Services, logs: LogCapture
) -> None:
    user, new = seed_user(services), new_password()
    token = link(owner, user)
    assert reset(browser_for(owner), user, token, new).status_code == 200
    assert "admin.user.password_reset_link" in audit_actions(services, owner.user.id)
    assert audit_actions(services, user.id)[-1] == "auth.password.reset"
    rows = str(owner_rows(services, "SELECT details::text FROM audit_log"))
    for value in (token, new, user.email):
        assert value not in rows
        assert value not in logs.stream.getvalue()
