"""TD-10 without services: the response contract, the router it is mounted on, fail-closed 503.

The behaviour against a real database (accounts, contexts, cross-user isolation) is in
``api/tests/auth/test_current_session.py``.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from sqlalchemy.exc import OperationalError

from tradeapi.app import create_app
from tradeapi.auth.routes import AccountOut, CurrentSessionOut, rate_limit, session_router
from tradeapi.errors import ApiError
from tradeapi.rbac import Declaration, check_declarations
from tradeapi.rbac import deps as rbac_deps

from .conftest import make_settings

ROUTE = "/api/v1/auth/session"


def test_the_response_has_exactly_the_contract_fields() -> None:
    assert set(CurrentSessionOut.model_fields) == {
        "context",
        "active_account_id",
        "accounts",
        "admin_view_available",  # TD-41: about the caller only
        "authenticator_changed_at",  # TD-70: about the caller only
        "authenticator_change_is_new",
        "password_leaked",
        "expires_at",
        "as_of",
    }
    assert set(AccountOut.model_fields) == {"account_id", "display_name", "role"}
    assert CurrentSessionOut.model_config.get("extra") == "forbid"


def test_the_route_is_declared_session() -> None:
    routes = check_declarations(create_app(make_settings(), checks={}))
    assert routes[f"GET {ROUTE}"] is Declaration.SESSION


def effective_calls(app: Any, path: str, method: str) -> list[Any]:
    """Every dependency of one route as mounted (router-level ones included), via FastAPI's
    ``iter_route_contexts`` exactly as ``check_declarations`` walks them."""
    for context in iter_route_contexts(app.routes):
        route = context.original_route
        methods = context.methods or set()
        if isinstance(route, APIRoute) and context.path == path and method in methods:
            return list(rbac_deps._calls(route, getattr(context, "dependencies", None) or ()))
    raise AssertionError(f"{method} {path} not mounted")


def test_the_route_is_not_under_the_login_rate_limit() -> None:
    app = create_app(make_settings(), checks={})
    assert rate_limit not in effective_calls(app, ROUTE, "GET")
    assert rate_limit in effective_calls(app, "/api/v1/auth/csrf", "GET")  # positive control
    assert session_router.dependencies == []


def test_the_openapi_contract_lists_the_route() -> None:
    schema = create_app(make_settings(), checks={}).openapi()
    get = schema["paths"][ROUTE]["get"]
    ref = get["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    assert ref.endswith("/CurrentSessionOut")


class _DeadEngine:
    def begin(self) -> Any:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


@pytest.mark.parametrize("declaration", [Declaration.SESSION, Declaration.ACCOUNT_VIEWER])
def test_a_database_failure_while_authorising_is_503(
    monkeypatch: pytest.MonkeyPatch, declaration: Declaration
) -> None:
    monkeypatch.setattr(rbac_deps, "engine_of", lambda request: _DeadEngine())
    request = SimpleNamespace(cookies={"__Host-session": "x"}, scope={"type": "http"})
    with pytest.raises(ApiError) as raised:
        asyncio.run(rbac_deps._authorize(request, declaration))  # type: ignore[arg-type]
    assert raised.value.status == 503
    assert raised.value.code == "service_unavailable"


def test_public_routes_never_touch_the_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rbac_deps, "engine_of", lambda request: _DeadEngine())
    authz = asyncio.run(rbac_deps._authorize(SimpleNamespace(), Declaration.PUBLIC))  # type: ignore[arg-type]
    assert authz.declaration is Declaration.PUBLIC
