"""TD-03 abuse cases: nobody can lock another person out of their account (owner, 8 Dec 2026).

Through the real app, database and Redis. Clients sit behind the trusted web hop, so each test picks
its client address with ``X-Forwarded-For``. TD-28 (#232): every test draws its own victim and
attacker addresses, so no test can inherit another test's failures (the address rule counts every
failure from an address) or its Redis request windows (every client's fake clock starts at the
same instant). The throttle reads the database clock, and rows are written with the database's
``now()``, so both sides share one clock. Attacker failures are written straight into
``login_attempts`` where the test needs many of them (the API would throttle the attacker long
before 1,000 attempts, which is the point).
"""

from __future__ import annotations

import secrets
from typing import Any, NamedTuple

import httpx
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from tradeapi.auth.crypto import email_hash
from tradeapi.auth.devices import DEVICE_COOKIE
from tradeapi.auth.routes import AuthService

from ..conftest import LogCapture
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

require_services()

WEB = "10.231.27.10"


def fresh_address() -> str:
    """A client address no other test uses (100.64.0.0/10, shared address space)."""
    return f"100.{64 + secrets.randbelow(64)}.{secrets.randbelow(256)}.{1 + secrets.randbelow(254)}"


def client(make_auth: AuthFactory, key: str) -> AuthClient:
    return make_auth(peer=WEB, trusted_proxies=f"{WEB}/32", hmac_key=key)


def login(auth: AuthClient, email: str, password: str, address: str) -> httpx.Response:
    auth.clock.now += 61  # a fresh per-address request window
    return auth.post(
        "/login", {"email": email, "password": password}, headers={"X-Forwarded-For": address}
    )


def full_login(auth: AuthClient, user: SeededUser, address: str) -> httpx.Response:
    first = login(auth, user.email, user.password, address)
    if first.status_code != 200:
        return first
    auth.clock.now += 30
    return auth.post("/totp", {"code": auth.code(user)}, headers={"X-Forwarded-For": address})


def flood(services: Services, key: str, email: str, count: int, *, seconds_ago: int = 1) -> None:
    """``count`` failures for ``email`` from ``count`` different addresses, within the window."""
    owner_execute(
        services,
        "INSERT INTO login_attempts (email_hash, ip_hash, success, at)"
        " SELECT :h, md5(g::text) || md5((g + 7)::text), FALSE,"
        " now() - make_interval(secs => :s + g * 0.3) FROM generate_series(1, :n) g",
        h=email_hash(key.encode(), email),
        n=count,
        s=seconds_ago,
    )


@pytest.fixture
def key() -> str:
    return HMAC_KEY  # TD-07: the run's key, which seed_user uses for the blind index


class Addresses(NamedTuple):
    victim: str
    attacker: str


@pytest.fixture
def addr() -> Addresses:
    """This test's own victim and attacker addresses (TD-28)."""
    victim = fresh_address()
    attacker = fresh_address()
    while attacker == victim:
        attacker = fresh_address()
    return Addresses(victim, attacker)


def test_a_thousand_failures_do_not_stop_the_victim_with_a_device_cookie(
    make_auth: AuthFactory,
    services: Services,
    key: str,
    addr: Addresses,
) -> None:
    victim = seed_user(services)
    browser = client(make_auth, key)
    assert full_login(browser, victim, addr.victim).status_code == 200
    assert browser.client.cookies.get(DEVICE_COOKIE)
    flood(services, key, victim.email, 1000)
    assert full_login(browser, victim, addr.victim).status_code == 200


def test_without_a_device_cookie_the_victim_waits_at_most_sixty_seconds(
    make_auth: AuthFactory,
    services: Services,
    key: str,
    addr: Addresses,
) -> None:
    victim = seed_user(services)
    flood(services, key, victim.email, 1000)
    fresh = client(make_auth, key)
    waiting = login(fresh, victim.email, victim.password, addr.victim)
    assert waiting.status_code == 429
    assert waiting.json()["code"] == "throttled"
    assert 1 <= int(waiting.headers["retry-after"]) <= 60
    # Once the cap has passed since the last failure, the victim gets in.
    owner_execute(
        services,
        "UPDATE login_attempts SET at = at - interval '61 seconds' WHERE email_hash = :h",
        h=email_hash(key.encode(), victim.email),
    )
    assert full_login(fresh, victim, addr.victim).status_code == 200


def test_one_attacker_address_is_throttled_and_others_are_not(
    make_auth: AuthFactory,
    services: Services,
    key: str,
    logs: LogCapture,
    addr: Addresses,
) -> None:
    victim = seed_user(services)
    attacker = client(make_auth, key)
    codes = [
        login(attacker, victim.email, "wrong-guess-123", addr.attacker).status_code
        for _ in range(6)
    ]
    assert codes == [401] * 5 + [429]
    # The victim, from their own address and without a device cookie, is not affected.
    bystander = client(make_auth, key)
    assert full_login(bystander, victim, addr.victim).status_code == 200
    # Audited and logged with hashes only.
    assert "auth.login.throttled" in audit_actions(services, victim.id)
    assert "login_throttled" in logs.server_text
    for raw in (victim.email, addr.attacker, addr.victim):
        assert raw not in logs.server_text


