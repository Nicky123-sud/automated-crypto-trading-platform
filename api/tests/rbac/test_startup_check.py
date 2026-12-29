"""Deny by default: every route carries exactly one RBAC declaration (S2-04)."""

from __future__ import annotations

from typing import Annotated

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from starlette.applications import Starlette

from tradeapi.app import create_app
from tradeapi.rbac import Authz, Declaration, DeclarationError, check_declarations, requires

from ..conftest import make_settings

EXPECTED_ROUTES = {
    "GET /api/v1/health": Declaration.PUBLIC,
    "GET /api/v1/ready": Declaration.PUBLIC,
    "GET /api/v1/auth/csrf": Declaration.PUBLIC,
    "POST /api/v1/auth/login": Declaration.PUBLIC,
    "POST /api/v1/auth/totp": Declaration.PENDING,
    "POST /api/v1/auth/account": Declaration.SESSION,
    "POST /api/v1/auth/context": Declaration.SESSION,
    "POST /api/v1/auth/password": Declaration.SESSION,  # TD-31: the caller's own password
    "POST /api/v1/auth/logout": Declaration.PUBLIC,
    "GET /api/v1/auth/session": Declaration.SESSION,  # TD-10
    "GET /api/v1/auth/notices": Declaration.SESSION,  # A82: the caller's own only
    "POST /api/v1/auth/notices/seen": Declaration.SESSION,
    "GET /api/v1/auth/sessions": Declaration.SESSION,  # TD-32: the caller's own sessions
    "DELETE /api/v1/auth/sessions/{session_id}": Declaration.SESSION,
    # S2-05: hardware keys and step-up (owner/ping: local and test only)
    "POST /api/v1/webauthn/register/options": Declaration.SESSION,
    "POST /api/v1/webauthn/register/verify": Declaration.SESSION,
    "GET /api/v1/webauthn/credentials": Declaration.SESSION,
    "POST /api/v1/webauthn/credentials/{credential_id}/revoke": Declaration.SESSION,
    "POST /api/v1/owner/challenge": Declaration.SESSION,
    "POST /api/v1/owner/ping": Declaration.SESSION,
    # S2-13a: invitations and user administration
    "POST /api/v1/auth/accept-invitation": Declaration.PUBLIC,
    "POST /api/v1/platform/invitations": Declaration.PLATFORM_OWNER,
    "GET /api/v1/auth/options": Declaration.PUBLIC,  # S6-18: is a reset by email switched on
    "POST /api/v1/auth/forgot-password": Declaration.PUBLIC,  # S6-18: the same answer for all
    "POST /api/v1/auth/reset-password": Declaration.PUBLIC,  # TD-54: the link is checked
    "POST /api/v1/platform/users/{user_id}/password-reset": Declaration.PLATFORM_OWNER,
    "POST /api/v1/platform/users/{user_id}/authenticator-reset": Declaration.PLATFORM_OWNER,
    # TD-70: the link, the password and the security key are checked in the route
    "POST /api/v1/auth/authenticator-reset/start": Declaration.PUBLIC,
    "POST /api/v1/auth/authenticator-reset/confirm": Declaration.PUBLIC,
    "GET /api/v1/platform/users": Declaration.PLATFORM_OWNER,
    "PATCH /api/v1/platform/users/{user_id}": Declaration.PLATFORM_OWNER,
    "GET /api/v1/platform/invitations": Declaration.PLATFORM_OWNER,  # S2-25
    "POST /api/v1/platform/invitations/{invitation_id}/withdraw": Declaration.PLATFORM_OWNER,
    "GET /api/v1/platform/machine-alerts": Declaration.PLATFORM_OWNER,  # S2-26
    "POST /api/v1/platform/machine-alerts/{kind}/acknowledge": Declaration.PLATFORM_OWNER,
    "GET /api/v1/platform/accounts": Declaration.PLATFORM_OWNER,  # S2-24
    "PATCH /api/v1/platform/accounts/{account_id}": Declaration.PLATFORM_OWNER,
    "POST /api/v1/accounts/{account_id}/viewers": Declaration.ACCOUNT_OWNER,
    "GET /api/v1/accounts/{account_id}/viewers": Declaration.ACCOUNT_OWNER,  # TD-68
    "POST /api/v1/admin/users/{user_id}/erase": Declaration.PLATFORM_OWNER,  # TD-07
    # S2-14a: testnet exchange keys
    "GET /api/v1/accounts/{account_id}/exchange-key": Declaration.ACCOUNT_OWNER,
    "PUT /api/v1/accounts/{account_id}/exchange-key": Declaration.ACCOUNT_OWNER,
    "DELETE /api/v1/accounts/{account_id}/exchange-key": Declaration.ACCOUNT_OWNER,
    "GET /api/v1/accounts/{account_id}/orders": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/accounts/{account_id}/signals": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/accounts/{account_id}/alerts": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/accounts/{account_id}/alerts/history": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/accounts/{account_id}/alerts/count": Declaration.ACCOUNT_VIEWER,
    "POST /api/v1/accounts/{account_id}/alerts/{alert_id}/acknowledge": Declaration.ACCOUNT_OWNER,
    "GET /api/v1/accounts/{account_id}/fills": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/accounts/{account_id}/risk": Declaration.ACCOUNT_VIEWER,
    "POST /api/v1/accounts/{account_id}/risk-limits": Declaration.ACCOUNT_OWNER,  # TD-67
    "POST /api/v1/accounts/{account_id}/risk-limits/{change_id}/cancel": Declaration.ACCOUNT_OWNER,
    "GET /api/v1/accounts/{account_id}/capital": Declaration.ACCOUNT_VIEWER,  # S4-13 Part C
    "GET /api/v1/accounts/{account_id}/capital/postings": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/accounts/{account_id}/positions": Declaration.ACCOUNT_VIEWER,
    # S2-21: the account's own audit events, and the platform's for the platform owner only
    "GET /api/v1/accounts/{account_id}/activity": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/platform/activity": Declaration.PLATFORM_OWNER,
    # S4-06 Part A: the permission gate's latest reasons, the active account only
    "GET /api/v1/not-trading-because": Declaration.ACCOUNT_VIEWER,
    # S3-09a: strategy configurations
    "GET /api/v1/strategies": Declaration.ACCOUNT_VIEWER,
    "POST /api/v1/strategies/{strategy}/configs": Declaration.ACCOUNT_OWNER,
    "POST /api/v1/configs/{config_id}/approve": Declaration.ACCOUNT_OWNER,
    "POST /api/v1/configs/{config_id}/cancel": Declaration.ACCOUNT_OWNER,
    "POST /api/v1/configs/{config_id}/withdraw": Declaration.ACCOUNT_OWNER,
    # S4-07a: the persistent halt
    "POST /api/v1/halt/stop": Declaration.ACCOUNT_OWNER,
    "POST /api/v1/halt/platform/stop": Declaration.PLATFORM_OWNER,
    "POST /api/v1/halt/clear": Declaration.PLATFORM_OWNER,
    "GET /api/v1/halt/all": Declaration.PLATFORM_OWNER,  # TD-64
    # S4-03: starting capital and the floor ratchet
    "POST /api/v1/capital/starting": Declaration.PLATFORM_OWNER,
    "POST /api/v1/capital/ratchet": Declaration.PLATFORM_OWNER,
    # S4-13 Part A: sweep instructions and the account owner's confirmation
    "GET /api/v1/capital/sweeps": Declaration.ACCOUNT_VIEWER,
    "POST /api/v1/capital/sweeps/confirm": Declaration.ACCOUNT_OWNER,
    # S3-11 Part A: research-run metadata, read only
    "GET /api/v1/backtests": Declaration.PLATFORM_ADMIN,
    "GET /api/v1/backtests/{run_id}": Declaration.PLATFORM_ADMIN,
    "WS /api/v1/ws/prices": Declaration.SESSION,  # S2-07
    # S2-08: read endpoints
    "GET /api/v1/candles": Declaration.SESSION,
    "GET /api/v1/prices": Declaration.SESSION,
    "GET /api/v1/halt": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/portfolio": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/metrics": Declaration.ACCOUNT_VIEWER,
    # S2-17: component health and the bot's state, read only
    "GET /api/v1/system/health": Declaration.SESSION,
    "GET /api/v1/system/market-data": Declaration.SESSION,  # TD-66: public data
    "GET /api/v1/bot": Declaration.ACCOUNT_VIEWER,
    "GET /api/v1/environment": Declaration.SESSION,
}


