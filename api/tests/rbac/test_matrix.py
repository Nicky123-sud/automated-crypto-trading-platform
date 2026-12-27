"""Permission matrix over HTTP against the real database (S2-04).

Every route of the app (the real routes plus probe routes mounted only here) is called by each of
the six principals, once with the session on their own account and once on another account. A route
the matrix allows must get past the RBAC layer (not 401/403); a refused one must get the matrix's
status with an RBAC error code. The probe routes also show what data each scope can see.

Sessions are inserted directly by the owner connection (a fresh one for every request), so a call
to ``/logout`` cannot affect the next case and no TOTP step is used.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from fastapi import APIRouter, Request
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection
from starlette.websockets import WebSocketDisconnect

from tradeapi.app import create_app
from tradeapi.auth.cookies import PENDING_COOKIE, SESSION_COOKIE
from tradeapi.auth.crypto import new_token, token_hash
from tradeapi.auth.csrf import CSRF_COOKIE
from tradeapi.auth.passwords import Passwords
from tradeapi.db import account_tx, platform_tx
from tradeapi.errors import ApiError
from tradeapi.rbac import Authz, Declaration, Principal, check_declarations, requires
from tradeapi.rbac.deps import engine_of
from tradeapi.rbac.matrix import ALLOWED, expected_status
from tradeapi.rbac.roles import ACCOUNT_DECLARATIONS, PLATFORM_DECLARATIONS

from ..auth.conftest import (
    BACKEND_OPTIONS,
    FAST_HASHER,
    KEK_B64,
    FakeClock,
    Services,
    owner_execute,
    require_services,
    seed_user,
    services,  # noqa: F401 - the session fixture, imported for this package
)
from ..conftest import make_settings

require_services()

RBAC_CODES = {401: {"unauthorized"}, 403: {"forbidden", "no_active_account"}}
PROBE = "/api/v1/probe"
WS_ORIGIN = "https://app.example.test"
WS_CLOSE = {4401: 401, 4403: 403}  # a refused WebSocket closes with the HTTP status + 4000

INSUFFICIENT_PRIVILEGE = "42501"
LEDGER_DENIED = "denied"


# Probe routes: one per non-public declaration, mounted only in this test app ---------------------

probe = APIRouter(prefix=PROBE)


async def ledger_accounts(conn: AsyncConnection) -> object:
    """TD-08: what this connection can read of capital_ledger.

    Today ``api_app`` has no SELECT on ``capital_ledger`` (0002), so this returns
    ``LEDGER_DENIED`` (SQLSTATE 42501, asserted). If a future migration grants ``api_app``
    SELECT, change ``check_probe_data`` to assert "own account only" for the account scope
    and "nothing" for the platform scope, in the PR that adds the grant.
    """
    try:
        async with conn.begin_nested():
            result = await conn.execute(text("SELECT DISTINCT account_id FROM capital_ledger"))
            return sorted(str(a) for a in result.scalars())
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != INSUFFICIENT_PRIVILEGE:
            raise
        return LEDGER_DENIED


def _probe(declaration: Declaration) -> None:
    async def handler(request: Request) -> dict[str, Any]:
        authz: Authz = request.state.authz  # set by the declared dependency
        out: dict[str, Any] = {"declaration": declaration.value}
        if declaration in ACCOUNT_DECLARATIONS:
            async with account_tx(engine_of(request), authz) as conn:
                result = await conn.execute(text("SELECT account_id FROM halt_state"))
                out["halt_accounts"] = sorted(str(a) for a in result.scalars())
                out["ledger"] = await ledger_accounts(conn)
        elif declaration in PLATFORM_DECLARATIONS:
            async with platform_tx(engine_of(request), authz) as conn:
                halts = await conn.execute(text("SELECT account_id FROM halt_state"))
                audit = await conn.execute(
                    text("SELECT DISTINCT account_id FROM audit_log WHERE account_id IS NOT NULL")
                )
                out["halt_accounts"] = [None if a is None else str(a) for a in halts.scalars()]
                out["audit_accounts"] = [str(a) for a in audit.scalars()]
                out["ledger"] = await ledger_accounts(conn)
        return out

    handler.__name__ = f"probe_{declaration.value}"
    probe.add_api_route(
        f"/{declaration.value}", handler, methods=["GET"], dependencies=[requires(declaration)]
    )


for _declaration in Declaration:
    if _declaration is not Declaration.PUBLIC:
        _probe(_declaration)


# The world: one user per principal, their accounts and another account ---------------------------


@dataclass(frozen=True)
class Actor:
    principal: Principal
    user_id: uuid.UUID | None
    context: str | None  # role_context of the sessions created for this actor
    own_account: uuid.UUID | None


@dataclass(frozen=True)
class World:
    actors: dict[Principal, Actor]
    other_account: uuid.UUID


@pytest.fixture(scope="module")
def world(services: Services) -> World:  # noqa: F811 - the fixture imported above
    owner = seed_user(services)  # account owner of the shared account
    shared = owner.accounts[0]
    viewer = seed_user(services, accounts=0)
    owner_execute(
        services,
        "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :v, 'viewer')",
        a=shared,
        v=viewer.id,
    )
    admin = seed_user(services, platform_role="admin")  # owns an account too
    platform_owner = seed_user(services, platform_role="owner")
    other = seed_user(services).accounts[0]  # nobody above is a member
    # TD-08: ledger rows in every account involved, so a probe that could read the ledger
    # would see its own rows and the other account's.
    for account in (shared, admin.accounts[0], platform_owner.accounts[0], other):
        owner_execute(
            services,
            "INSERT INTO capital_ledger (account_id, entry_type, amount, currency)"
            " VALUES (:a, 'deposit', 1, 'USDT')",
            a=account,
        )
    pending = seed_user(services)
    actors = {
        Principal.ANONYMOUS: Actor(Principal.ANONYMOUS, None, None, None),
        Principal.PENDING: Actor(Principal.PENDING, pending.id, "pending_totp", None),
        Principal.ACCOUNT_VIEWER: Actor(Principal.ACCOUNT_VIEWER, viewer.id, "viewer", shared),
        Principal.ACCOUNT_OWNER: Actor(Principal.ACCOUNT_OWNER, owner.id, "viewer", shared),
        Principal.PLATFORM_ADMIN: Actor(
            Principal.PLATFORM_ADMIN, admin.id, "admin", admin.accounts[0]
        ),
        Principal.PLATFORM_OWNER: Actor(
            Principal.PLATFORM_OWNER, platform_owner.id, "admin", platform_owner.accounts[0]
        ),
    }
    return World(actors, other)


def new_session(
    services: Services,  # noqa: F811
    user_id: uuid.UUID,
    context: str,
    account: uuid.UUID | None,
) -> str:
    token = new_token()
    owner_execute(
        services,
        "INSERT INTO sessions (id_hash, user_id, active_account_id, role_context, expires_at)"
        " VALUES (:h, :u, :acct, :c, now() + interval '1 hour')",
        h=token_hash(token),
        u=user_id,
        acct=account,
        c=context,
    )
    return token


@dataclass
class Caller:
    client: TestClient
    clock: FakeClock
    services: Services

    def call(self, method: str, path: str, cookies: dict[str, str]) -> httpx.Response:
        self.clock.now += 61  # a fresh rate-limit window for every call
        csrf = new_token()
        self.client.cookies.clear()
        for name, value in {**cookies, CSRF_COOKIE: csrf}.items():
            self.client.cookies.set(name, value)
        response: httpx.Response
        if method == "GET":
            response = self.client.get(path)
        else:
            response = self.client.request(method, path, json={}, headers={"X-CSRF-Token": csrf})
        return response

    def connect(self, path: str, cookies: dict[str, str]) -> int:
        """Open a WebSocket: 200 when accepted (one message arrives), else the HTTP status of
        the close code (4401 -> 401, 4403 -> 403)."""
        self.client.cookies.clear()
        for name, value in cookies.items():
            self.client.cookies.set(name, value)
        try:
            with self.client.websocket_connect(path, headers={"origin": WS_ORIGIN}) as ws:
                ws.receive_json()
        except WebSocketDisconnect as closed:
            return WS_CLOSE.get(closed.code, closed.code)
        return ALLOWED

    def as_actor(self, actor: Actor, account: uuid.UUID | None) -> dict[str, str]:
        if actor.user_id is None or actor.context is None:
            return {}
        token = new_session(self.services, actor.user_id, actor.context, account)
        return {PENDING_COOKIE if actor.context == "pending_totp" else SESSION_COOKIE: token}


@pytest.fixture(scope="module")
def caller(services: Services) -> Iterator[Caller]:  # noqa: F811
    clock = FakeClock()
    settings = make_settings(
        DATABASE_URL=services.api_url,
        REDIS_URL=services.redis_url,
        TOTP_KEK=KEK_B64,
        AUTH_HMAC_KEY=new_token(),
        WEB_ORIGINS=WS_ORIGIN,  # S2-07: WebSocket routes need an allowed Origin
    )
    app = create_app(settings, passwords=Passwords(FAST_HASHER), clock=clock, routers=[probe])
    with TestClient(app, base_url="https://testserver", backend_options=BACKEND_OPTIONS) as client:
        yield Caller(client, clock, services)


# The matrix --------------------------------------------------------------------------------------

ROUTES = check_declarations(create_app(make_settings(), checks={}, routers=[probe]))
CASES = [
    (route, declaration, principal, own)
    for route, declaration in sorted(ROUTES.items())
    for principal in Principal
    for own in (True, False)
]


def test_the_matrix_covers_every_route_of_the_app() -> None:
    real = check_declarations(create_app(make_settings(), checks={}))
    assert set(real) <= set(ROUTES)
    assert {r for r in ROUTES if r.split(" ")[1].startswith(PROBE)} == {
        f"GET {PROBE}/{d.value}" for d in Declaration if d is not Declaration.PUBLIC
    }
    # routes x principals x {own, other}; each case is one test_matrix id in the pytest output.
    assert len(CASES) == len(ROUTES) * 6 * 2


def case_id(case: tuple[str, Declaration, Principal, bool]) -> str:
    route, _, principal, own = case
    return f"{route}|{principal.value}|{'own' if own else 'other'}"


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_matrix(
    caller: Caller, world: World, case: tuple[str, Declaration, Principal, bool]
) -> None:
    route, declaration, principal, own = case
    method, path = route.split(" ", 1)
    actor = world.actors[principal]
    account = actor.own_account if own else world.other_account
    expected = expected_status(declaration, principal, own=own)
    if method == "WS":  # S2-07: WebSocket routes are part of the matrix too
        assert caller.connect(path, caller.as_actor(actor, account)) == expected
        return
    response = caller.call(method.split(",")[0], path, caller.as_actor(actor, account))
    # TD-55: refused or allowed, each header once.
    assert response.headers.get_list("x-content-type-options") == ["nosniff"]
    assert response.headers.get_list("cache-control") == ["no-store"]
    if expected == ALLOWED:
        assert response.status_code not in {401, 403}, response.text
        if path.startswith(PROBE):
            check_probe_data(response.json(), declaration, account)
    else:
        assert response.status_code == expected, response.text
        assert response.json()["code"] in RBAC_CODES[expected], response.text


def check_probe_data(body: dict[str, Any], declaration: Declaration, account: object) -> None:
    if declaration in ACCOUNT_DECLARATIONS:
        assert body["halt_accounts"] == [str(account)]  # its own account's row, nothing else
        assert body["ledger"] == LEDGER_DENIED  # TD-08: api_app has no SELECT on the ledger
    elif declaration in PLATFORM_DECLARATIONS:
        assert body["halt_accounts"] == [None]  # the platform row only, no account's
        assert body["audit_accounts"] == []
        assert body["ledger"] == LEDGER_DENIED  # TD-08: no account's ledger, ever


# Failure modes -----------------------------------------------------------------------------------


def account_owner(world: World) -> Actor:
    return world.actors[Principal.ACCOUNT_OWNER]


def test_no_active_account_is_refused(caller: Caller, world: World) -> None:
    cookies = caller.as_actor(account_owner(world), None)
    response = caller.call("GET", f"{PROBE}/account_viewer", cookies)
    assert response.status_code == 403
    assert response.json()["code"] == "no_active_account"


def test_a_removed_membership_is_refused_on_the_next_request(
    caller: Caller,
    world: World,
    services: Services,  # noqa: F811
) -> None:
    user = seed_user(services)
    actor = Actor(Principal.ACCOUNT_OWNER, user.id, "viewer", user.accounts[0])
    cookies = caller.as_actor(actor, actor.own_account)
    assert caller.call("GET", f"{PROBE}/account_owner", cookies).status_code == 200
    owner_execute(
        services,
        "DELETE FROM account_memberships WHERE account_id = :a AND user_id = :v",
        a=actor.own_account,
        v=user.id,
    )
    response = caller.call("GET", f"{PROBE}/account_owner", cookies)
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


def test_account_tx_rechecks_the_membership_inside_its_transaction(
    caller: Caller,
    services: Services,  # noqa: F811
) -> None:
    """Between the RBAC check and the handler's transaction the membership is gone: 403."""
    user = seed_user(services)
    account = user.accounts[0]
    authz = Authz(
        Declaration.ACCOUNT_OWNER,
        user_id=user.id,
        context="viewer",
        active_account_id=account,
        account_role="account_owner",
    )
    owner_execute(
        services,
        "DELETE FROM account_memberships WHERE account_id = :a AND user_id = :v",
        a=account,
        v=user.id,
    )
    engine = caller.client.app.state.auth.engine  # type: ignore[attr-defined]

    async def enter() -> None:
        async with account_tx(engine, authz):
            pass

    with pytest.raises(ApiError) as raised:
        caller.client.portal.call(enter)  # type: ignore[union-attr]
    assert raised.value.status == 403


