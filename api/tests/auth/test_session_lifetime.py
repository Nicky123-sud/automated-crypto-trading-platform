"""TD-32 (#255, A67): 12 hours absolute, 30 minutes idle, and the user's own session list."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from tradeapi.auth.agents import agent_class
from tradeapi.auth.csrf import CSRF_COOKIE
from tradeapi.auth.routes import SESSION_COOKIE
from tradeapi.auth.sessions import MAX_ABSOLUTE, MAX_IDLE, SessionLimits

from ..conftest import make_settings
from .conftest import (
    AUTH,
    AuthClient,
    AuthFactory,
    SeededUser,
    Services,
    owner_execute,
    owner_rows,
    require_services,
    seed_user,
)

require_services()

SESSION, SESSIONS = f"{AUTH}/session", f"{AUTH}/sessions"
FIELDS = {
    "id",
    "context",
    "created_at",
    "last_seen_at",
    "expires_at",
    "browser",
    "system",
    "current",
}
CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko)"
    " Chrome/143.0.0.0 Safari/537.36"
)


def age(services: Services, user: SeededUser, **columns: str) -> None:
    """Move a session's times back, as the owner, past the trigger that writes the present time."""
    changes = ", ".join(f"{name} = {name} - interval '{by}'" for name, by in columns.items())
    with services.owner.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE sessions DISABLE TRIGGER session_seen_now")
        conn.exec_driver_sql(f"UPDATE sessions SET {changes} WHERE user_id = '{user.id}'")  # noqa: S608
        conn.exec_driver_sql("ALTER TABLE sessions ENABLE TRIGGER session_seen_now")


def last_seen(services: Services, user: SeededUser) -> datetime:
    ((seen,),) = owner_rows(
        services,
        "SELECT last_seen_at FROM sessions WHERE user_id = :u AND revoked_at IS NULL",
        u=user.id,
    )
    assert isinstance(seen, datetime)
    return seen


def listed(auth: AuthClient) -> list[dict[str, Any]]:
    response = auth.client.get(SESSIONS)
    assert response.status_code == 200, response.text
    sessions: list[dict[str, Any]] = response.json()["sessions"]
    return sessions


def end(auth: AuthClient, session_id: str) -> Any:
    csrf = auth.client.get(f"{AUTH}/csrf").json()["csrf"]
    return auth.client.delete(f"{SESSIONS}/{session_id}", headers={"X-CSRF-Token": csrf})


# The two limits ----------------------------------------------------------------------------------


def test_changing_the_view_does_not_extend_the_twelve_hours(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services, platform_role="admin")
    auth.sign_in(user)
    age(services, user, created_at="5 hours", expires_at="5 hours")
    before = auth.client.get(SESSION).json()["expires_at"]
    for context in ("admin", "viewer"):
        auth.clock.now += 30
        assert auth.post("/context", {"context": context, "code": auth.code(user)}).is_success
        assert auth.client.get(SESSION).json()["expires_at"] == before


@pytest.mark.parametrize("context", ["viewer", "admin"])
def test_a_session_lasts_twelve_hours_at_most(
    auth: AuthClient, services: Services, context: str
) -> None:
    user = seed_user(services, platform_role="admin")
    auth.sign_in(user)
    if context == "admin":
        auth.clock.now += 30
        assert auth.post("/context", {"context": "admin", "code": auth.code(user)}).is_success
    body = auth.client.get(SESSION).json()
    assert body["context"] == context
    left = datetime.fromisoformat(body["expires_at"]) - datetime.fromisoformat(body["as_of"])
    assert timedelta(hours=11, minutes=59) < left <= timedelta(hours=12)

    # In use to the end, and over twelve hours after it began.
    age(services, user, created_at="11 hours 59 minutes", expires_at="11 hours 59 minutes")
    assert auth.client.get(SESSION).status_code == 200
    age(services, user, created_at="1 minute", expires_at="1 minute")
    assert auth.client.get(SESSION).status_code == 401


