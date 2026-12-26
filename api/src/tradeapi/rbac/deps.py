"""The ``requires`` dependency and the start-up check that every route declares one (S2-04).

``requires(declaration)`` returns a FastAPI dependency. Use it once per route, either in the
decorator's ``dependencies=[...]`` or as a parameter (``authz: Annotated[Authz, requires(...)]``).
It runs after the router's rate limit and the CSRF check, so a refused request never reaches the
database. It reads the session from its ``__Host-`` cookie, re-reads the user and the membership on
every request, and stores the result on ``request.state.authz``.

:func:`check_declarations` runs when the app is created and again at start-up: a route with no
declaration, or with two different ones, stops the app (deny by default).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator, Sequence
from http import HTTPStatus
from typing import Any, Final

from fastapi import Depends, FastAPI, WebSocketException
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, APIWebSocketRoute, iter_route_contexts
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.requests import HTTPConnection

from tradeapi.auth import sessions as store
from tradeapi.auth.cookies import PENDING_COOKIE, SESSION_COOKIE
from tradeapi.errors import ApiError
from tradeapi.rbac.roles import (
    ACCOUNT_DECLARATIONS,
    NOT_SIGNED_IN,
    Authz,
    Declaration,
    decide,
)

__all__ = ["DeclarationError", "check_declarations", "declarations_of", "engine_of", "requires"]

MARKER: Final = "__rbac_declaration__"
BACKGROUND_HEADER: Final = "X-Background"
WS_UNAUTHORIZED: Final = 4401
WS_FORBIDDEN: Final = 4403
UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "service_unavailable", "Authentication is unavailable"
)


class DeclarationError(RuntimeError):
    """A route without exactly one RBAC declaration (raised at app creation and start-up)."""


def is_background(request: HTTPConnection) -> bool:
    """True for a request the page sent by itself (TD-32): it does not keep the session alive.

    The dashboard refreshes every few seconds, so without this an unattended page would never be
    idle. A caller that leaves the header out only extends their own session, as any use does. A
    WebSocket is always background: a browser cannot send the header, and pages reconnect alone."""
    return request.scope["type"] == "websocket" or BACKGROUND_HEADER in request.headers


def engine_of(request: HTTPConnection) -> AsyncEngine:
    """The database engine of the app's auth service, or 503 (no service: fail closed)."""
    engine = getattr(getattr(request.app.state, "auth", None), "engine", None)
    if not isinstance(engine, AsyncEngine):
        raise UNAVAILABLE
    return engine


async def _authorize(request: HTTPConnection, declaration: Declaration) -> Authz:
    """Refuse or describe the caller. A database failure is 503 (fail closed, TD-10), not 500."""
    if declaration is Declaration.PUBLIC:
        return Authz(declaration)
    try:
        return await _authorize_signed_in(request, declaration)
    except (SQLAlchemyError, OSError):
        raise UNAVAILABLE from None


async def _authorize_signed_in(request: HTTPConnection, declaration: Declaration) -> Authz:
    pending = declaration is Declaration.PENDING
    token = request.cookies.get(PENDING_COOKIE if pending else SESSION_COOKIE)
    if not token:
        raise NOT_SIGNED_IN
    async with engine_of(request).begin() as conn:
        limits: store.SessionLimits = request.app.state.auth.limits
        contexts: tuple[store.Context, ...] = ("pending_totp",) if pending else store.SIGNED_IN
        session = await store.find_session(conn, token, limits, contexts)
        user = await store.user_by_id(conn, session.user_id) if session else None
        if session is None or user is None or user.disabled:
            raise NOT_SIGNED_IN
        if not pending and not is_background(request):
            await store.touch_session(conn, token)
        account_role = None
        if declaration in ACCOUNT_DECLARATIONS and session.active_account_id is not None:
            roles = await store.member_roles(conn, user.id)
            account_role = roles.get(session.active_account_id)
    error = decide(
        declaration,
        context=str(session.role_context),
        platform_role=user.platform_role,
        active_account_id=session.active_account_id,
        account_role=account_role,
    )
    if error is not None:
        raise error
    return Authz(
        declaration,
        user_id=user.id,
        context=str(session.role_context),
        platform_role=user.platform_role,
        active_account_id=session.active_account_id,
        account_role=account_role,
    )


