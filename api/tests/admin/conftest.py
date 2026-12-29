"""Fixtures for the invitation and user-administration tests (S2-13a).

Reuses the S2-05 fixtures: users sign in with password and TOTP and confirm actions with
:class:`SoftAuthenticator` keys that sign for real (the owner's 7 Dec 2026 decision for tests).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from tradeapi.app import create_app
from tradeapi.auth.passwords import Passwords
from tradeapi.logging import configure_logging

from ..auth.conftest import (  # noqa: F401 - `services` is the session fixture, re-exported
    BACKEND_OPTIONS,
    FAST_HASHER,
    AuthClient,
    SeededUser,
    fresh_peer,
    make_auth,
    services,
)
from ..conftest import LogCapture
from ..owner.conftest import (
    KeyClient,
    make_keys,  # noqa: F401 - the fixture, re-exported for this package
)

TOTP_SECRET = re.compile(r"[?&]secret=([A-Z2-7]+)")


def admin_context(owner: KeyClient) -> None:
    """Switch a signed-in platform owner to the admin context (a fresh TOTP code)."""
    response = owner.post("/auth/context", {"context": "admin", "code": owner.next_code()})
    assert response.status_code == 200, response.text


def step_up_post(
    client: KeyClient, path: str, action: str, payload: dict[str, Any], *, key: str = "k1"
) -> httpx.Response:
    proof = client.proof(key, action, payload)
    return client.post(path, {"payload": payload, "step_up": proof})


def step_up_patch(
    client: KeyClient, path: str, action: str, payload: dict[str, Any], *, key: str = "k1"
) -> httpx.Response:
    proof = client.proof(key, action, payload)
    client.tick()
    token = client.auth.csrf_token or client.auth.get_csrf()
    response: httpx.Response = client.http.patch(
        f"/api/v1{path}",
        json={"payload": payload, "step_up": proof},
        headers={"X-CSRF-Token": token},
    )
    return response


@dataclass
class Invited:
    token: str
    email: str
    invitation_id: str


def invite(owner: KeyClient, name: str = "New account") -> Invited:
    return invite_email(owner, f"{uuid.uuid4().hex}@example.invalid", name)


def invite_email(owner: KeyClient, email: str, name: str = "New account") -> Invited:
    response = step_up_post(
        owner,
        "/platform/invitations",
        "platform.invite",
        {"email": email, "account_display_name": name},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["accept_path"] == f"/invite#token={body['token']}"
    return Invited(body["token"], email, body["invitation_id"])


Browser = Callable[[KeyClient], AuthClient]


@pytest.fixture
def browser_for(logs: LogCapture) -> Iterator[Browser]:
    """A second browser with no cookies, on its own app built from the owner's settings (same
    keys, relying party and clock), so it shares the database and Redis but not the event loop."""
    clients: list[TestClient] = []

    def build(owner: KeyClient) -> AuthClient:
        settings = getattr(owner.http.app, "state").settings  # noqa: B009 - typed as ASGI app
        app = create_app(
            settings,
            passwords=Passwords(FAST_HASHER),
            clock=owner.auth.clock,
        )
        configure_logging("INFO", stream=logs.stream)  # create_app reset it to stderr
        client = TestClient(
            app,
            base_url="https://testserver",
            backend_options=BACKEND_OPTIONS,
            client=(fresh_peer(), 50000),
        )
        client.__enter__()
        clients.append(client)
        return AuthClient(client=client, clock=owner.auth.clock)

    yield build
    for client in clients:
        client.__exit__(None, None, None)


def accept(
    browser: AuthClient, invited: Invited, password: str, email: str | None = None
) -> httpx.Response:
    browser.clock.now += 61  # a fresh rate-limit window
    return browser.post(
        "/accept-invitation",
        {"token": invited.token, "email": email or invited.email, "password": password},
    )


def as_seeded(accepted: dict[str, Any], email: str, password: str) -> SeededUser:
    """The accepted user in the shape the sign-in helpers take (secret from the TOTP URI)."""
    match = TOTP_SECRET.search(str(accepted["totp_uri"]))
    assert match is not None
    return SeededUser(
        uuid.UUID(accepted["user_id"]),
        email,
        password,
        match.group(1),
        (uuid.UUID(accepted["account_id"]),),
    )
