"""Fixtures for the hardware-key tests (S2-05) against a real TimescaleDB and Redis.

The app runs as ``api_login`` with a relying party configured; users sign in with password and TOTP
as in S2-03; keys are :class:`SoftAuthenticator` objects that sign for real.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from tradeapi.app import create_app
from tradeapi.auth.passwords import Passwords
from tradeapi.auth.totp import INTERVAL, code_at
from tradeapi.logging import configure_logging

from ..auth.conftest import (
    BACKEND_OPTIONS,
    FAST_HASHER,
    HMAC_KEY,
    KEK_B64,
    AuthClient,
    FakeClock,
    SeededUser,
    Services,
    fresh_peer,
    owner_rows,
    require_services,
    seed_user,
    services,  # noqa: F401 - the session fixture, re-exported for this package
)
from ..conftest import LogCapture, make_settings
from .soft_authenticator import SoftAuthenticator, unb64url

require_services()

RP_ID = "platform.example.test"
ORIGIN = "https://platform.example.test"
API = "/api/v1"


@dataclass
class KeyClient:
    """A signed-in user with an HTTP client, and helpers for the hardware-key ceremonies."""

    auth: AuthClient
    user: SeededUser
    keys: dict[str, SoftAuthenticator] = field(default_factory=dict)

    @property
    def http(self) -> TestClient:
        return self.auth.client

    def tick(self) -> None:
        self.auth.clock.now += 61  # a fresh rate-limit window and TOTP step for every call

    def post(self, path: str, body: dict[str, Any] | None = None) -> httpx.Response:
        self.tick()
        token = self.auth.csrf_token or self.auth.get_csrf()
        response: httpx.Response = self.http.post(
            f"{API}{path}", json=body or {}, headers={"X-CSRF-Token": token}
        )
        return response

    def get(self, path: str) -> httpx.Response:
        self.tick()
        response: httpx.Response = self.http.get(f"{API}{path}")
        return response

    def code(self) -> str:
        return self.auth.code(self.user)

    def next_code(self) -> str:
        """The code that will be current when the next request is sent (after its tick)."""
        return code_at(self.user.secret, int(self.auth.clock.now + 61) // INTERVAL)

    # Registration --------------------------------------------------------------------------------

    def options(
        self, label: str, *, step_up: dict[str, Any] | None = None, code: str | None = None
    ) -> httpx.Response:
        self.tick()
        body: dict[str, Any] = {"payload": {"label": label}, "code": code or self.code()}
        if step_up is not None:
            body["step_up"] = step_up
        token = self.auth.csrf_token or self.auth.get_csrf()
        response: httpx.Response = self.http.post(
            f"{API}/webauthn/register/options", json=body, headers={"X-CSRF-Token": token}
        )
        return response

    def verify(self, challenge_id: str, label: str, credential: dict[str, Any]) -> httpx.Response:
        return self.post(
            "/webauthn/register/verify",
            {"challenge_id": challenge_id, "payload": {"label": label}, "credential": credential},
        )

    def register(
        self, label: str, authenticator: SoftAuthenticator | None = None, *, via: str | None = None
    ) -> httpx.Response:
        """Register a key; ``via`` names an existing key that confirms the step-up."""
        key = authenticator or SoftAuthenticator(RP_ID, ORIGIN)
        proof = None
        if via is not None:
            proof = self.proof(via, "webauthn.register", {"label": label})
        response = self.options(label, step_up=proof)
        assert response.status_code == 200, response.text
        body = response.json()
        challenge = unb64url(body["options"]["challenge"])
        result = self.verify(body["challenge_id"], label, key.register(challenge))
        if result.status_code == 201:
            self.keys[label] = key
        return result

    # Step-up -------------------------------------------------------------------------------------

    def challenge(self, action: str, payload: dict[str, Any]) -> httpx.Response:
        return self.post("/owner/challenge", {"action": action, "payload": payload})

    def proof(
        self,
        label: str,
        action: str,
        payload: dict[str, Any],
        *,
        confirmation: str | None = None,
        **assertion: Any,
    ) -> dict[str, Any]:
        """Ask for a challenge and answer it with the key called ``label``."""
        response = self.challenge(action, payload)
        assert response.status_code == 200, response.text
        body = response.json()
        challenge = unb64url(body["options"]["challenge"])
        return {
            "challenge_id": body["challenge_id"],
            "credential": self.keys[label].assert_(challenge, **assertion),
            "confirmation": body["confirmation"] if confirmation is None else confirmation,
        }

    def ping(self, payload: dict[str, Any], proof: dict[str, Any] | None) -> httpx.Response:
        body: dict[str, Any] = {"payload": payload}
        if proof is not None:
            body["step_up"] = proof
        return self.post("/owner/ping", body)


def audit_rows(services: Services, user_id: object, prefix: str = "auth.") -> list[tuple[Any, ...]]:  # noqa: F811
    return owner_rows(
        services,
        "SELECT action, details FROM audit_log WHERE actor_user_id = :id AND action LIKE :p"
        " ORDER BY chain_seq",
        id=user_id,
        p=f"{prefix}%",
    )


@pytest.fixture
def make_keys(services: Services, logs: LogCapture) -> Iterator[Any]:  # noqa: F811
    clients: list[TestClient] = []

    def build(*, accounts: int = 1, platform_role: str = "none", env: str = "test") -> KeyClient:
        settings = make_settings(
            DATABASE_URL=services.api_url,
            REDIS_URL=services.redis_url,
            TOTP_KEK=KEK_B64,
            AUTH_HMAC_KEY=HMAC_KEY,  # TD-07: the run's key (the blind index)
            WEBAUTHN_RP_ID=RP_ID,
            WEBAUTHN_ORIGINS=ORIGIN,
            env=env,
        )
        clock = FakeClock()
        app = create_app(settings, passwords=Passwords(FAST_HASHER), clock=clock)
        configure_logging("INFO", stream=logs.stream)
        client = TestClient(
            app,
            base_url="https://testserver",
            backend_options=BACKEND_OPTIONS,
            client=(fresh_peer(), 50000),  # its own rate-limit bucket
        )
        client.__enter__()
        clients.append(client)
        auth = AuthClient(client=client, clock=clock)
        user = seed_user(services, accounts=accounts, platform_role=platform_role)
        auth.sign_in(user)
        return KeyClient(auth=auth, user=user)

    yield build
    for client in clients:
        client.__exit__(None, None, None)