@pytest.mark.parametrize("context", ["viewer", "admin"])
def test_thirty_idle_minutes_end_a_session(
    auth: AuthClient, services: Services, context: str
) -> None:
    user = seed_user(services, platform_role="admin")
    auth.sign_in(user)
    if context == "admin":
        auth.clock.now += 30
        assert auth.post("/context", {"context": "admin", "code": auth.code(user)}).is_success
    age(services, user, last_seen_at="29 minutes")
    assert auth.client.get(SESSION).status_code == 200  # and the idle time starts again
    age(services, user, last_seen_at="29 minutes")
    assert auth.client.get(SESSION).status_code == 200
    age(services, user, last_seen_at="30 minutes")
    assert auth.client.get(SESSION).status_code == 401
    assert auth.client.get("/api/v1/halt").status_code == 401  # every signed-in route


def test_a_page_that_refreshes_itself_does_not_keep_the_session_alive(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    age(services, user, last_seen_at="29 minutes")
    before = last_seen(services, user)
    background = {"X-Background": "1"}
    assert auth.client.get(SESSION, headers=background).status_code == 200
    assert auth.client.get("/api/v1/halt", headers=background).status_code == 200
    assert last_seen(services, user) == before
    age(services, user, last_seen_at="1 minute")
    assert auth.client.get(SESSION, headers=background).status_code == 401
    assert auth.client.get(SESSION).status_code == 401  # over: activity cannot bring it back


def test_switching_accounts_keeps_the_start_and_the_end(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services, accounts=2)
    auth.sign_in(user)
    age(services, user, created_at="2 hours", expires_at="2 hours")
    (before,) = listed(auth)
    assert auth.post("/account", {"account_id": str(user.accounts[1])}).status_code == 200
    (after,) = listed(auth)
    assert (after["created_at"], after["expires_at"]) == (
        before["created_at"],
        before["expires_at"],
    )
    assert after["id"] != before["id"]


def test_the_settings_can_only_shorten_the_limits() -> None:
    assert make_settings().session_limits == SessionLimits(MAX_ABSOLUTE, MAX_IDLE)
    assert timedelta(hours=12) == MAX_ABSOLUTE
    assert timedelta(minutes=30) == MAX_IDLE
    shorter = make_settings(session_absolute_minutes=60, session_idle_minutes=5).session_limits
    assert shorter == SessionLimits(timedelta(hours=1), timedelta(minutes=5))
    for longer in ({"session_absolute_minutes": 721}, {"session_idle_minutes": 31}):
        with pytest.raises(ValidationError):
            make_settings(**longer)
    with pytest.raises(ValueError, match="12 hours"):
        SessionLimits(absolute=timedelta(hours=13))
    with pytest.raises(ValueError, match="30 minutes"):
        SessionLimits(idle=timedelta(minutes=31))


# The list ----------------------------------------------------------------------------------------


def test_the_list_shows_every_own_session_and_nothing_secret(
    make_auth: AuthFactory, services: Services
) -> None:
    user, other = seed_user(services), seed_user(services)
    laptop, phone, stranger = make_auth(), make_auth(), make_auth()
    laptop.client.headers["User-Agent"] = CHROME
    laptop.sign_in(user)
    phone.clock.now += 30  # each code works once
    phone.sign_in(user)
    stranger.sign_in(other)

    response = laptop.client.get(SESSIONS)
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert set(body) == {"sessions", "idle_minutes", "as_of"}
    assert body["idle_minutes"] == 30
    assert all(set(s) == FIELDS for s in body["sessions"])
    assert len(body["sessions"]) == 2
    (current,) = [s for s in body["sessions"] if s["current"]]
    assert (current["browser"], current["system"]) == ("chrome", "windows")
    hashes = owner_rows(services, "SELECT id_hash FROM sessions WHERE user_id = :u", u=user.id)
    token = laptop.last[SESSION_COOKIE]
    for secret in (token, user.email, str(user.id), "198.18.", "Mozilla", *(h for (h,) in hashes)):
        assert secret not in response.text

    theirs = {s["id"] for s in listed(stranger)}
    assert len(theirs) == 1
    assert not theirs & {s["id"] for s in body["sessions"]}


def test_ended_idle_and_pending_sessions_are_not_listed(
    make_auth: AuthFactory, services: Services
) -> None:
    user = seed_user(services)
    first, second = make_auth(), make_auth()
    first.sign_in(user)
    age(services, user, last_seen_at="30 minutes")
    second.clock.now += 30
    second.sign_in(user)
    assert make_auth().login(user).status_code == 200  # a password only: not signed in
    assert [s["current"] for s in listed(second)] == [True]


# Ending one --------------------------------------------------------------------------------------


def test_ending_another_own_session_signs_that_browser_out(
    make_auth: AuthFactory, services: Services
) -> None:
    user = seed_user(services)
    here, there = make_auth(), make_auth()
    here.sign_in(user)
    there.clock.now += 30
    there.sign_in(user)
    (target,) = [s["id"] for s in listed(here) if not s["current"]]
    response = end(here, target)
    assert (response.status_code, response.json()) == (200, {"status": "ended"})
    assert there.client.get(SESSION).status_code == 401
    assert here.client.get(SESSION).status_code == 200
    assert end(here, target).status_code == 404  # already ended
    ((details,),) = owner_rows(
        services,
        "SELECT details FROM audit_log WHERE action = 'auth.session.ended' AND actor_user_id = :u",
        u=user.id,
    )
    assert details == {"current": False}


def test_ending_the_current_session_signs_out(auth: AuthClient, services: Services) -> None:
    auth.sign_in(seed_user(services))
    ((only,),) = ([s["id"] for s in listed(auth)],)
    assert end(auth, only).status_code == 200
    assert auth.client.cookies.get(SESSION_COOKIE) is None
    assert auth.client.get(SESSION).status_code == 401


def test_another_users_session_is_not_found(make_auth: AuthFactory, services: Services) -> None:
    alice, bob = make_auth(), make_auth()
    alice.sign_in(seed_user(services))
    bob.sign_in(seed_user(services))
    (bobs,) = listed(bob)
    refused = end(alice, bobs["id"])
    unknown = end(alice, str(uuid.uuid4()))
    assert refused.status_code == unknown.status_code == 404
    assert refused.json()["code"] == unknown.json()["code"] == "not_found"
    assert bob.client.get(SESSION).status_code == 200


def test_ending_a_session_needs_the_csrf_token(auth: AuthClient, services: Services) -> None:
    auth.sign_in(seed_user(services))
    (only,) = listed(auth)
    assert auth.client.cookies.get(CSRF_COOKIE)
    assert auth.client.delete(f"{SESSIONS}/{only['id']}").status_code == 403
    assert auth.client.get(SESSION).status_code == 200


def test_disabling_a_user_ends_every_session(make_auth: AuthFactory, services: Services) -> None:
    user = seed_user(services)
    first, second = make_auth(), make_auth()
    first.sign_in(user)
    second.clock.now += 30
    second.sign_in(user)
    owner_execute(services, "UPDATE users SET disabled_at = now() WHERE id = :id", id=user.id)
    assert first.client.get(SESSIONS).status_code == 401
    assert second.client.get(SESSIONS).status_code == 401


# The browser's name ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (CHROME, "chrome windows"),
        (CHROME + " Edg/143.0.0.0", "edge windows"),
        ("Mozilla/5.0 (X11; Linux x86_64; rv:146.0) Gecko/20100101 Firefox/146.0", "firefox linux"),
        (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML,"
            " like Gecko) Version/19.1 Mobile/15E148 Safari/604.1",
            "safari ios",
        ),
        (
            "Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko)"
            " Chrome/143.0.0.0 Mobile Safari/537.36",
            "chrome android",
        ),
        (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/19.1 Safari/605.1.15",
            "safari macos",
        ),
        ("<script>alert(1)</script>", "other other"),
        (None, "other other"),
    ],
)
def test_a_browser_is_two_words_from_a_fixed_list(header: str | None, expected: str) -> None:
    assert agent_class(header) == expected