def _dependency(declaration: Declaration) -> Callable[[HTTPConnection], Awaitable[Authz]]:
    async def dependency(request: HTTPConnection) -> Authz:
        try:
            authz = await _authorize(request, declaration)
        except ApiError as refused:
            if request.scope["type"] != "websocket":
                raise
            # A WebSocket cannot carry the JSON error body: close before accepting, with
            # 4401 (not signed in) or 4403 (refused), never an open socket (S2-07).
            code = WS_UNAUTHORIZED if refused.status == HTTPStatus.UNAUTHORIZED else WS_FORBIDDEN
            raise WebSocketException(code=code, reason=refused.code) from None
        request.state.authz = authz
        return authz

    dependency.__name__ = f"requires_{declaration.value}"
    setattr(dependency, MARKER, declaration)
    return dependency


# One dependency object per declaration, so FastAPI's per-request cache runs each at most once.
_DEPENDENCIES: Final = {declaration: _dependency(declaration) for declaration in Declaration}


def requires(declaration: Declaration) -> Any:
    """The FastAPI ``Depends`` for ``declaration``."""
    return Depends(_DEPENDENCIES[declaration])


def _walk(dependant: Dependant) -> Iterator[Callable[..., Any]]:
    for sub in dependant.dependencies:
        if sub.call is not None:
            yield sub.call
        yield from _walk(sub)


def _calls(
    route: APIRoute | APIWebSocketRoute, effective: Sequence[Any]
) -> Iterator[Callable[..., Any]]:
    """Every dependency callable of a route: the effective list (router and route ``dependencies``,
    as included) and the route's own dependency tree (decorator and parameter dependencies)."""
    for depends in effective:
        call = getattr(depends, "dependency", None)
        if call is not None:
            yield call
    yield from _walk(route.dependant)


def declarations_of(
    route: APIRoute | APIWebSocketRoute, effective: Sequence[Any] = ()
) -> frozenset[Declaration]:
    return frozenset(
        getattr(call, MARKER) for call in _calls(route, effective) if hasattr(call, MARKER)
    )


def _docs_paths(app: FastAPI) -> frozenset[str]:
    paths = {app.openapi_url, app.docs_url, app.redoc_url}
    if app.docs_url and app.swagger_ui_oauth2_redirect_url:
        paths.add(app.swagger_ui_oauth2_redirect_url)
    return frozenset(p for p in paths if p)


def check_declarations(app: FastAPI) -> dict[str, Declaration]:
    """Every route's declaration, keyed by ``"METHODS path"``; raises if any route lacks one.

    Routes are listed with FastAPI's ``iter_route_contexts``, which expands included routers.
    FastAPI's own documentation routes (enabled outside production only) are the one exception;
    WebSocket routes (``APIWebSocketRoute``, keyed ``"WS path"``) carry declarations like HTTP
    routes; a refused WebSocket is closed before it is accepted (4401 or 4403). Any other route
    (a mount, a plain Starlette route) is refused, because it cannot carry a declaration.
    """
    found: dict[str, Declaration] = {}
    docs = _docs_paths(app)
    for context in iter_route_contexts(app.routes):
        route = context.original_route
        path = str(context.path or getattr(route, "path", repr(route)))
        if not isinstance(route, APIRoute | APIWebSocketRoute):
            if path in docs:
                continue
            raise DeclarationError(f"route {path} cannot carry an RBAC declaration")
        declared = declarations_of(route, getattr(context, "dependencies", None) or ())
        if isinstance(route, APIWebSocketRoute):
            key = f"WS {path}"
        else:
            key = f"{','.join(sorted(context.methods or ()))} {path}"
        if len(declared) != 1:
            names = sorted(d.value for d in declared) or ["none"]
            raise DeclarationError(
                f"route {key} must declare exactly one RBAC declaration, found {names}"
            )
        found[key] = next(iter(declared))
    return found