def test_the_pair_delay_grows_and_caps_at_one_hour(
    make_auth: AuthFactory,
    services: Services,
    key: str,
    addr: Addresses,
) -> None:
    victim = seed_user(services)
    attacker = client(make_auth, key)
    assert login(attacker, victim.email, "wrong-guess-123", addr.attacker).status_code == 401
    (ip_hash,) = owner_rows(
        services,
        "SELECT ip_hash FROM login_attempts WHERE email_hash = :h ORDER BY id DESC LIMIT 1",
        h=email_hash(key.encode(), victim.email),
    )[0]
    waits = []
    for failures in (5, 6, 8, 11, 30):
        owner_execute(
            services,
            "DELETE FROM login_attempts WHERE email_hash = :h OR ip_hash = :i",
            h=email_hash(key.encode(), victim.email),
            i=ip_hash,
        )
        owner_execute(
            services,
            "INSERT INTO login_attempts (email_hash, ip_hash, success, at)"
            " SELECT :h, :i, FALSE, now() - make_interval(secs => g) FROM generate_series(1, :n) g",
            h=email_hash(key.encode(), victim.email),
            i=ip_hash,
            n=failures,
        )
        response = login(attacker, victim.email, "wrong-guess-123", addr.attacker)
        assert response.status_code == 429
        waits.append(int(response.headers["retry-after"]))
    assert waits[0] <= 60 < waits[1] <= 120 < waits[2] <= 480 < waits[3] <= 3600
    assert waits[4] <= 3600 and waits[4] > 3500  # capped


def test_unknown_and_registered_emails_get_identical_answers_and_work(
    make_auth: AuthFactory,
    services: Services,
    key: str,
    monkeypatch: pytest.MonkeyPatch,
    addr: Addresses,
) -> None:
    registered = seed_user(services)
    unknown = f"nobody-{secrets.token_hex(4)}@example.invalid"
    answers: dict[str, list[tuple[int, dict[str, Any], str | None]]] = {}
    hashes: dict[str, int] = {}
    for label, email, address in (
        ("registered", registered.email, fresh_address()),
        ("unknown", unknown, fresh_address()),
    ):
        auth = client(make_auth, key)
        service = auth.client.app.state.auth  # type: ignore[attr-defined]
        assert isinstance(service, AuthService)
        calls = {"n": 0}
        verify = service.passwords.verify

        def counting(stored: str | None, password: str, _v: Any = verify, _c: Any = calls) -> bool:
            _c["n"] += 1
            return bool(_v(stored, password))

        monkeypatch.setattr(service.passwords, "verify", counting)
        out = []
        for _ in range(6):
            r = login(auth, email, "wrong-guess-123", address)
            body = r.json()
            body.pop("request_id")
            retry = r.headers.get("retry-after")
            out.append((r.status_code, body, None if retry is None else "set"))
        answers[label] = out
        hashes[label] = calls["n"]
    assert answers["registered"] == answers["unknown"]
    assert (
        hashes["registered"] == hashes["unknown"] == 5
    )  # Argon2 for each failure, none when throttled


def test_redis_down_still_fails_closed(
    make_auth: AuthFactory,
    services: Services,
    key: str,
    monkeypatch: pytest.MonkeyPatch,
    addr: Addresses,
) -> None:
    user = seed_user(services)
    auth = client(make_auth, key)
    service = auth.client.app.state.auth  # type: ignore[attr-defined]
    assert isinstance(service, AuthService)

    async def down(_: str) -> bool:
        raise RedisConnectionError("down")

    auth.get_csrf()  # the CSRF read is rate-limited too; take it before Redis goes down
    monkeypatch.setattr(service.limiter, "allow", down)
    refused = login(auth, user.email, user.password, addr.victim)
    assert refused.status_code == 503
    assert refused.json()["code"] == "service_unavailable"


def test_the_device_cookie_is_host_only_http_only_and_stored_as_an_hmac(
    make_auth: AuthFactory,
    services: Services,
    key: str,
    addr: Addresses,
) -> None:
    user = seed_user(services)
    browser = client(make_auth, key)
    response = full_login(browser, user, addr.victim)
    assert response.status_code == 200
    header = next(
        h for h in response.headers.get_list("set-cookie") if h.startswith(f"{DEVICE_COOKIE}=")
    )
    lowered = header.lower()
    for attribute in ("httponly", "secure", "samesite=strict", "path=/", f"max-age={30 * 86400}"):
        assert attribute in lowered, attribute
    assert "domain=" not in lowered
    token = browser.client.cookies.get(DEVICE_COOKIE)
    assert token
    rows = owner_rows(
        services,
        "SELECT token_hash, expires_at - created_at FROM login_devices WHERE user_id = :u",
        u=user.id,
    )
    assert len(rows) == 1
    assert token not in str(rows)
    assert rows[0][1].days == 30


def test_another_users_device_cookie_does_not_exempt_anyone(
    make_auth: AuthFactory,
    services: Services,
    key: str,
    addr: Addresses,
) -> None:
    owner_of_cookie, victim = seed_user(services), seed_user(services)
    browser = client(make_auth, key)
    assert full_login(browser, owner_of_cookie, addr.victim).status_code == 200
    flood(services, key, victim.email, 50)
    # The cookie belongs to someone else: this client is treated as having none.
    assert login(browser, victim.email, victim.password, addr.victim).status_code == 429