def app_with(*routers: APIRouter, **settings: object) -> FastAPI:
    return create_app(make_settings(**settings), checks={}, routers=routers)


async def handler() -> dict[str, bool]:
    return {"ok": True}


def test_every_real_route_has_its_declaration() -> None:
    assert check_declarations(app_with()) == EXPECTED_ROUTES


def test_an_undeclared_route_stops_app_creation() -> None:
    router = APIRouter()
    router.add_api_route("/api/v1/forgotten", handler)
    with pytest.raises(DeclarationError, match=r"GET /api/v1/forgotten .*\['none'\]"):
        app_with(router)


def test_two_different_declarations_stop_app_creation() -> None:
    router = APIRouter()
    router.add_api_route(
        "/api/v1/both",
        handler,
        dependencies=[requires(Declaration.PUBLIC), requires(Declaration.PLATFORM_OWNER)],
    )
    with pytest.raises(DeclarationError, match="platform_owner"):
        app_with(router)


def test_the_same_declaration_twice_is_one_declaration() -> None:
    router = APIRouter()
    declared = requires(Declaration.SESSION)
    router.add_api_route("/api/v1/twice", handler, dependencies=[declared, declared])
    assert check_declarations(app_with(router))["GET /api/v1/twice"] is Declaration.SESSION


