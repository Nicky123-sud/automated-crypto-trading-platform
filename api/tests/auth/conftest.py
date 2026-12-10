"""Fixtures for auth tests against a real TimescaleDB and Redis (S2-03).

``DATABASE_URL`` is the owner connection: it migrates, provisions ``api_login`` with a random
password, seeds users and inspects results. The app under test connects as ``api_login``
(NOBYPASSRLS, member of ``api_app``), so every request runs under the 0003 grants and RLS.

Modules that need the services call :func:`require_services` at import. Without ``DATABASE_URL``
and ``REDIS_URL`` they skip, unless ``REQUIRE_DB=1``, in which case they fail.
"""

from __future__ import annotations

import asyncio
import base64
import os
import secrets
import sys
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from db import roles
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text

from tradeapi.app import create_app
from tradeapi.auth import pii
from tradeapi.auth.crypto import email_hash, seal_totp_secret
from tradeapi.auth.passwords import Passwords
from tradeapi.auth.totp import INTERVAL, code_at, new_secret
from tradeapi.logging import configure_logging

from ..conftest import PII_KEK, LogCapture, make_settings

OWNER_URL = os.environ.get("DATABASE_URL")
REDIS_URL = os.environ.get("REDIS_URL")
ALEMBIC_INI = Path(__file__).resolve().parents[3] / "db" / "alembic.ini"
DEAD_DB_URL = "postgresql+psycopg://nobody:placeholder-pw@127.0.0.1:1/none"
# TD-07: login finds a user by the email HMAC, so every client of a run shares one HMAC key and
# the seeding below computes the same blind index. Clients still get separate rate-limit buckets:
# each has its own peer address (fresh_peer). The data keys are wrapped by the run's PII_KEK.
HMAC_KEY = secrets.token_urlsafe(32)
PII_KEK_BYTES = base64.b64decode(PII_KEK)


def fresh_peer() -> str:
    """A random address in the benchmarking range (RFC 2544), one per test client."""
    return f"198.18.{secrets.randbelow(256)}.{secrets.randbelow(254) + 1}"


# Generated per run, never committed.
KEK = secrets.token_bytes(32)
KEK_B64 = base64.b64encode(KEK).decode()
FAST_HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
START = 1_800_000_000.0  # the fake TOTP and rate-limit clock

AUTH = "/api/v1/auth"
# Async psycopg cannot use Windows' default Proactor loop (CI and the container are Linux).
BACKEND_OPTIONS: dict[str, Any] = (
    {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
)


def require_services() -> None:
    if OWNER_URL and REDIS_URL:
        return
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL or REDIS_URL is not set")
    pytest.skip(
        "DATABASE_URL and REDIS_URL not set; auth service tests run in CI",
        allow_module_level=True,
    )


@dataclass(frozen=True)
class Services:
    owner: Engine
    api_url: str
    redis_url: str


@pytest.fixture(scope="session")
def services() -> Iterator[Services]:
    assert OWNER_URL is not None
    assert REDIS_URL is not None
    # Alembic's env.py reads DATABASE_URL; migration 0009 needs the run's keys when rows exist.
    names = {"DATABASE_URL": OWNER_URL, "PII_KEK": PII_KEK, "AUTH_HMAC_KEY": HMAC_KEY}
    previous = {name: os.environ.get(name) for name in names}
    os.environ.update(names)
    try:
        command.upgrade(Config(str(ALEMBIC_INI)), "head")
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
    password = "probe-" + secrets.token_urlsafe(24)
    plain = OWNER_URL.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(plain) as conn, conn.cursor() as cur:
        roles.provision_api_login(cur, password)
    api_url = (
        make_url(OWNER_URL)
        .set(username="api_login", password=password)
        .render_as_string(hide_password=False)
    )
    owner = create_engine(OWNER_URL)
    yield Services(owner=owner, api_url=api_url, redis_url=REDIS_URL)
    owner.dispose()


# Seeding and inspection (owner connection) -------------------------------------------------------


@dataclass(frozen=True)
class SeededUser:
    id: uuid.UUID
    email: str
    password: str
    secret: str
    accounts: tuple[uuid.UUID, ...]


def set_local(conn: Any, name: str, value: str) -> None:
    conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": name, "v": value})


def seed_user(
    services: Services,
    *,
    platform_role: str = "none",
    accounts: int = 1,
    disabled: bool = False,
    kek: bytes = KEK,
) -> SeededUser:
    email = f"{uuid.uuid4().hex}@example.invalid"
    password = secrets.token_urlsafe(18)
    secret = new_secret()
    user_id = uuid.uuid4()
    dek, wrapped = pii.new_user_keys(PII_KEK_BYTES, user_id)  # TD-07
    sealed_email = pii.seal_email(dek, user_id, email)
    with services.owner.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email_hash, email_ct, email_nonce, password_hash,"
                " platform_role, disabled_at)"
                " VALUES (:u, :eh, :ec, :en, :h, :r, CASE WHEN :d THEN now() END)"
            ),
            {
                "u": user_id,
                "eh": email_hash(HMAC_KEY.encode(), email),
                "ec": sealed_email.ciphertext,
                "en": sealed_email.nonce,
                "h": FAST_HASHER.hash(password),
                "r": platform_role,
                "d": disabled,
            },
        )
        conn.execute(
            text(
                "INSERT INTO user_data_keys (user_id, wrapped_dek, nonce, kek_version)"
                " VALUES (:u, :w, :n, :v)"
            ),
            {"u": user_id, "w": wrapped.wrapped, "n": wrapped.nonce, "v": wrapped.kek_version},
        )
        account_ids = []
        for i in range(accounts):
            account_id = uuid.uuid4()
            name = pii.seal_account_name(dek, account_id, user_id, f"acct-{i}-{account_id.hex[:8]}")
            conn.execute(
                text(
                    "INSERT INTO accounts (id, display_name_ct, display_name_nonce,"
                    " display_name_key_user) VALUES (:a, :c, :n, :u)"
                ),
                {"a": account_id, "c": name.ciphertext, "n": name.nonce, "u": user_id},
            )
            set_local(conn, "app.account_id", str(account_id))
            conn.execute(
                text(
                    "INSERT INTO account_memberships (account_id, user_id, role)"
                    " VALUES (:a, :u, 'account_owner')"
                ),
                {"a": account_id, "u": user_id},
            )
            account_ids.append(account_id)
        sealed = seal_totp_secret(kek, user_id, secret)
        conn.execute(
            text(
                "INSERT INTO totp_secrets (user_id, ciphertext, nonce, key_version)"
                " VALUES (:u, :c, :n, :v)"
            ),
            {"u": user_id, "c": sealed.ciphertext, "n": sealed.nonce, "v": sealed.key_version},
        )
    return SeededUser(user_id, email, password, secret, tuple(account_ids))


