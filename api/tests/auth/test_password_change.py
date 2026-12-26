"""TD-31 Part A (#254, A66): a signed-in user changes their own password."""

from __future__ import annotations

import secrets
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from tradeapi.auth.devices import DEVICE_COOKIE
from tradeapi.auth.routes import SESSION_COOKIE
from tradeapi.auth.totp import INTERVAL

from ..conftest import LogCapture
from .conftest import (
    AUTH,
    AuthClient,
    AuthFactory,
    SeededUser,
    Services,
    audit_actions,
    owner_execute,
    owner_rows,
    require_services,
    seed_user,
)
from .races import MOMENTS, Moment, during

require_services()

SESSION = f"{AUTH}/session"


def new_password() -> str:
    return secrets.token_urlsafe(18)


def change(
    auth: AuthClient,
    user: SeededUser,
    new: str,
    *,
    current: str | None = None,
    code: str | None = None,
) -> httpx.Response:
    auth.clock.now += INTERVAL  # a fresh code
    body = {
        "current_password": current or user.password,
        "new_password": new,
        "code": code or auth.code(user),
    }
    return auth.post("/password", body)


def signed_in(auth: AuthClient) -> bool:
    return bool(auth.client.get(SESSION).status_code == 200)


def test_the_new_password_works_and_the_old_one_does_not(
    auth: AuthClient, make_auth: AuthFactory, services: Services
) -> None:
    user, new = seed_user(services), new_password()
    auth.sign_in(user)
    response = change(auth, user, new)
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "changed", "other_sessions_ended": 0}
    assert response.headers["cache-control"] == "no-store"
    other = make_auth()
    assert other.login(user).status_code == 401
    assert other.login(user, new).status_code == 200


def test_every_other_session_ends_and_this_browser_stays_signed_in(
    auth: AuthClient, make_auth: AuthFactory, services: Services
) -> None:
    user, bystander = seed_user(services), seed_user(services)
    first, second, someone = make_auth(), make_auth(), make_auth()
    for step, client in enumerate((first, second, auth)):
        client.clock.now += 3 * INTERVAL * step  # one code each
        client.sign_in(user)
    someone.sign_in(bystander)
    before = auth.client.get(SESSION).json()
    old = {SESSION_COOKIE: auth.last[SESSION_COOKIE]}

    response = change(auth, user, new_password())
    assert response.json()["other_sessions_ended"] == 2
    assert not signed_in(first)
    assert not signed_in(second)
    assert signed_in(someone)
    after = auth.client.get(SESSION).json()
    for field in ("context", "active_account_id", "expires_at"):  # never a longer sign-in
        assert after[field] == before[field]
    auth.use_cookies(old)
    assert not signed_in(auth)  # the session was rotated


def test_remembered_devices_are_forgotten_except_this_one(
    auth: AuthClient, make_auth: AuthFactory, services: Services
) -> None:
    user = seed_user(services)
    other = make_auth()
    other.sign_in(user)
    auth.clock.now += 3 * INTERVAL
    auth.sign_in(user)
    old = auth.last[DEVICE_COOKIE]
    assert change(auth, user, new_password()).status_code == 200
    assert auth.last[DEVICE_COOKIE] != old
    live = "SELECT count(*) FROM login_devices WHERE user_id = :u AND revoked_at IS NULL"
    assert owner_rows(services, live, u=user.id) == [(1,)]


