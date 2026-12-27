"""One error model, request IDs and the access log.

Every error body is ``{"code": str, "message": str, "request_id": str}``. Internal details go to
the (redacted) log, never into a response. Every response carries ``X-Request-ID``,
``X-Content-Type-Options: nosniff`` and, unless the route sets its own caching rule,
``Cache-Control: no-store`` (TD-55).
"""

from __future__ import annotations

import re
import time
import uuid
from http import HTTPStatus
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from tradeapi.auth.pii import PiiError
from tradeapi.logging import get_logger

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_HEADER_BYTES = REQUEST_ID_HEADER.lower().encode("ascii")
_NOSNIFF = (b"x-content-type-options", b"nosniff")
_NO_STORE = (b"cache-control", b"no-store")
_SET_HERE = frozenset({_REQUEST_ID_HEADER_BYTES, _NOSNIFF[0]})
VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{1,64}")
UNMATCHED_ROUTE = "<unmatched>"

_CODES: dict[int, str] = {
    HTTPStatus.BAD_REQUEST: "bad_request",
    HTTPStatus.UNAUTHORIZED: "unauthorized",
    HTTPStatus.FORBIDDEN: "forbidden",
    HTTPStatus.NOT_FOUND: "not_found",
    HTTPStatus.METHOD_NOT_ALLOWED: "method_not_allowed",
    HTTPStatus.UNPROCESSABLE_ENTITY: "validation_error",
    HTTPStatus.TOO_MANY_REQUESTS: "rate_limited",
    HTTPStatus.SERVICE_UNAVAILABLE: "service_unavailable",
}

log = get_logger("tradeapi.request")


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str


class ApiError(Exception):
    """An expected error with a fixed code and message (never caller data or internal detail)."""

    def __init__(
        self, status: int, code: str, message: str, *, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.headers = dict(headers or {})  # fixed headers only, e.g. Retry-After


def new_request_id() -> str:
    """A random UUID in groups of 8: no run of digits long enough for a card number (TD-61)."""
    value = uuid.uuid4().hex
    return "-".join(value[i : i + 8] for i in range(0, 32, 8))


def accept_request_id(supplied: str | None) -> str:
    """Use the caller's request ID only if it is 1-64 characters of ``[A-Za-z0-9-]``."""
    if supplied is not None and VALID_REQUEST_ID.fullmatch(supplied):
        return supplied
    return new_request_id()


def request_id_of(request: Request) -> str:
    rid = request.scope.get("state", {}).get("request_id")
    return rid if isinstance(rid, str) else accept_request_id(None)


def error_response(status: int, code: str, message: str, request_id: str) -> JSONResponse:
    body = ErrorBody(code=code, message=message, request_id=request_id)
    return JSONResponse(
        status_code=status,
        content=body.model_dump(),
        headers={REQUEST_ID_HEADER: request_id},
    )


def _phrase(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Error"


async def _http_exception(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):  # registered for this type only
        raise exc
    code = _CODES.get(exc.status_code, "http_error")
    # Framework errors carry a fixed detail; anything else falls back to the status phrase.
    message = exc.detail if isinstance(exc.detail, str) else _phrase(exc.status_code)
    return error_response(exc.status_code, code, message, request_id_of(request))


async def _validation_exception(request: Request, exc: Exception) -> JSONResponse:
    # The input is not echoed back: it could contain anything the caller sent.
    return error_response(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "validation_error",
        "Request validation failed",
        request_id_of(request),
    )


async def _api_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ApiError):  # registered for this type only
        raise exc
    response = error_response(exc.status, exc.code, exc.message, request_id_of(request))
    response.headers.update(exc.headers)
    return response


async def _pii_error(request: Request, exc: Exception) -> JSONResponse:
    """TD-07: a data key or personal field exists but does not open (wrong KEK, tampered row).
    Fail closed: a fixed 503, an integrity log line without any value, no data returned."""
    log.error("pii_integrity_error", error_type=type(exc).__name__)
    return error_response(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "data_unavailable",
        "Personal data is unavailable",
        request_id_of(request),
    )


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_exception)
    app.add_exception_handler(RequestValidationError, _validation_exception)
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(PiiError, _pii_error)


class RequestContextMiddleware:
    """Outermost middleware: request ID, default headers, access log and last-resort 500 handler.

    Starlette's own server-error handler runs outside user middleware, so its response would lack
    the request ID. Catching here keeps the contract for every response.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied = _header(scope, _REQUEST_ID_HEADER_BYTES)
        request_id = accept_request_id(supplied)
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status: dict[str, Any] = {"code": None}

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                headers = [
                    (k, v) for k, v in message.get("headers", []) if k.lower() not in _SET_HERE
                ]
                if not any(k.lower() == _NO_STORE[0] for k, _ in headers):
                    headers.append(_NO_STORE)
                headers.append(_NOSNIFF)
                headers.append((_REQUEST_ID_HEADER_BYTES, request_id.encode("ascii")))
                message["headers"] = headers
            await send(message)

        with structlog.contextvars.bound_contextvars(request_id=request_id):
            try:
                await self.app(scope, receive, send_with_id)
            except Exception:
                log.exception("unhandled_exception", route=_route(scope))
                if status["code"] is not None:
                    raise  # the response has started; nothing safe can be sent any more
                response = error_response(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    "internal_error",
                    "Internal server error",
                    request_id,
                )
                await response(scope, receive, send_with_id)
            finally:
                log.info(
                    "request",
                    method=scope.get("method"),
                    route=_route(scope),
                    status=status["code"],
                    latency_ms=round((time.perf_counter() - started) * 1000, 3),
                )


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", []):
        if key.lower() == name:
            try:
                return str(value.decode("ascii"))
            except UnicodeDecodeError:
                return None
    return None


def _route(scope: Scope) -> str:
    """The matched route template (never the raw path, which may carry caller data)."""
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else UNMATCHED_ROUTE
