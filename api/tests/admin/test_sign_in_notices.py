"""TD-31 Part C (#254, A82): the person's own sign-in notices, after the real actions."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from tradeapi.auth.totp import INTERVAL

from ..auth.conftest import (
    AUTH,
    AuthClient,
    SeededUser,
    Services,
    owner_execute,
    owner_rows,
    require_services,
    seed_user,
)
from ..conftest import LogCapture
from ..owner.conftest import KeyClient
from .conftest import Browser
from .test_invitations import platform_owner
from .test_password_reset import link

require_services()

NOTICES = f"{AUTH}/notices"


@pytest.fixture
def owner(make_keys: Any) -> KeyClient:
    return platform_owner(make_keys)


@pytest.fixture
def auth(owner: KeyClient, browser_for: Browser) -> AuthClient:
    return browser_for(owner)


def read(auth: AuthClient) -> dict[str, Any]:
    response = auth.client.get(NOTICES)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body: dict[str, Any] = response.json()
    assert set(body) == {"notices", "unseen", "as_of"}
    assert all(set(n) == {"kind", "occurred_at", "seen"} for n in body["notices"])
    return body


def kinds(auth: AuthClient) -> list[str]:
    return [n["kind"] for n in read(auth)["notices"]]


def test_the_persons_own_changes_are_told_and_nobody_elses(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user, viewer = seed_user(services), seed_user(services, accounts=0)
    owner_execute(
        services,
        "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :u, 'viewer')",
        a=user.accounts[0],
        u=viewer.id,
    )
    mine, theirs = browser_for(owner), browser_for(owner)
    mine.sign_in(user)
    theirs.sign_in(viewer)
    assert read(mine)["notices"] == [] and read(mine)["unseen"] == 0

    mine.clock.now += INTERVAL
    new = secrets.token_urlsafe(18)
    body = {"current_password": user.password, "new_password": new, "code": mine.code(user)}
    assert mine.post("/password", body).status_code == 200
    assert kinds(mine) == ["password_changed"]
    assert kinds(theirs) == []
    # The platform owner's own list holds the owner's own key, in either view.
    assert [n["kind"] for n in owner.get("/auth/notices").json()["notices"]] == ["key_added"]


def test_a_password_link_is_told_at_the_next_sign_in(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user, new = seed_user(services), secrets.token_urlsafe(18)
    guest = browser_for(owner)
    token = link(owner, user)
    guest.clock.now += 61
    body = {"token": token, "email": user.email, "new_password": new, "code": guest.code(user)}
    assert guest.post("/reset-password", body).status_code == 200
    guest.clock.now += 61
    guest.sign_in(SeededUser(user.id, user.email, new, user.secret, user.accounts))
    assert kinds(guest) == ["password_reset"]


def test_a_removed_key_is_told(make_keys: Any) -> None:
    client: KeyClient = make_keys()
    assert client.register("one").status_code == 201
    assert client.register("two", via="one").status_code == 201
    listed = client.get("/webauthn/credentials").json()
    target = next(k["id"] for k in listed if k["label"] == "two")
    payload = {"credential_id": target}
    proof = client.proof("one", "webauthn.revoke", payload)
    done = client.post(
        f"/webauthn/credentials/{target}/revoke", {"payload": payload, "step_up": proof}
    )
    assert done.status_code == 200, done.text
    assert kinds(client.auth) == ["key_removed", "key_added", "key_added"]


# A used code -------------------------------------------------------------------------------------

Present = Callable[[AuthClient, SeededUser, str], httpx.Response]


def at_sign_in(auth: AuthClient, user: SeededUser, code: str) -> httpx.Response:
    assert auth.login(user).status_code == 200
    return auth.post("/totp", {"code": code})


def at_the_admin_view(auth: AuthClient, user: SeededUser, code: str) -> httpx.Response:
    return auth.post("/context", {"context": "admin", "code": code})


def at_the_password_change(auth: AuthClient, user: SeededUser, code: str) -> httpx.Response:
    new = secrets.token_urlsafe(18)
    body = {"current_password": user.password, "new_password": new, "code": code}
    return auth.post("/password", body)


def at_the_first_key(auth: AuthClient, user: SeededUser, code: str) -> httpx.Response:
    response: httpx.Response = auth.client.post(
        "/api/v1/webauthn/register/options",
        json={"payload": {"label": "first"}, "code": code},
        headers={"X-CSRF-Token": auth.csrf_token},
    )
    return response


def answer(response: httpx.Response) -> tuple[Any, ...]:
    body = response.json()
    body.pop("request_id", None)  # every answer has its own
    headers = {k: v for k, v in response.headers.items() if k != "x-request-id"}
    return response.status_code, body, headers


@pytest.mark.parametrize(
    "present", [at_sign_in, at_the_admin_view, at_the_password_change, at_the_first_key]
)
def test_a_used_code_is_told_and_answered_like_a_wrong_one(
    auth: AuthClient, services: Services, present: Present
) -> None:
    user = seed_user(services, platform_role="owner")
    auth.sign_in(user)
    used = auth.code(user)  # the one that sign-in just took
    near = {auth.code(user, n) for n in (-1, 0, 1)}
    wrong = next(c for c in ("000000", "111111", "222222", "333333") if c not in near)

    first = answer(present(auth, user, wrong))
    assert first[0] in (401, 403)
    assert kinds(auth) == []  # an ordinary wrong code
    assert answer(present(auth, user, used)) == first
    assert kinds(auth) == ["code_reused"]


def test_a_used_code_with_a_password_link_is_told_too(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user = seed_user(services)
    auth, guest = browser_for(owner), browser_for(owner)
    auth.sign_in(user)
    token = link(owner, user)
    guest.clock.now = auth.clock.now = auth.clock.now + 61
    auth.sign_in(user)
    guest.clock.now = auth.clock.now
    used = auth.code(user)
    wrong = f"{(int(used) + 1) % 1_000_000:06d}"
    body = {"token": token, "email": user.email, "new_password": secrets.token_urlsafe(18)}
    refused = answer(guest.post("/reset-password", body | {"code": wrong}))
    assert refused[1]["code"] == "invalid_reset"
    assert kinds(auth) == []
    assert answer(guest.post("/reset-password", body | {"code": used})) == refused
    assert kinds(auth) == ["code_reused"]


# Marking as seen ---------------------------------------------------------------------------------


def test_seen_empties_the_number_and_never_the_list(
    auth: AuthClient, services: Services, logs: LogCapture
) -> None:
    user = seed_user(services, platform_role="owner")
    auth.sign_in(user)
    at_the_admin_view(auth, user, auth.code(user))
    before = read(auth)
    assert before["unseen"] == 1
    newest = before["notices"][0]["occurred_at"]
    assert auth.post("/notices/seen", {"newest": newest}).json() == {"status": "seen"}
    after = read(auth)
    assert after["unseen"] == 0
    assert after["notices"] == [before["notices"][0] | {"seen": True}]
    at_the_admin_view(auth, user, auth.code(user))
    assert [n["seen"] for n in read(auth)["notices"]] == [False, True]


def test_seen_needs_ones_own_notice_the_session_and_the_csrf_token(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user, other = seed_user(services, platform_role="owner"), seed_user(services)
    mine, theirs, guest = browser_for(owner), browser_for(owner), browser_for(owner)
    theirs.sign_in(other)
    mine.sign_in(user)  # last, so that its code is still the current one
    at_the_admin_view(mine, user, mine.code(user))
    newest = {"newest": read(mine)["notices"][0]["occurred_at"]}
    assert theirs.post("/notices/seen", newest).status_code == 404
    assert guest.post("/notices/seen", newest).status_code == 401
    assert guest.client.get(NOTICES).status_code == 401
    assert mine.post("/notices/seen", newest, csrf=False).status_code == 403
    assert mine.post("/notices/seen", {"newest": "2026-01-01T00:00:00"}).status_code == 422
    assert read(mine)["unseen"] == 1
    held = "SELECT count(*) FROM sign_in_notices_seen WHERE user_id = :u"
    assert owner_rows(services, held, u=other.id) == [(0,)]