def owner_rows(services: Services, sql: str, **params: object) -> list[tuple[Any, ...]]:
    """Read as the owner with every scope set (in case the owner role is not a superuser)."""
    with services.owner.begin() as conn:
        set_local(conn, "app.scope", "platform")
        if "u" in params:
            set_local(conn, "app.user_id", str(params["u"]))
        return [tuple(r) for r in conn.execute(text(sql), params)]


def owner_execute(services: Services, sql: str, **params: object) -> None:
    with services.owner.begin() as conn:
        if "u" in params:
            set_local(conn, "app.user_id", str(params["u"]))
        if "a" in params:
            set_local(conn, "app.account_id", str(params["a"]))
        conn.execute(text(sql), params)


def audit_actions(services: Services, user_id: uuid.UUID) -> list[str]:
    rows = owner_rows(
        services, "SELECT action FROM audit_log WHERE actor_user_id = :id ORDER BY id", id=user_id
    )
    return [str(r[0]) for r in rows]


# The app under test ------------------------------------------------------------------------------


@dataclass
class FakeClock:
    now: float = START

    def __call__(self) -> float:
        return self.now


@dataclass
class AuthClient:
    client: TestClient
    clock: FakeClock
    csrf_token: str = ""
    last: dict[str, str] = field(default_factory=dict)

    def get_csrf(self) -> str:
        response = self.client.get(f"{AUTH}/csrf")
        assert response.status_code == 200, response.text
        self.csrf_token = str(response.json()["csrf"])
        return self.csrf_token

    def post(
        self,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        csrf: bool = True,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        sent = dict(headers or {})
        if csrf:
            sent["X-CSRF-Token"] = self.csrf_token or self.get_csrf()
        response: httpx.Response = self.client.post(f"{AUTH}{path}", json=body or {}, headers=sent)
        for name, value in response.cookies.items():
            self.last[name] = value
        return response

    def code(self, user: SeededUser, offset: int = 0) -> str:
        return code_at(user.secret, int(self.clock()) // INTERVAL + offset)

    def login(self, user: SeededUser, password: str | None = None) -> httpx.Response:
        return self.post("/login", {"email": user.email, "password": password or user.password})

    def sign_in(self, user: SeededUser) -> httpx.Response:
        assert self.login(user).status_code == 200
        self.clock.now += INTERVAL  # a fresh step for every sign-in
        response = self.post("/totp", {"code": self.code(user)})
        assert response.status_code == 200, response.text
        return response

    def use_cookies(self, cookies: dict[str, str]) -> None:
        """Replace the client's cookies (to replay an old session cookie, for example)."""
        self.client.cookies.clear()
        for name, value in cookies.items():
            self.client.cookies.set(name, value)


AuthFactory = Callable[..., AuthClient]


@pytest.fixture
def make_auth(services: Services, logs: LogCapture) -> Iterator[AuthFactory]:
    clients: list[TestClient] = []

    def build(
        *,
        kek_b64: str = KEK_B64,
        db_url: str | None = None,
        hmac_key: str | None = None,
        peer: str | None = None,
        trusted_proxies: str = "",
    ) -> AuthClient:
        settings = make_settings(
            DATABASE_URL=db_url or services.api_url,
            REDIS_URL=services.redis_url,
            TOTP_KEK=kek_b64,
            # One HMAC key per run (the blind index); a fresh peer keeps rate-limit buckets apart.
            AUTH_HMAC_KEY=hmac_key or HMAC_KEY,
            TRUSTED_PROXIES=trusted_proxies,  # TD-03; empty: forwarded headers are ignored
        )
        clock = FakeClock()
        app = create_app(settings, passwords=Passwords(FAST_HASHER), clock=clock)
        configure_logging("INFO", stream=logs.stream)
        client = TestClient(
            app,
            base_url="https://testserver",
            backend_options=BACKEND_OPTIONS,
            client=(peer or fresh_peer(), 50000),  # TD-03: the peer the API sees
        )
        client.__enter__()
        clients.append(client)
        return AuthClient(client=client, clock=clock)

    yield build
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def auth(make_auth: AuthFactory) -> AuthClient:
    return make_auth()
