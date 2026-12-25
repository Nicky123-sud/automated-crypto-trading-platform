"""Login, TOTP, sessions, throttling and audit through the real app, database and Redis (S2-03).

The app connects as ``api_login``, so these tests also prove the 0003 grants are sufficient.
"""

from __future__ import annotations

import base64
import json
import secrets
import uuid
from datetime import timedelta

import pytest

from tradeapi.auth.csrf import CSRF_COOKIE
from tradeapi.auth.ratelimit import LIMIT
from tradeapi.auth.routes import PENDING_COOKIE, SESSION_COOKIE

from ..conftest import LogCapture
from .conftest import (
    AUTH,
    DEAD_DB_URL,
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

require_services()


def cookie_attributes(header: str) -> set[str]:
    return {part.strip().lower() for part in header.split(";")[1:]}


def set_cookie_headers(response: object, name: str) -> list[str]:
    headers = response.headers.get_list("set-cookie")  # type: ignore[attr-defined]
    return [h for h in headers if h.startswith(f"{name}=")]


def sessions_of(services: Services, user: SeededUser) -> list[tuple[object, ...]]:
    return owner_rows(
        services,
        "SELECT role_context, active_account_id, revoked_at IS NOT NULL,"
        " expires_at - created_at FROM sessions WHERE user_id = :u ORDER BY created_at",
        u=user.id,
    )


# The happy path --------------------------------------------------------------------------------


def test_full_login_with_one_account(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    login = auth.login(user)
    assert login.status_code == 200
    assert login.json() == {"next": "totp"}
    (pending_header,) = set_cookie_headers(login, PENDING_COOKIE)
    assert cookie_attributes(pending_header) >= {
        "httponly",
        "secure",
        "samesite=strict",
        "path=/",
        "max-age=300",
    }
    assert not any(a.startswith("domain") for a in cookie_attributes(pending_header))

    auth.clock.now += 30
    signed_in = auth.post("/totp", {"code": auth.code(user)})
    assert signed_in.status_code == 200
    body = signed_in.json()
    assert set(body) == {"accounts", "active_account_id", "context"}
    assert [(a["account_id"], a["role"]) for a in body["accounts"]] == [
        (str(user.accounts[0]), "account_owner")
    ]
    assert (body["active_account_id"], body["context"]) == (str(user.accounts[0]), "viewer")
    (session_header,) = set_cookie_headers(signed_in, SESSION_COOKIE)
    assert cookie_attributes(session_header) >= {
        "httponly",
        "secure",
        "samesite=strict",
        "path=/",
        f"max-age={12 * 3600}",
    }
    # The pending cookie is cleared, and no token ever appears in a body.
    assert set_cookie_headers(signed_in, PENDING_COOKIE)
    for token in (auth.last[PENDING_COOKIE], auth.last[SESSION_COOKIE]):
        assert token not in login.text
        assert token not in signed_in.text

    assert sessions_of(services, user) == [
        ("pending_totp", None, True, timedelta(minutes=5)),
        ("viewer", user.accounts[0], False, timedelta(hours=12)),
    ]
    assert audit_actions(services, user.id) == ["auth.login.password_ok", "auth.login.success"]


def test_csrf_cookie_is_readable_by_the_page(auth: AuthClient) -> None:
    response = auth.client.get(f"{AUTH}/csrf")
    (header,) = set_cookie_headers(response, CSRF_COOKIE)
    attributes = cookie_attributes(header)
    assert "httponly" not in attributes
    assert {"secure", "samesite=strict", "path=/"} <= attributes
    assert response.json()["csrf"] == response.cookies[CSRF_COOKIE]


def test_readiness_passes_as_api_login(auth: AuthClient) -> None:
    response = auth.client.get("/api/v1/ready")
    assert response.status_code == 200, response.text


# Accounts ----------------------------------------------------------------------------------------


def test_several_accounts_need_a_choice_and_the_switch_rotates(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services, accounts=2)
    signed_in = auth.sign_in(user)
    assert signed_in.json()["active_account_id"] is None
    assert {a["account_id"] for a in signed_in.json()["accounts"]} == {
        str(a) for a in user.accounts
    }
    first_token = auth.last[SESSION_COOKIE]

    switched = auth.post("/account", {"account_id": str(user.accounts[1])})
    assert switched.status_code == 200
    assert switched.json() == {"active_account_id": str(user.accounts[1]), "context": "viewer"}
    assert auth.last[SESSION_COOKIE] != first_token

    rows = sessions_of(services, user)
    assert [(c, a, r) for c, a, r, _ in rows][1:] == [
        ("viewer", None, True),
        ("viewer", user.accounts[1], False),
    ]
    # The absolute expiry is kept: a switch never extends a session.
    expiries = owner_rows(
        services,
        "SELECT expires_at FROM sessions WHERE user_id = :u AND role_context = 'viewer'",
        u=user.id,
    )
    assert len({e for (e,) in expiries}) == 1

    # The old cookie no longer works.
    csrf = auth.client.cookies.get(CSRF_COOKIE)
    assert csrf is not None
    auth.use_cookies({CSRF_COOKIE: csrf, SESSION_COOKIE: first_token})
    replay = auth.post("/account", {"account_id": str(user.accounts[0])})
    assert replay.status_code == 401
    assert "auth.account.switch" in audit_actions(services, user.id)


def test_switching_to_a_foreign_account_is_forbidden_and_changes_nothing(
    auth: AuthClient, services: Services
) -> None:
    user, other = seed_user(services), seed_user(services)
    auth.sign_in(user)
    token = auth.last[SESSION_COOKIE]
    refused = auth.post("/account", {"account_id": str(other.accounts[0])})
    assert refused.status_code == 403
    assert refused.json()["code"] == "forbidden"
    assert SESSION_COOKIE not in refused.cookies
    assert sessions_of(services, user)[-1][:3] == ("viewer", user.accounts[0], False)
    # The same session still works.
    ok = auth.post("/account", {"account_id": str(user.accounts[0])})
    assert ok.status_code == 200
    assert auth.last[SESSION_COOKIE] != token


def test_membership_removed_after_login_is_forbidden(auth: AuthClient, services: Services) -> None:
    user = seed_user(services, accounts=2)
    auth.sign_in(user)
    owner_execute(
        services,
        "DELETE FROM account_memberships WHERE account_id = :a AND user_id = :u",
        a=user.accounts[1],
        u=user.id,
    )
    assert auth.post("/account", {"account_id": str(user.accounts[1])}).status_code == 403


def test_inactive_accounts_are_not_offered(auth: AuthClient, services: Services) -> None:
    user = seed_user(services, accounts=2)
    owner_execute(
        services, "UPDATE accounts SET status = 'disabled' WHERE id = :id", id=user.accounts[1]
    )
    signed_in = auth.sign_in(user)
    assert signed_in.json()["active_account_id"] == str(user.accounts[0])
    assert auth.post("/account", {"account_id": str(user.accounts[1])}).status_code == 403


# Enumeration safety ------------------------------------------------------------------------------


def test_unknown_disabled_and_wrong_password_are_byte_identical(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    disabled = seed_user(services, disabled=True)
    fixed = {"X-Request-ID": "enumeration-probe"}
    attempts = {
        "unknown": {"email": f"{uuid.uuid4().hex}@example.invalid", "password": "whatever-123"},
        "disabled": {"email": disabled.email, "password": disabled.password},
        "wrong": {"email": user.email, "password": user.password + "x"},
    }
    responses = {k: auth.post("/login", body, headers=fixed) for k, body in attempts.items()}
    shapes = {k: (r.status_code, r.headers.raw, r.content) for k, r in responses.items()}
    assert shapes["unknown"] == shapes["disabled"] == shapes["wrong"]
    assert responses["wrong"].status_code == 401
    assert responses["wrong"].json()["code"] == "invalid_credentials"
    assert not responses["wrong"].headers.get_list("set-cookie")


# TOTP ---------------------------------------------------------------------------------------------


def test_a_wrong_code_is_refused(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.login(user)
    good = auth.code(user)
    wrong = f"{(int(good) + 1) % 1_000_000:06d}"
    refused = auth.post("/totp", {"code": wrong})
    assert refused.status_code == 401
    assert refused.json()["code"] == "invalid_code"
    assert SESSION_COOKIE not in refused.cookies
    assert audit_actions(services, user.id) == ["auth.login.password_ok", "auth.totp.failure"]


@pytest.mark.parametrize("offset", [-1, 1])
def test_a_code_one_step_away_is_accepted(
    auth: AuthClient, services: Services, offset: int
) -> None:
    user = seed_user(services)
    auth.login(user)
    assert auth.post("/totp", {"code": auth.code(user, offset)}).status_code == 200


def test_a_replayed_code_is_refused(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.login(user)
    code = auth.code(user)
    assert auth.post("/totp", {"code": code}).status_code == 200
    assert auth.post("/logout").status_code == 200
    auth.login(user)
    replay = auth.post("/totp", {"code": code})  # same step, same clock
    assert replay.status_code == 401
    earlier = auth.post("/totp", {"code": auth.code(user, -1)})  # an earlier step
    assert earlier.status_code == 401
    assert auth.post("/totp", {"code": auth.code(user, 1)}).status_code == 200


def test_an_unreadable_totp_secret_fails_closed(
    make_auth: AuthFactory, services: Services, logs: LogCapture
) -> None:
    other_kek = base64.b64encode(secrets.token_bytes(32)).decode()
    auth = make_auth(kek_b64=other_kek)  # as if TOTP_KEK were rotated without migration
    user = seed_user(services)
    auth.login(user)
    refused = auth.post("/totp", {"code": auth.code(user)})
    assert refused.status_code == 401
    assert refused.json()["code"] == "invalid_code"
    assert "totp_decryption_failed" in logs.server_text
    assert other_kek not in logs.server_text


def test_a_secret_moved_to_another_user_fails(auth: AuthClient, services: Services) -> None:
    victim, attacker = seed_user(services), seed_user(services)
    owner_execute(
        services,
        "UPDATE totp_secrets SET ciphertext = v.ciphertext, nonce = v.nonce"
        " FROM totp_secrets v WHERE v.user_id = :victim AND totp_secrets.user_id = :attacker",
        victim=victim.id,
        attacker=attacker.id,
    )
    auth.login(attacker)
    assert auth.post("/totp", {"code": auth.code(victim)}).status_code == 401


def test_totp_needs_a_pending_login(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    assert auth.post("/totp", {"code": "123456"}).status_code == 401
    auth.sign_in(user)  # a full session is not a pending login
    assert auth.post("/totp", {"code": auth.code(user, 1)}).status_code == 401


# Throttling (TD-03 replaced the S2-03 email-wide lockout) ---------------------------------------


def test_the_sixth_wrong_password_from_one_address_is_throttled(
    auth: AuthClient, services: Services
) -> None:
    user, bystander = seed_user(services), seed_user(services)
    for _ in range(5):
        assert auth.login(user, "wrong-password-1").status_code == 401
    sixth = auth.login(user, "wrong-password-1")
    assert sixth.status_code == 429
    assert sixth.json()["code"] == "throttled"
    assert 1 <= int(sixth.headers["retry-after"]) <= 60
    # The same pair waits even with the right password; another user is unaffected.
    assert auth.login(user).status_code == 429
    assert auth.login(bystander).status_code == 200
    actions = audit_actions(services, user.id)
    assert actions.count("auth.login.failure") == 5
    # TD-12: at most one throttled row per (scope, subject) per 15 minutes; the second refusal is
    # still a 429 (asserted above) but is counted, not written (test_login_hardening.py).
    assert actions.count("auth.login.throttled") == 1
    assert "auth.login.locked" not in actions


def test_an_unknown_email_is_throttled_the_same_way(auth: AuthClient) -> None:
    email = f"{uuid.uuid4().hex}@example.invalid"
    statuses = [
        auth.post("/login", {"email": email, "password": "x" * 12}).status_code for _ in range(6)
    ]
    assert statuses == [401] * 5 + [429]


def test_totp_failures_count_as_pair_failures(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.login(user)
    good = auth.code(user)
    wrong = f"{(int(good) + 1) % 1_000_000:06d}"
    assert [auth.post("/totp", {"code": wrong}).status_code for _ in range(5)] == [401] * 5
    # TD-12: the fifth wrong code ends the pending login (it answers as an expired one), and the
    # pair waits at the password (the five codes were pair failures).
    revoked = auth.post("/totp", {"code": good})
    assert revoked.status_code == 401
    assert revoked.json()["code"] == "unauthorized"
    throttled = auth.login(user)
    assert throttled.status_code == 429
    assert throttled.json()["code"] == "throttled"


def test_the_throttle_is_computed_from_the_attempt_history(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    auth.login(user, "wrong-password-1")  # learn the hashes this app and address use
    email_hash, ip_hash = owner_rows(
        services,
        "SELECT email_hash, ip_hash FROM login_attempts ORDER BY id DESC LIMIT 1",
    )[0]
    insert = (
        "INSERT INTO login_attempts (email_hash, ip_hash, success, at)"
        " SELECT :h, :i, FALSE, now() - make_interval(secs => :s) FROM generate_series(1, 5)"
    )
    owner_execute(services, "DELETE FROM login_attempts WHERE email_hash = :h", h=email_hash)
    owner_execute(services, insert, h=email_hash, i=ip_hash, s=120)  # 60 s delay, over
    assert auth.login(user).status_code == 200
    owner_execute(services, "DELETE FROM login_attempts WHERE email_hash = :h", h=email_hash)
    owner_execute(services, insert, h=email_hash, i=ip_hash, s=10)  # 60 s delay, 50 s left
    waiting = auth.login(user)
    assert waiting.status_code == 429
    assert 40 <= int(waiting.headers["retry-after"]) <= 60


# Sessions ----------------------------------------------------------------------------------------


def test_an_expired_session_is_refused(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    owner_execute(
        services,
        "UPDATE sessions SET expires_at = now() - interval '1 second' WHERE user_id = :u",
        u=user.id,
    )
    refused = auth.post("/account", {"account_id": str(user.accounts[0])})
    assert refused.status_code == 401
    assert refused.json()["code"] == "unauthorized"


def test_an_expired_pending_login_is_refused(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.login(user)
    owner_execute(
        services,
        "UPDATE sessions SET expires_at = now() - interval '1 second' WHERE user_id = :u",
        u=user.id,
    )
    assert auth.post("/totp", {"code": auth.code(user)}).status_code == 401


def test_a_disabled_user_loses_their_session(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    owner_execute(services, "UPDATE users SET disabled_at = now() WHERE id = :id", id=user.id)
    assert auth.post("/account", {"account_id": str(user.accounts[0])}).status_code == 401


def test_logout_revokes_and_is_idempotent(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    # Positive control: a session cookie set by hand is sent and accepted while it is live.
    csrf = auth.client.cookies.get(CSRF_COOKIE)
    assert csrf is not None
    auth.use_cookies({CSRF_COOKIE: csrf, SESSION_COOKIE: auth.last[SESSION_COOKIE]})
    assert auth.post("/account", {"account_id": str(user.accounts[0])}).status_code == 200
    token = auth.last[SESSION_COOKIE]
    out = auth.post("/logout")
    assert out.status_code == 200
    assert out.json() == {"status": "logged_out"}
    assert set_cookie_headers(out, SESSION_COOKIE)  # cleared
    assert sessions_of(services, user)[-1][2] is True
    assert auth.post("/logout").status_code == 200  # again, with no session
    auth.use_cookies({CSRF_COOKIE: csrf, SESSION_COOKIE: token})
    assert auth.post("/account", {"account_id": str(user.accounts[0])}).status_code == 401
    assert audit_actions(services, user.id).count("auth.logout") == 1


def test_an_unknown_session_cookie_is_refused(auth: AuthClient) -> None:
    auth.get_csrf()
    auth.client.cookies.set(SESSION_COOKIE, secrets.token_urlsafe(32))
    refused = auth.post("/account", {"account_id": str(uuid.uuid4())})
    assert refused.status_code == 401
    assert refused.json() == {
        "code": "unauthorized",
        "message": "Not signed in",
        "request_id": refused.json()["request_id"],
    }


# Context switch -----------------------------------------------------------------------------------


def test_admin_context_needs_a_fresh_code_and_rotates(auth: AuthClient, services: Services) -> None:
    admin = seed_user(services, platform_role="admin")
    auth.sign_in(admin)
    before = auth.last[SESSION_COOKIE]
    auth.clock.now += 30
    switched = auth.post("/context", {"context": "admin", "code": auth.code(admin)})
    assert switched.status_code == 200
    assert switched.json() == {"active_account_id": str(admin.accounts[0]), "context": "admin"}
    assert auth.last[SESSION_COOKIE] != before
    (header,) = set_cookie_headers(switched, SESSION_COOKIE)
    # What is left of the sign-in's 12 hours (A67), not a new 12 hours.
    (left,) = (a for a in cookie_attributes(header) if a.startswith("max-age="))
    assert 12 * 3600 - 60 < int(left.removeprefix("max-age=")) <= 12 * 3600
    rows = sessions_of(services, admin)
    assert rows[-1] == ("admin", admin.accounts[0], False, timedelta(hours=12))
    assert rows[-2][2] is True  # the viewer session was revoked
    assert "auth.context.switch" in audit_actions(services, admin.id)
    # Back to viewer, with another fresh code.
    auth.clock.now += 30
    back = auth.post("/context", {"context": "viewer", "code": auth.code(admin)})
    assert back.status_code == 200
    assert sessions_of(services, admin)[-1][0] == "viewer"


def test_admin_context_is_refused_without_a_platform_role(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    auth.clock.now += 30
    refused = auth.post("/context", {"context": "admin", "code": auth.code(user)})
    assert refused.status_code == 403
    # The code was not used up by the refusal.
    assert auth.post("/context", {"context": "viewer", "code": auth.code(user)}).status_code == 200


def test_context_switch_refuses_a_wrong_or_replayed_code(
    auth: AuthClient, services: Services
) -> None:
    admin = seed_user(services, platform_role="owner")
    auth.sign_in(admin)
    used = auth.code(admin)  # the step sign_in just used
    assert auth.post("/context", {"context": "admin", "code": used}).status_code == 401
    assert "auth.totp.failure" in audit_actions(services, admin.id)


def test_context_switch_is_refused_while_throttled(auth: AuthClient, services: Services) -> None:
    admin = seed_user(services, platform_role="admin")
    auth.sign_in(admin)
    wrong = f"{(int(auth.code(admin, 1)) + 1) % 1_000_000:06d}"
    for _ in range(5):
        auth.post("/context", {"context": "admin", "code": wrong})
    auth.clock.now += 30
    throttled = auth.post("/context", {"context": "admin", "code": auth.code(admin)})
    assert throttled.status_code == 429
    assert throttled.json()["code"] == "throttled"


# Guards ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("header", [None, "", "not-the-cookie"])
def test_csrf_is_checked_before_any_database_work(
    make_auth: AuthFactory, header: str | None
) -> None:
    auth = make_auth(db_url=DEAD_DB_URL)  # any database use would be a 500
    auth.get_csrf()
    headers = {} if header is None else {"X-CSRF-Token": header}
    for path in ("/login", "/totp", "/account", "/context", "/logout"):
        response = auth.post(path, {}, csrf=False, headers=headers)
        assert response.status_code == 403, path
        assert response.json()["code"] == "csrf_failed"
    # With a valid token the request does reach the (dead) database.
    reached = auth.post("/login", {"email": "a@example.invalid", "password": "x" * 12})
    assert reached.status_code == 500


def test_rate_limit_per_ip_on_every_auth_route(auth: AuthClient) -> None:
    auth.get_csrf()
    statuses = [auth.client.get(f"{AUTH}/csrf").status_code for _ in range(LIMIT - 1)]
    assert statuses == [200] * (LIMIT - 1)
    limited = auth.post("/logout")
    assert limited.status_code == 429
    assert limited.json()["code"] == "rate_limited"
    assert auth.client.get("/api/v1/health").status_code == 200  # other routes unaffected
    auth.clock.now += 60
    assert auth.client.get(f"{AUTH}/csrf").status_code == 200


# Audit and logs -----------------------------------------------------------------------------------


def test_every_auth_event_is_audited_without_secrets(
    auth: AuthClient, services: Services, logs: LogCapture
) -> None:
    user = seed_user(services, platform_role="admin", accounts=2)
    auth.login(user, "wrong-password-1")
    auth.login(user)
    good = auth.code(user)
    wrong = f"{(int(good) + 1) % 1_000_000:06d}"
    auth.post("/totp", {"code": wrong})
    auth.post("/totp", {"code": good})
    auth.post("/account", {"account_id": str(user.accounts[0])})
    auth.clock.now += 30
    auth.post("/context", {"context": "admin", "code": auth.code(user)})
    tokens = dict(auth.last)
    auth.post("/logout")

    assert audit_actions(services, user.id) == [
        "auth.login.failure",
        "auth.login.password_ok",
        "auth.totp.failure",
        "auth.login.success",
        "auth.account.switch",
        "auth.context.switch",
        "auth.logout",
    ]
    rows = owner_rows(
        services,
        "SELECT account_id, actor, details FROM audit_log WHERE actor_user_id = :id",
        id=user.id,
    )
    assert {(a, actor) for a, actor, _ in rows} == {(None, "api")}

    secret_values = [user.password, user.email, user.secret, *tokens.values(), auth.csrf_token]
    # A 6-digit code could occur by chance inside a timestamp, so codes are matched as values.
    quoted_codes = [f'"{good}"', f'"{wrong}"']
    details = json.dumps([d for *_, d in rows])
    log_text = logs.server_text
    for value in [*secret_values, *quoted_codes]:
        assert value not in details, value
        assert value not in log_text, value
    assert '"event": "auth_event"' in log_text


# Remaining refusal paths -----------------------------------------------------------------------


def test_signed_in_routes_need_a_session_cookie(auth: AuthClient) -> None:
    for path, body in (
        ("/account", {"account_id": str(uuid.uuid4())}),
        ("/context", {"context": "viewer", "code": "123456"}),
    ):
        refused = auth.post(path, body)
        assert refused.status_code == 401, path
        assert refused.json()["code"] == "unauthorized"


def test_a_user_without_totp_cannot_finish_login(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    owner_execute(services, "DELETE FROM totp_secrets WHERE user_id = :id", id=user.id)
    assert auth.login(user).status_code == 200
    assert auth.post("/totp", {"code": auth.code(user)}).status_code == 401


def test_a_throttle_between_password_and_code_keeps_the_pending_login(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    assert auth.login(user).status_code == 200
    pending = auth.last[PENDING_COOKIE]
    csrf = auth.csrf_token
    for _ in range(5):  # wrong passwords from the same address (no device cookie) meanwhile
        auth.client.cookies.clear()
        auth.client.cookies.set(CSRF_COOKIE, csrf)
        auth.login(user, "wrong-password-1")
    auth.use_cookies({CSRF_COOKIE: csrf, PENDING_COOKIE: pending})
    throttled = auth.post("/totp", {"code": auth.code(user)})
    assert throttled.status_code == 429
    assert throttled.json()["code"] == "throttled"
    # Nothing is revoked or locked: the pending login is still there.
    assert sessions_of(services, user)[0][:3] == ("pending_totp", None, False)
