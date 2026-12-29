"""TD-31 Part B (#254, A82): a leaked password is refused where one is set, and told at sign-in.

The list used here holds one made-up password, so no known password is needed in these tests."""

from __future__ import annotations

import secrets
from typing import Any

import httpx
import pytest

from tradeapi.auth.leaked import LeakedPasswords, digest
from tradeapi.auth.totp import INTERVAL

from ..auth.conftest import (
    AUTH,
    FAST_HASHER,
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
from .conftest import Browser, accept, as_seeded, invite
from .test_invitations import platform_owner
from .test_password_reset import link, reset, wrong_code

require_services()

LEAKED = "made-up-" + secrets.token_hex(12)
OTHER = secrets.token_urlsafe(18)
REFUSED = {
    "code": "password_leaked",
    "message": "This password is on a public list of leaked passwords. Choose another one",
}


def with_list(client: AuthClient) -> AuthClient:
    client.client.app.state.auth.leaked = LeakedPasswords(digest(LEAKED))  # type: ignore[attr-defined]
    return client


@pytest.fixture
def owner(make_keys: Any) -> KeyClient:
    return platform_owner(make_keys)


@pytest.fixture
def auth(owner: KeyClient, browser_for: Browser) -> AuthClient:
    """Another browser on the same API, signed out."""
    return with_list(browser_for(owner))


def refused(response: httpx.Response) -> None:
    assert response.status_code == 422, response.text
    assert {k: response.json()[k] for k in REFUSED} == REFUSED
    assert "set-cookie" not in response.headers


def rows(services: Services, stage: str, user: object = None) -> list[tuple[Any, ...]]:
    return owner_rows(
        services,
        "SELECT actor_user_id, details FROM audit_log WHERE action = 'auth.password.leaked_refused'"
        " AND details->>'stage' = :s AND actor_user_id IS NOT DISTINCT FROM CAST(:id AS uuid)"
        " ORDER BY id",
        s=stage,
        id=user,
    )


def session(auth: AuthClient) -> dict[str, Any]:
    response = auth.client.get(f"{AUTH}/session")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def change(auth: AuthClient, user: SeededUser, new: str, **other: str) -> httpx.Response:
    return auth.post(
        "/password",
        {"current_password": user.password, "new_password": new, "code": auth.code(user)} | other,
    )


def user_with_leaked(services: Services, **kinds: Any) -> SeededUser:
    user = seed_user(services, **kinds)
    owner_execute(
        services,
        "UPDATE users SET password_hash = :h WHERE id = :u",
        h=FAST_HASHER.hash(LEAKED),
        u=user.id,
    )
    return SeededUser(user.id, user.email, LEAKED, user.secret, user.accounts)


# Setting a password ------------------------------------------------------------------------------


@pytest.mark.parametrize("typed", [LEAKED, LEAKED.upper()])
def test_a_change_to_a_leaked_password_changes_nothing_and_the_code_stays_good(
    auth: AuthClient, services: Services, logs: LogCapture, typed: str
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    auth.clock.now += INTERVAL
    refused(change(auth, user, typed))
    assert rows(services, "change", user.id) == [(user.id, {"stage": "change"})]
    assert session(auth)["password_leaked"] is False
    written = logs.stream.getvalue() + str(owner_rows(services, "SELECT details FROM audit_log"))
    assert typed not in written
    assert digest(typed).hex() not in written
    assert change(auth, user, OTHER).status_code == 200  # the same code, another password


@pytest.mark.parametrize("wrong", ["password", "code"])
def test_the_list_is_not_asked_before_the_password_and_the_code_are_right(
    auth: AuthClient, services: Services, wrong: str
) -> None:
    """Otherwise the answer would tell somebody at an open browser that a guess was right."""
    user = seed_user(services)
    auth.sign_in(user)
    auth.clock.now += INTERVAL
    bad = (
        {"current_password": secrets.token_urlsafe(18)}
        if wrong == "password"
        else {"code": wrong_code(auth, user)}
    )
    leaked, clean = change(auth, user, LEAKED, **bad), change(auth, user, OTHER, **bad)
    assert leaked.status_code == clean.status_code == 403
    assert leaked.json()["code"] == clean.json()["code"] == "password_change_refused"
    assert rows(services, "change", user.id) == []


def test_a_reset_link_survives_a_leaked_password(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user = seed_user(services)
    guest = with_list(browser_for(owner))
    token = link(owner, user)
    refused(reset(guest, user, token, LEAKED))
    assert rows(services, "reset", user.id) == [(user.id, {"stage": "reset"})]
    tries = "SELECT failed_codes FROM password_resets WHERE user_id = :u"
    assert owner_rows(services, tries, u=user.id) == [(0,)]
    # The same code at once, with another password.
    body = {"token": token, "email": user.email, "new_password": OTHER, "code": guest.code(user)}
    assert guest.post("/reset-password", body).status_code == 200


def test_a_bad_reset_link_never_answers_about_the_list(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user = seed_user(services)
    guest = with_list(browser_for(owner))
    token = link(owner, user)
    for response in (
        reset(guest, user, secrets.token_urlsafe(32), LEAKED),
        reset(guest, user, token, LEAKED, email="another@example.invalid"),
        reset(guest, user, token, LEAKED, code=wrong_code(guest, user)),
    ):
        assert (response.status_code, response.json()["code"]) == (400, "invalid_reset")
    assert rows(services, "reset", user.id) == []


def test_an_invitation_survives_a_leaked_password(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    invited = invite(owner, "New account")
    browser = with_list(browser_for(owner))
    before = owner_rows(services, "SELECT count(*) FROM users")
    refused(accept(browser, invited, LEAKED))
    assert owner_rows(services, "SELECT count(*) FROM users") == before
    assert rows(services, "invitation")[-1] == (None, {"stage": "invitation"})
    # The second refusal from this address within 15 minutes is counted, not written.
    count = len(rows(services, "invitation"))
    refused(accept(browser, invited, LEAKED))
    assert len(rows(services, "invitation")) == count
    done = accept(browser, invited, OTHER)
    assert done.status_code == 201, done.text
    # The same password with a used invitation: the answer of every refused invitation.
    again = accept(browser, invited, LEAKED)
    assert again.json()["code"] == "invalid_invitation"
    browser.clock.now += 61
    browser.sign_in(as_seeded(done.json(), invited.email, OTHER))


# A password already in use -----------------------------------------------------------------------


def test_a_person_who_uses_one_signs_in_and_is_told_until_it_is_changed(
    auth: AuthClient, services: Services
) -> None:
    user = user_with_leaked(services, platform_role="owner", accounts=2)
    signed = auth.sign_in(user)
    assert "leaked" not in signed.text
    assert session(auth)["password_leaked"] is True

    switched = auth.post("/account", {"account_id": str(user.accounts[1])})
    assert switched.status_code == 200, switched.text
    assert session(auth)["password_leaked"] is True
    auth.clock.now += INTERVAL
    admin = auth.post("/context", {"context": "admin", "code": auth.code(user)})
    assert admin.status_code == 200, admin.text
    assert session(auth)["password_leaked"] is True

    auth.clock.now += INTERVAL
    assert change(auth, user, OTHER).status_code == 200
    assert session(auth)["password_leaked"] is False


def test_the_password_step_does_not_say_it(auth: AuthClient, services: Services) -> None:
    """Whoever has only the password learns nothing more from it."""
    user, plain = user_with_leaked(services), seed_user(services)
    assert auth.login(user).json() == auth.login(plain).json() == {"next": "totp"}