def test_a_parameter_declaration_counts() -> None:
    router = APIRouter()

    @router.get("/api/v1/param")
    async def param(authz: Annotated[Authz, requires(Declaration.ACCOUNT_OWNER)]) -> str:
        return str(authz.declaration)

    assert check_declarations(app_with(router))["GET /api/v1/param"] is Declaration.ACCOUNT_OWNER


def test_a_router_level_declaration_counts() -> None:
    router = APIRouter(prefix="/api/v1/admin", dependencies=[requires(Declaration.PLATFORM_ADMIN)])
    router.add_api_route("/x", handler)
    assert check_declarations(app_with(router))["GET /api/v1/admin/x"] is Declaration.PLATFORM_ADMIN


def test_a_nested_router_route_without_a_declaration_is_found() -> None:
    inner = APIRouter()
    inner.add_api_route("/hidden", handler)
    outer = APIRouter(prefix="/api/v1/outer")
    outer.include_router(inner)
    with pytest.raises(DeclarationError, match="/api/v1/outer/hidden"):
        app_with(outer)


def test_a_mount_cannot_carry_a_declaration() -> None:
    app = app_with()
    app.mount("/static", Starlette())
    with pytest.raises(DeclarationError, match="/static"):
        check_declarations(app)


def test_a_route_added_after_creation_stops_start_up() -> None:
    app = app_with()
    app.add_api_route("/late", handler)
    with pytest.raises(DeclarationError, match="/late"), TestClient(app):
        pass


def test_docs_routes_are_the_only_exception_and_only_when_enabled() -> None:
    local = app_with(env="local")
    assert check_declarations(local) == EXPECTED_ROUTES  # docs routes present but exempt
    paths = {getattr(r, "path", "") for r in local.routes}
    assert "/api/openapi.json" in paths
    production = app_with()
    assert "/api/openapi.json" not in {getattr(r, "path", "") for r in production.routes}


def test_without_the_auth_service_a_signed_in_route_fails_closed() -> None:
    router = APIRouter()
    router.add_api_route(
        "/api/v1/needs-session", handler, dependencies=[requires(Declaration.SESSION)]
    )
    app = app_with(router)  # injected checks and no resources: no auth service
    with TestClient(app, base_url="https://testserver") as client:
        client.cookies.set("__Host-session", "token-that-is-never-looked-up")
        response = client.get("/api/v1/needs-session")
        assert response.status_code == 503
        assert response.json()["code"] == "service_unavailable"
        # No cookie: refused before the service is needed.
        client.cookies.clear()
        assert client.get("/api/v1/needs-session").status_code == 401