def test_platform_tx_rechecks_the_platform_role(
    caller: Caller,
    services: Services,  # noqa: F811
) -> None:
    user = seed_user(services, platform_role="admin")
    authz = Authz(Declaration.PLATFORM_ADMIN, user_id=user.id, context="admin")
    owner_execute(services, "UPDATE users SET platform_role = 'none' WHERE id = :v", v=user.id)
    engine = caller.client.app.state.auth.engine  # type: ignore[attr-defined]

    async def enter() -> None:
        async with platform_tx(engine, authz):
            pass

    with pytest.raises(ApiError) as raised:
        caller.client.portal.call(enter)  # type: ignore[union-attr]
    assert raised.value.status == 403


def test_the_transaction_helpers_refuse_the_wrong_declaration(caller: Caller) -> None:
    engine = caller.client.app.state.auth.engine  # type: ignore[attr-defined]
    session_only = Authz(Declaration.SESSION, user_id=uuid.uuid4(), context="viewer")

    async def enter_account() -> None:
        async with account_tx(engine, session_only):
            pass

    async def enter_platform() -> None:
        async with platform_tx(engine, session_only):
            pass

    for enter in (enter_account, enter_platform):
        with pytest.raises(RuntimeError, match="needs an allowed"):
            caller.client.portal.call(enter)  # type: ignore[union-attr]


