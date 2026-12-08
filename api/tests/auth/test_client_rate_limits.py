"""TD-03 through the real app and Redis: per-client buckets behind the trusted web hop, and the
per-email login limit.

The app sees the socket peer chosen per test (``make_auth(peer=...)``); ``TRUSTED_PROXIES`` names
the web container's address only, as in compose.
"""

from __future__ import annotations

import httpx
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from tradeapi.auth.ratelimit import EMAIL_LIMIT, LIMIT
from tradeapi.auth.routes import AuthService

from ..conftest import LogCapture
from .conftest import AUTH, AuthClient, AuthFactory, Services, require_services, seed_user

require_services()

WEB = "10.231.27.10"  # the web container's fixed address in compose
OTHER_PEER = "10.231.27.99"  # anything else on the network (or the host gateway)


def csrf_as(auth: AuthClient, client_ip: str | None) -> httpx.Response:
    headers = {} if client_ip is None else {"X-Forwarded-For": client_ip}
    response: httpx.Response = auth.client.get(f"{AUTH}/csrf", headers=headers)
    return response


def spend(auth: AuthClient, client_ip: str | None, times: int) -> list[int]:
    return [csrf_as(auth, client_ip).status_code for _ in range(times)]


def test_two_clients_behind_the_trusted_web_hop_have_separate_buckets(
    make_auth: AuthFactory,
) -> None:
    auth = make_auth(peer=WEB, trusted_proxies=f"{WEB}/32")
    assert spend(auth, "203.0.113.1", LIMIT) == [200] * LIMIT
    assert csrf_as(auth, "203.0.113.1").status_code == 429  # client 1 is out
    assert csrf_as(auth, "203.0.113.2").status_code == 200  # client 2 is not


def test_a_forged_header_from_an_untrusted_peer_does_not_open_a_new_bucket(
    make_auth: AuthFactory,
) -> None:
    auth = make_auth(peer=OTHER_PEER, trusted_proxies=f"{WEB}/32")
    assert spend(auth, "203.0.113.1", LIMIT) == [200] * LIMIT
    assert csrf_as(auth, "203.0.113.2").status_code == 429  # same peer, same bucket


def test_with_no_trusted_proxy_the_header_is_ignored(make_auth: AuthFactory) -> None:
    auth = make_auth(peer=WEB)  # TRUSTED_PROXIES empty: S2-03 behaviour
    assert spend(auth, "203.0.113.1", LIMIT) == [200] * LIMIT
    assert csrf_as(auth, "203.0.113.2").status_code == 429


def test_left_entries_a_browser_adds_are_ignored(make_auth: AuthFactory) -> None:
    auth = make_auth(peer=WEB, trusted_proxies=f"{WEB}/32")
    statuses = [csrf_as(auth, f"198.51.100.{i}, 203.0.113.1").status_code for i in range(LIMIT)]
    assert statuses == [200] * LIMIT
    assert csrf_as(auth, "198.51.100.200, 203.0.113.1").status_code == 429


def test_an_unusable_header_from_the_web_hop_uses_the_shared_bucket_and_logs_no_value(
    make_auth: AuthFactory, logs: LogCapture
) -> None:
    auth = make_auth(peer=WEB, trusted_proxies=f"{WEB}/32")
    raw = "203.0.113.77:1234"  # malformed: a port
    assert csrf_as(auth, raw).status_code == 200
    assert csrf_as(auth, None).status_code == 200  # missing
    events = [r for r in logs.records() if r.get("event") == "forwarded_header_unusable"]
    assert [e["problem"] for e in events] == ["malformed", "missing"]  # once per request
    assert "203.0.113.77" not in logs.server_text
    assert WEB not in logs.server_text


# Per-email login limit --------------------------------------------------------------------------


def test_the_eleventh_login_for_one_email_is_refused_across_addresses(
    make_auth: AuthFactory, services: Services
) -> None:
    user, other = seed_user(services), seed_user(services)
    auth = make_auth(peer=WEB, trusted_proxies=f"{WEB}/32")
    # Correct passwords: lockout (failures only) never engages, so only the new limit can refuse.
    for i in range(EMAIL_LIMIT):
        response = auth.post(
            "/login",
            {"email": user.email, "password": user.password},
            headers={"X-Forwarded-For": f"203.0.113.{i + 1}"},
        )
        assert response.status_code == 200, response.text
    refused = auth.post(
        "/login",
        {"email": user.email, "password": user.password},
        headers={"X-Forwarded-For": "203.0.113.250"},
    )
    assert refused.status_code == 429
    assert refused.json()["code"] == "rate_limited"
    # The email is normalised before hashing: case does not open a new window.
    upper = auth.post(
        "/login",
        {"email": user.email.upper(), "password": user.password},
        headers={"X-Forwarded-For": "203.0.113.251"},
    )
    assert upper.status_code == 429
    # Another email is unaffected.
    fine = auth.post(
        "/login",
        {"email": other.email, "password": other.password},
        headers={"X-Forwarded-For": "203.0.113.252"},
    )
    assert fine.status_code == 200


def test_the_email_limit_counts_unknown_emails_too(make_auth: AuthFactory) -> None:
    auth = make_auth(peer=WEB, trusted_proxies=f"{WEB}/32")
    email = "nobody-td03@example.invalid"
    codes = [
        auth.post(
            "/login",
            {"email": email, "password": "x" * 12},
            headers={"X-Forwarded-For": f"203.0.113.{i + 1}"},
        ).json()["code"]
        for i in range(EMAIL_LIMIT + 1)
    ]
    # Five failures lock the email (S2-03); the per-email window is checked first and counts every
    # attempt, locked ones included, so the eleventh is refused by the new limit.
    assert codes == ["invalid_credentials"] * 5 + ["locked"] * 5 + ["rate_limited"]


def test_the_email_limit_fails_closed_when_redis_is_down(
    make_auth: AuthFactory, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = seed_user(services)
    auth = make_auth()
    service = auth.client.app.state.auth  # type: ignore[attr-defined]
    assert isinstance(service, AuthService)

    async def down(_: str) -> bool:
        raise RedisConnectionError("down")

    monkeypatch.setattr(service.email_limiter, "allow", down)
    refused = auth.post("/login", {"email": user.email, "password": user.password})
    assert refused.status_code == 503
    assert refused.json()["code"] == "service_unavailable"


def test_no_raw_address_or_email_is_logged(
    make_auth: AuthFactory, services: Services, logs: LogCapture
) -> None:
    user = seed_user(services)
    auth = make_auth(peer=WEB, trusted_proxies=f"{WEB}/32")
    auth.post(
        "/login",
        {"email": user.email, "password": "wrong-password-x"},
        headers={"X-Forwarded-For": "203.0.113.45"},
    )
    assert "203.0.113.45" not in logs.server_text
    assert user.email not in logs.server_text
