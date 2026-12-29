"""``GET /api/v1/auth/session``: the dashboard's one answer to "who am I" (TD-10).

Through the real app, database and Redis; the app connects as ``api_login``, so the memberships
come through the user-scoped row-level security, never a platform-wide read.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime
from typing import Any

import httpx
import pytest

from tradeapi.auth.csrf import CSRF_COOKIE
from tradeapi.auth.ratelimit import LIMIT
from tradeapi.auth.routes import SESSION_COOKIE

from .conftest import (
    AUTH,
    DEAD_DB_URL,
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

SESSION = f"{AUTH}/session"
FIELDS = {
    "context",
    "active_account_id",
    "accounts",
    "admin_view_available",
    "authenticator_changed_at",  # TD-70
    "authenticator_change_is_new",
    "password_leaked",
    "expires_at",
    "as_of",
}
ACCOUNT_FIELDS = {"account_id", "display_name", "role"}


def get_session(auth: AuthClient) -> httpx.Response:
    response: httpx.Response = auth.client.get(SESSION)
    return response


def account_ids(body: dict[str, Any]) -> set[str]:
    return {a["account_id"] for a in body["accounts"]}


def latest_expiry(services: Services, user: SeededUser) -> datetime:
    (row,) = owner_rows(
        services,
        "SELECT expires_at FROM sessions WHERE user_id = :u AND revoked_at IS NULL"
        " ORDER BY created_at DESC LIMIT 1",
        u=user.id,
    )
    expires: datetime = row[0]
    return expires


@pytest.mark.parametrize(("role", "offered"), [("none", False), ("admin", True), ("owner", True)])
def test_only_a_platform_role_is_offered_the_admin_view(
    auth: AuthClient, services: Services, role: str, offered: bool
) -> None:
    """TD-41: the answer is the caller's own, in both views, and it opens nothing by itself."""
    user = seed_user(services, platform_role=role)
    auth.sign_in(user)
    assert get_session(auth).json()["admin_view_available"] is offered
    auth.clock.now += 30
    switched = auth.post("/context", {"context": "admin", "code": auth.code(user)})
    assert switched.status_code == (200 if offered else 403)
    body = get_session(auth).json()
    assert body["context"] == ("admin" if offered else "viewer")
    assert body["admin_view_available"] is offered