def test_a_demoted_platform_owner_is_refused_on_the_next_request(
    caller: Caller,
    services: Services,  # noqa: F811
) -> None:
    user = seed_user(services, platform_role="owner")
    actor = Actor(Principal.PLATFORM_OWNER, user.id, "admin", None)
    cookies = caller.as_actor(actor, None)
    assert caller.call("GET", f"{PROBE}/platform_owner", cookies).status_code == 200
    owner_execute(services, "UPDATE users SET platform_role = 'admin' WHERE id = :v", v=user.id)
    assert caller.call("GET", f"{PROBE}/platform_owner", cookies).status_code == 403
    assert caller.call("GET", f"{PROBE}/platform_admin", cookies).status_code == 200


def test_a_disabled_user_is_not_signed_in(
    caller: Caller,
    services: Services,  # noqa: F811
) -> None:
    user = seed_user(services)
    actor = Actor(Principal.ACCOUNT_OWNER, user.id, "viewer", user.accounts[0])
    cookies = caller.as_actor(actor, actor.own_account)
    owner_execute(services, "UPDATE users SET disabled_at = now() WHERE id = :v", v=user.id)
    response = caller.call("GET", f"{PROBE}/account_owner", cookies)
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE sessions SET revoked_at = now() WHERE id_hash = :h",
        "UPDATE sessions SET expires_at = now() - interval '1 second' WHERE id_hash = :h",
    ],
)
def test_a_revoked_or_expired_session_is_not_signed_in(
    caller: Caller,
    world: World,
    services: Services,  # noqa: F811
    change: str,
) -> None:
    actor = account_owner(world)
    cookies = caller.as_actor(actor, actor.own_account)
    owner_execute(services, change, h=token_hash(cookies[SESSION_COOKIE]))
    assert caller.call("GET", f"{PROBE}/session", cookies).status_code == 401


def test_an_unknown_token_is_not_signed_in(caller: Caller) -> None:
    response = caller.call("GET", f"{PROBE}/session", {SESSION_COOKIE: new_token()})
    assert response.status_code == 401