@pytest.mark.parametrize("wrong", ["password", "code"])
def test_a_wrong_password_and_a_wrong_code_get_one_answer_and_change_nothing(
    auth: AuthClient, make_auth: AuthFactory, services: Services, wrong: str
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    auth.clock.now += INTERVAL
    good = auth.code(user)
    bad = f"{(int(good) + 1) % 1_000_000:06d}"
    auth.clock.now -= INTERVAL
    response = change(
        auth,
        user,
        new_password(),
        current="not the password" if wrong == "password" else None,
        code=bad if wrong == "code" else None,
    )
    assert response.status_code == 403
    assert response.json()["code"] == "password_change_refused"
    assert response.json()["message"] == "Wrong current password or code"
    assert signed_in(auth)
    assert audit_actions(services, user.id)[-1] == "auth.password.change_failed"
    if wrong == "password":  # the code was not looked at, so it still works
        auth.clock.now -= INTERVAL
        assert change(auth, user, new_password()).status_code == 200
    else:
        assert make_auth().login(user).status_code == 200


def test_a_used_code_is_refused(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    used = auth.code(user)
    auth.clock.now -= INTERVAL  # change() moves the clock back to the code's own step
    assert change(auth, user, new_password(), code=used).status_code == 403


def test_guessing_the_current_password_is_slowed_like_a_sign_in(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    for _ in range(5):
        assert change(auth, user, new_password(), current="wrong").status_code == 403
    slowed = change(auth, user, new_password())
    assert slowed.status_code == 429
    assert slowed.json()["code"] == "throttled"


@pytest.mark.parametrize("new", ["short", "x" * 1025])
def test_the_new_password_follows_the_length_rules(
    auth: AuthClient, services: Services, new: str
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    assert change(auth, user, new).status_code == 422


def test_the_same_password_again_is_refused(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    response = change(auth, user, user.password)
    assert (response.status_code, response.json()["code"]) == (422, "password_unchanged")


def test_it_needs_a_session_and_the_csrf_token(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    assert change(auth, user, new_password()).status_code == 401
    auth.sign_in(user)
    body = {"current_password": user.password, "new_password": new_password(), "code": "000000"}
    refused = auth.post("/password", body, csrf=False)
    assert (refused.status_code, refused.json()["code"]) == (403, "csrf_failed")


def test_a_user_disabled_meanwhile_cannot_change_it(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    owner_execute(services, "UPDATE users SET disabled_at = now() WHERE id = :u", u=user.id)
    assert change(auth, user, new_password()).status_code == 401


def test_of_two_changes_at_once_exactly_one_succeeds(
    auth: AuthClient, make_auth: AuthFactory, services: Services
) -> None:
    user = seed_user(services)
    other = make_auth()
    other.sign_in(user)
    auth.clock.now += 3 * INTERVAL
    auth.sign_in(user)
    other.clock.now = auth.clock.now + INTERVAL  # two different codes, both good
    with ThreadPoolExecutor(2) as pool:
        tries = [pool.submit(change, client, user, new_password()) for client in (auth, other)]
        statuses = sorted(t.result().status_code for t in tries)
    assert statuses[0] == 200
    assert statuses[1] in {401, 403}


@pytest.mark.parametrize("moment", MOMENTS)
@pytest.mark.parametrize("path", ["/account", "/context"])
def test_a_session_being_replaced_does_not_outlive_the_change(
    make_auth: AuthFactory,
    services: Services,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    moment: Moment,
) -> None:
    user = seed_user(services)
    auth, other = make_auth(), make_auth()
    other.sign_in(user)
    auth.clock.now += 3 * INTERVAL
    auth.sign_in(user)
    auth.clock.now += 3 * INTERVAL  # change() uses a later code than the switch below
    other.clock.now = auth.clock.now
    body = {"account_id": str(user.accounts[0])}
    if path == "/context":
        body = {"context": "viewer", "code": other.code(user)}
    changed = during(monkeypatch, moment, lambda: change(auth, user, new_password()))
    switched = other.post(path, body)
    assert changed().status_code == 200
    assert switched.status_code == (401 if moment == "before_the_lock" else 200)
    assert not signed_in(other)
    assert signed_in(auth)


def test_a_session_that_ended_meanwhile_cannot_change_the_password(
    auth: AuthClient, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    end = "UPDATE sessions SET revoked_at = now() WHERE user_id = :u"
    ended = during(monkeypatch, "before_the_lock", lambda: owner_execute(services, end, u=user.id))
    assert change(auth, user, new_password()).status_code == 401
    ended()
    assert not signed_in(auth)


def test_the_change_is_audited_without_any_password(
    auth: AuthClient, services: Services, logs: LogCapture
) -> None:
    user, new = seed_user(services), new_password()
    auth.sign_in(user)
    assert change(auth, user, new).status_code == 200
    sql = "SELECT action, details::text FROM audit_log WHERE actor_user_id = :id ORDER BY id"
    rows = owner_rows(services, sql, id=user.id)
    assert rows[-1][0] == "auth.password.changed"
    written = logs.stream.getvalue() + "".join(str(r[1]) for r in rows)
    assert new not in written
    assert user.password not in written
    assert "argon2" not in written