def test_the_signed_in_viewer_gets_their_session(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    response = get_session(auth)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert set(body) == FIELDS  # exact field set: nothing else is ever sent
    assert all(set(a) == ACCOUNT_FIELDS for a in body["accounts"])
    assert body["context"] == "viewer"
    assert body["active_account_id"] == str(user.accounts[0])
    assert account_ids(body) == {str(user.accounts[0])}
    assert body["accounts"][0]["role"] == "account_owner"
    assert datetime.fromisoformat(body["expires_at"]) == latest_expiry(services, user)
    assert datetime.fromisoformat(body["as_of"]).tzinfo is not None


def test_nothing_secret_is_in_the_body(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    text = get_session(auth).text
    token = auth.last[SESSION_COOKIE]
    for secret in (token, user.email, user.password, user.secret, str(user.id)):
        assert secret not in text


def test_the_admin_context_is_reported(auth: AuthClient, services: Services) -> None:
    admin = seed_user(services, platform_role="admin")
    auth.sign_in(admin)
    auth.clock.now += 30
    assert auth.post("/context", {"context": "admin", "code": auth.code(admin)}).status_code == 200
    body = get_session(auth).json()
    assert body["context"] == "admin"
    assert body["active_account_id"] == str(admin.accounts[0])
    assert datetime.fromisoformat(body["expires_at"]) == latest_expiry(services, admin)


def test_several_accounts_and_no_active_one(auth: AuthClient, services: Services) -> None:
    user = seed_user(services, accounts=2)
    auth.sign_in(user)
    body = get_session(auth).json()
    assert body["active_account_id"] is None
    assert account_ids(body) == {str(a) for a in user.accounts}
    assert auth.post("/account", {"account_id": str(user.accounts[1])}).status_code == 200
    assert get_session(auth).json()["active_account_id"] == str(user.accounts[1])


def test_a_user_never_sees_another_users_accounts(
    make_auth: AuthFactory, services: Services
) -> None:
    alice, bob = seed_user(services, accounts=2), seed_user(services, accounts=1)
    as_alice, as_bob = make_auth(), make_auth()
    as_alice.sign_in(alice)
    as_bob.sign_in(bob)
    seen_by_alice = account_ids(get_session(as_alice).json())
    seen_by_bob = account_ids(get_session(as_bob).json())
    assert seen_by_alice == {str(a) for a in alice.accounts}
    assert seen_by_bob == {str(a) for a in bob.accounts}
    assert not seen_by_alice & seen_by_bob


def test_a_removed_membership_disappears_and_clears_the_active_account(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services, accounts=2)
    auth.sign_in(user)
    assert auth.post("/account", {"account_id": str(user.accounts[1])}).status_code == 200
    owner_execute(
        services,
        "DELETE FROM account_memberships WHERE account_id = :a AND user_id = :u",
        a=user.accounts[1],
        u=user.id,
    )
    body = get_session(auth).json()
    assert account_ids(body) == {str(user.accounts[0])}
    assert body["active_account_id"] is None  # not the stale id the session row still holds


def test_a_disabled_account_disappears(auth: AuthClient, services: Services) -> None:
    user = seed_user(services, accounts=2)
    auth.sign_in(user)
    owner_execute(
        services, "UPDATE accounts SET status = 'disabled' WHERE id = :id", id=user.accounts[1]
    )
    assert account_ids(get_session(auth).json()) == {str(user.accounts[0])}


def test_no_cookie_is_401(auth: AuthClient) -> None:
    response = get_session(auth)
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_an_unknown_cookie_is_401(auth: AuthClient) -> None:
    auth.client.cookies.set(SESSION_COOKIE, secrets.token_urlsafe(32))
    assert get_session(auth).status_code == 401


def test_a_pending_login_is_refused(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    assert auth.login(user).status_code == 200  # password only: a pending_totp session
    response = get_session(auth)
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_an_expired_session_is_401(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    owner_execute(
        services,
        "UPDATE sessions SET expires_at = now() - interval '1 second' WHERE user_id = :u",
        u=user.id,
    )
    assert get_session(auth).status_code == 401


def test_a_logged_out_session_is_401(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    token = auth.last[SESSION_COOKIE]
    csrf = auth.client.cookies.get(CSRF_COOKIE)
    assert csrf is not None
    assert auth.post("/logout").status_code == 200
    auth.use_cookies({CSRF_COOKIE: csrf, SESSION_COOKIE: token})  # replay the old cookie
    assert get_session(auth).status_code == 401


def test_a_disabled_user_is_401(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    owner_execute(services, "UPDATE users SET disabled_at = now() WHERE id = :id", id=user.id)
    assert get_session(auth).status_code == 401


def test_a_dead_database_is_503_not_the_last_known_accounts(make_auth: AuthFactory) -> None:
    auth = make_auth(db_url=DEAD_DB_URL)
    auth.client.cookies.set(SESSION_COOKIE, secrets.token_urlsafe(32))
    response = get_session(auth)
    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"
    # The same fail-closed answer for every signed-in route (was a 500 before TD-10).
    halt = auth.client.get("/api/v1/halt")
    assert halt.status_code == 503
    assert halt.json()["code"] == "service_unavailable"


def test_the_read_does_not_spend_the_login_rate_limit(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    for _ in range(LIMIT + 5):
        assert get_session(auth).status_code == 200
    # The login budget is untouched by those reads (the sign-in used 3 of its 20).
    assert auth.post("/logout").status_code == 200


def test_the_session_route_ignores_any_account_in_the_request(
    auth: AuthClient, services: Services
) -> None:
    user, other = seed_user(services), seed_user(services)
    auth.sign_in(user)
    response = auth.client.get(SESSION, params={"account_id": str(other.accounts[0])})
    assert account_ids(response.json()) == {str(user.accounts[0])}
    assert str(other.accounts[0]) not in response.text
    assert uuid.UUID(response.json()["active_account_id"]) == user.accounts[0]
