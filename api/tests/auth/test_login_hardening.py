"""TD-12: IPv6 /64 grouping, pending-session revocation after 5 bad codes, audit-row cap.

Through the real app, database and Redis. Clients sit behind the trusted web hop, so each test picks
its client address with ``X-Forwarded-For`` (as in ``test_no_lockout.py``). The A49 and A50
protections must hold: nobody can lock another person out, and refusals stay indistinguishable.
"""

from __future__ import annotations

import secrets
from typing import Any

import httpx
import pytest
import redis as sync_redis

from tradeapi.auth import audit_cap
from tradeapi.auth.crypto import email_hash, ip_hash

from .conftest import (
    HMAC_KEY,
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
from .test_no_lockout import flood

require_services()

WEB = "10.231.27.10"


def client(make_auth: AuthFactory) -> AuthClient:
    return make_auth(peer=WEB, trusted_proxies=f"{WEB}/32", hmac_key=HMAC_KEY)


def address() -> str:
    """A fresh documentation-range IPv4 address (RFC 5737), one per test."""
    return f"203.0.113.{secrets.randbelow(254) + 1}"


def prefix64() -> str:
    """A fresh documentation-range IPv6 /64 (RFC 3849), as its first four groups."""
    return f"2001:db8:{secrets.randbelow(0xFFFF):x}:{secrets.randbelow(0xFFFF):x}"


def login(auth: AuthClient, email: str, password: str, at: str) -> httpx.Response:
    auth.clock.now += 61  # a fresh per-address request window
    return auth.post(
        "/login", {"email": email, "password": password}, headers={"X-Forwarded-For": at}
    )


def totp(auth: AuthClient, user: SeededUser, at: str, *, right: bool) -> httpx.Response:
    auth.clock.now += 61  # a fresh per-address request window; the code is taken after it
    code = auth.code(user) if right else wrong_code(auth, user)
    return auth.post("/totp", {"code": code}, headers={"X-Forwarded-For": at})


def wrong_code(auth: AuthClient, user: SeededUser) -> str:
    """A code that is not valid now (far outside the accepted window)."""
    right = {auth.code(user, offset) for offset in range(-2, 3)}
    candidate = auth.code(user, 500)
    return candidate if candidate not in right else f"{(int(candidate) + 1) % 1_000_000:06d}"


def throttled_rows(services: Services, user_id: Any) -> list[dict[str, Any]]:
    rows = owner_rows(
        services,
        "SELECT details FROM audit_log WHERE action = 'auth.login.throttled'"
        " AND actor_user_id = :id ORDER BY id",
        id=user_id,
    )
    return [dict(r[0]) for r in rows]


def open_cap_windows(services: Services) -> None:
    """Expire every audit-cap window now (as 15 minutes would), keeping suppressed counts."""
    r = sync_redis.Redis.from_url(services.redis_url)
    for key in r.scan_iter("auditcap:*"):
        if not key.endswith(b":suppressed"):
            r.delete(key)


# 1. IPv6 /64 grouping ---------------------------------------------------------------------------


def test_two_addresses_in_one_ipv6_64_share_the_pair_counter(
    make_auth: AuthFactory, services: Services
) -> None:
    user = seed_user(services)
    auth = client(make_auth)
    net = prefix64()
    for i in range(5):
        assert login(auth, user.email, "wrong-guess-123", f"{net}::{i + 1:x}").status_code == 401
    # A sixth address in the same /64 is the same client.
    assert (
        login(auth, user.email, "wrong-guess-123", f"{net}:ffff:ffff:ffff:ffff").status_code == 429
    )


def test_another_ipv6_64_has_its_own_counter(make_auth: AuthFactory, services: Services) -> None:
    user = seed_user(services)
    auth = client(make_auth)
    net = prefix64()
    for i in range(5):
        assert login(auth, user.email, "wrong-guess-123", f"{net}::{i + 1:x}").status_code == 401
    assert login(auth, user.email, "wrong-guess-123", f"{net}::9").status_code == 429
    other = prefix64()
    assert login(auth, user.email, "wrong-guess-123", f"{other}::1").status_code == 401


def test_ipv4_mapped_ipv6_is_the_same_client_as_its_ipv4(
    make_auth: AuthFactory, services: Services
) -> None:
    user = seed_user(services)
    auth = client(make_auth)
    v4 = address()
    for _ in range(5):
        assert login(auth, user.email, "wrong-guess-123", f"::ffff:{v4}").status_code == 401
    assert login(auth, user.email, "wrong-guess-123", v4).status_code == 429
    # IPv4 stays exact: the neighbouring address is another client.
    last = int(v4.rsplit(".", 1)[1])
    neighbour = f"203.0.113.{last % 254 + 1}"
    assert login(auth, user.email, "wrong-guess-123", neighbour).status_code == 401


# 2. Pending TOTP session -------------------------------------------------------------------------


def test_five_wrong_codes_end_the_pending_session(
    make_auth: AuthFactory, services: Services
) -> None:
    user = seed_user(services)
    auth = client(make_auth)
    at = address()
    assert login(auth, user.email, user.password, at).status_code == 200
    answers = [totp(auth, user, at, right=False) for _ in range(5)]
    assert [a.status_code for a in answers] == [401] * 5
    assert {a.json()["code"] for a in answers} == {"invalid_code"}
    # The right code no longer helps: the session is gone, and the password is needed again.
    after = totp(auth, user, at, right=True)
    assert after.status_code == 401
    assert after.json()["code"] == "unauthorized"
    failures = owner_rows(
        services,
        "SELECT details FROM audit_log WHERE action = 'auth.totp.failure'"
        " AND actor_user_id = :id ORDER BY id",
        id=user.id,
    )
    assert [dict(r[0]).get("pending_revoked") for r in failures] == [None] * 4 + [True]


def test_a_right_code_on_the_fifth_try_still_succeeds(
    make_auth: AuthFactory, services: Services
) -> None:
    user = seed_user(services)
    auth = client(make_auth)
    at = address()
    assert login(auth, user.email, user.password, at).status_code == 200
    for _ in range(4):
        assert totp(auth, user, at, right=False).status_code == 401
    assert totp(auth, user, at, right=True).status_code == 200


def test_a_revoked_pending_session_answers_exactly_as_an_expired_one(
    make_auth: AuthFactory, services: Services
) -> None:
    revoked_user, expired_user = seed_user(services), seed_user(services)
    revoked, expired = client(make_auth), client(make_auth)
    at_revoked, at_expired = address(), address()
    assert login(revoked, revoked_user.email, revoked_user.password, at_revoked).status_code == 200
    for _ in range(5):
        totp(revoked, revoked_user, at_revoked, right=False)
    assert login(expired, expired_user.email, expired_user.password, at_expired).status_code == 200
    owner_execute(
        services,
        "UPDATE sessions SET expires_at = now() - interval '1 second'"
        " WHERE user_id = :u AND role_context = 'pending_totp'",
        u=expired_user.id,
    )
    same_id = {"X-Request-ID": "same-request-id"}
    revoked.clock.now += 61
    expired.clock.now += 61
    a = revoked.post(
        "/totp",
        {"code": revoked.code(revoked_user)},
        headers={"X-Forwarded-For": at_revoked, **same_id},
    )
    b = expired.post(
        "/totp",
        {"code": expired.code(expired_user)},
        headers={"X-Forwarded-For": at_expired, **same_id},
    )
    assert (a.status_code, a.content) == (b.status_code, b.content) == (401, a.content)
    assert sorted(a.headers.items()) == sorted(b.headers.items())


def test_other_peoples_failures_never_end_a_device_holders_pending_session(
    make_auth: AuthFactory, services: Services
) -> None:
    """A49 regression: 1,000 failures on the victim's email from elsewhere, during the session."""
    victim = seed_user(services)
    browser = client(make_auth)
    at = address()
    assert login(browser, victim.email, victim.password, at).status_code == 200
    assert totp(browser, victim, at, right=True).status_code == 200  # now holds a device cookie
    browser.clock.now += 60  # the next TOTP step
    assert login(browser, victim.email, victim.password, at).status_code == 200
    flood(services, HMAC_KEY, victim.email, 1000)  # from 1,000 other addresses, after the start
    for i in range(4):
        assert totp(browser, victim, at, right=False).status_code == 401, i
    assert totp(browser, victim, at, right=True).status_code == 200


def test_other_peoples_failures_never_end_a_pending_session_without_a_device_cookie(
    make_auth: AuthFactory, services: Services
) -> None:
    """A49 regression without a device cookie: 100 failures on the victim's email from other
    addresses, all inside the session. Counted by email, the victim's first wrong code would end
    the session; counted by pair it does not. (Without a device cookie the victim's own failure
    re-arms TD-03's per-email delay, at most 60 s, so the rows are aged past it before the right
    code; they stay inside the session.)"""
    victim = seed_user(services)
    browser = client(make_auth)
    at = address()
    assert login(browser, victim.email, victim.password, at).status_code == 200
    owner_execute(  # the session began 3 minutes ago (2 minutes of its 5 remain)
        services,
        "UPDATE sessions SET expires_at = expires_at - interval '3 minutes'"
        " WHERE user_id = :u AND role_context = 'pending_totp'",
        u=victim.id,
    )
    flood(services, HMAC_KEY, victim.email, 100, seconds_ago=61)  # 61 to 91 s ago
    assert totp(browser, victim, at, right=False).status_code == 401
    owner_execute(
        services,
        "UPDATE login_attempts SET at = at - interval '61 seconds' WHERE email_hash = :h",
        h=email_hash(HMAC_KEY.encode(), victim.email),
    )
    assert totp(browser, victim, at, right=True).status_code == 200


# 3. Audit-row cap --------------------------------------------------------------------------------


def test_a_thousand_throttled_requests_write_one_audit_row(
    make_auth: AuthFactory, services: Services
) -> None:
    victim = seed_user(services)
    attacker = client(make_auth)
    at = address()
    # 12 pair failures: the pair delay is at its 1-hour cap, so it outlasts the 1,000 requests.
    owner_execute(
        services,
        "INSERT INTO login_attempts (email_hash, ip_hash, success, at)"
        " SELECT :e, :i, FALSE, now() - make_interval(secs => g) FROM generate_series(1, 12) g",
        e=email_hash(HMAC_KEY.encode(), victim.email),
        i=ip_hash(HMAC_KEY.encode(), at),
    )
    codes = {login(attacker, victim.email, "wrong-guess-123", at).status_code for _ in range(1000)}
    assert codes == {429}  # the throttle is unchanged: every request is still refused
    rows = throttled_rows(services, victim.id)
    assert len(rows) == 1
    assert "suppressed" not in rows[0]  # written only when something was suppressed
    # The next window's row carries how many were suppressed.
    open_cap_windows(services)
    assert login(attacker, victim.email, "wrong-guess-123", at).status_code == 429
    rows = throttled_rows(services, victim.id)
    assert [r.get("suppressed") for r in rows] == [None, 999]
    assert set(rows[0]) == {"stage", "scope", "retry_after"}
    assert set(rows[1]) == {"stage", "scope", "retry_after", "suppressed"}


def test_the_cap_is_per_subject(make_auth: AuthFactory, services: Services) -> None:
    first, second = seed_user(services), seed_user(services)
    attacker = client(make_auth)
    at = address()
    for user in (first, second):
        for _ in range(5):
            login(attacker, user.email, "wrong-guess-123", at)
        for _ in range(3):
            assert login(attacker, user.email, "wrong-guess-123", at).status_code == 429
    assert len(throttled_rows(services, first.id)) == 1
    assert len(throttled_rows(services, second.id)) == 1


def refusal_rows(services: Services) -> int:
    return int(
        owner_rows(
            services, "SELECT count(*) FROM audit_log WHERE action = 'auth.invitation.refused'"
        )[0][0]
    )


def test_a_thousand_refused_invitations_from_one_address_write_one_audit_row(
    make_auth: AuthFactory, services: Services
) -> None:
    auth = client(make_auth)
    at = address()
    before = refusal_rows(services)
    answers = set()
    for _ in range(1000):
        auth.clock.now += 61
        response = auth.post(
            "/accept-invitation",
            {
                "token": secrets.token_urlsafe(32),
                "email": f"{secrets.token_hex(6)}@example.invalid",
                "password": secrets.token_urlsafe(16),
            },
            headers={"X-Forwarded-For": at, "X-Request-ID": "same-request-id"},
        )
        answers.add((response.status_code, response.content))
    assert len(answers) == 1  # every refusal identical (A50)
    assert next(iter(answers))[0] == 400
    assert refusal_rows(services) - before == 1
    # Another address has its own window.
    auth.clock.now += 61
    auth.post(
        "/accept-invitation",
        {
            "token": secrets.token_urlsafe(32),
            "email": "x@example.invalid",
            "password": secrets.token_urlsafe(16),
        },
        headers={"X-Forwarded-For": address()},
    )
    assert refusal_rows(services) - before == 2


def test_audit_details_and_redis_keys_carry_no_raw_or_blind_index_value(
    make_auth: AuthFactory, services: Services
) -> None:
    victim = seed_user(services)
    attacker = client(make_auth)
    at = address()
    for _ in range(7):
        login(attacker, victim.email, "wrong-guess-123", at)
    r = sync_redis.Redis.from_url(services.redis_url)
    keys = b" ".join(r.scan_iter("auditcap:*")).decode()
    for value in (
        victim.email,
        at,
        email_hash(HMAC_KEY.encode(), victim.email),
        ip_hash(HMAC_KEY.encode(), at),
    ):
        assert value not in keys
        assert all(value not in str(row) for row in throttled_rows(services, victim.id))
    assert "auth.login.throttled" in audit_actions(services, victim.id)


@pytest.mark.parametrize("scope", ["pair", "address", "email"])
def test_subject_tags_are_stable_within_a_process_and_hide_the_subject(scope: str) -> None:
    subject = f"{scope}-subject"
    assert audit_cap.subject_tag(subject) == audit_cap.subject_tag(subject)
    assert subject not in audit_cap.subject_tag(subject)
