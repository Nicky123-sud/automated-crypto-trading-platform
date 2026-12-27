"""Error model, request IDs, the access log and the acceptance criteria on leaks."""

from __future__ import annotations

import asyncio
import re
import uuid
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Message, Receive, Scope, Send

from tradeapi.errors import (
    REQUEST_ID_HEADER,
    UNMATCHED_ROUTE,
    RequestContextMiddleware,
    _http_exception,
    _phrase,
    accept_request_id,
    new_request_id,
    request_id_of,
)
from tradeapi.rbac import Declaration, requires

from .conftest import AppFactory, LogCapture

TOKEN = "abc" + "Q7w" * 10
ERROR_KEYS = {"code", "message", "request_id"}
GENERATED_ID = r"[0-9a-f]{8}(?:-[0-9a-f]{8}){3}"


def _routes(app: FastAPI) -> None:
    async def boom() -> None:
        raise RuntimeError("database password is postgresql+psycopg://u:boom-pw@db/x")

    async def needs_int(n: int) -> dict[str, int]:
        return {"n": n}

    async def teapot() -> None:
        raise HTTPException(status_code=418, detail={"internal": "structure"})

    public = [requires(Declaration.PUBLIC)]  # S2-04: every route declares one
    app.add_api_route("/boom", boom, dependencies=public)
    app.add_api_route("/int", needs_int, dependencies=public)
    app.add_api_route("/teapot", teapot, dependencies=public)


def test_unhandled_exception_returns_internal_error_without_traceback(
    client_for: AppFactory, logs: LogCapture
) -> None:
    client = client_for(extra=_routes)
    response = client.get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert set(body) == ERROR_KEYS
    assert body["code"] == "internal_error"
    assert body["message"] == "Internal server error"
    assert body["request_id"] == response.headers[REQUEST_ID_HEADER]
    assert "Traceback" not in response.text
    assert "RuntimeError" not in response.text
    assert "boom-pw" not in response.text
    # The traceback is in the log, scrubbed, and tied to the same request ID.
    failure = next(r for r in logs.records() if r["event"] == "unhandled_exception")
    assert "Traceback" in failure["exception"]
    assert failure["request_id"] == body["request_id"]
    assert failure["route"] == "/boom"
    assert "boom-pw" not in logs.text


@pytest.mark.parametrize(
    ("path", "status"), [("/api/v1/health", 200), ("/missing", 404), ("/int", 422), ("/boom", 500)]
)
def test_every_answer_is_nosniff_and_not_stored(
    client_for: AppFactory, path: str, status: int
) -> None:
    response = client_for(extra=_routes).get(path)
    assert response.status_code == status
    assert response.headers.get_list("x-content-type-options") == ["nosniff"]
    assert response.headers.get_list("cache-control") == ["no-store"]


def test_a_route_keeps_its_own_caching_rule(client_for: AppFactory) -> None:
    async def cached() -> JSONResponse:
        headers = {"Cache-Control": "private, max-age=60", "X-Content-Type-Options": "nosniff"}
        return JSONResponse({}, headers=headers)

    def routes(app: FastAPI) -> None:
        app.add_api_route("/cached", cached, dependencies=[requires(Declaration.PUBLIC)])

    response = client_for(extra=routes).get("/cached")
    assert response.headers.get_list("cache-control") == ["private, max-age=60"]
    assert response.headers.get_list("x-content-type-options") == ["nosniff"]


def test_authorization_header_never_reaches_the_log(
    client_for: AppFactory, logs: LogCapture
) -> None:
    client = client_for(extra=_routes)
    auth = {"Authorization": f"Bearer {TOKEN}", "Cookie": f"session={TOKEN}"}
    assert client.get("/api/v1/health", headers=auth).status_code == 200
    assert client.get("/boom", headers=auth).status_code == 500
    assert client.get("/missing", headers=auth).status_code == 404
    assert logs.records(), "requests must produce log lines"
    assert TOKEN not in logs.text


def test_access_log_line_has_required_fields(client_for: AppFactory, logs: LogCapture) -> None:
    client = client_for()
    response = client.get("/api/v1/health", headers={REQUEST_ID_HEADER: "abc-123"})
    line = next(r for r in logs.records() if r["event"] == "request")
    assert line["request_id"] == "abc-123" == response.headers[REQUEST_ID_HEADER]
    assert line["route"] == "/api/v1/health"
    assert line["status"] == 200
    assert line["method"] == "GET"
    assert isinstance(line["latency_ms"], float)


def test_unmatched_route_logs_template_not_path(client_for: AppFactory, logs: LogCapture) -> None:
    client = client_for()
    client.get(f"/no/such/{TOKEN}")
    line = next(r for r in logs.records() if r["event"] == "request")
    assert line["route"] == UNMATCHED_ROUTE
    assert TOKEN not in logs.server_text  # the raw path is never logged by the API


@pytest.mark.parametrize(
    ("path", "method", "status", "code"),
    [
        ("/missing", "GET", 404, "not_found"),
        ("/api/v1/health", "POST", 405, "method_not_allowed"),
        ("/int?n=not-a-number", "GET", 422, "validation_error"),
        ("/teapot", "GET", 418, "http_error"),
    ],
)
def test_framework_errors_use_the_error_model(
    client_for: AppFactory, path: str, method: str, status: int, code: str
) -> None:
    client = client_for(extra=_routes)
    response = client.request(method, path)
    assert response.status_code == status
    body = response.json()
    assert set(body) == ERROR_KEYS
    assert body["code"] == code
    assert body["request_id"] == response.headers[REQUEST_ID_HEADER]
    assert "not-a-number" not in response.text  # input is never echoed
    assert "structure" not in response.text  # non-string detail is never returned


def test_a_generated_id_never_holds_a_run_of_digits_like_a_card_number(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TD-61: the shortest card number a scan knows has 12 digits. The worst UUID is all digits."""
    worst = uuid.UUID(hex="1234567890124567" * 2)
    monkeypatch.setattr("tradeapi.errors.uuid.uuid4", lambda: worst)
    generated = new_request_id()
    assert max(len(run) for run in re.findall(r"[0-9]+", generated)) == 8
    assert generated.replace("-", "") == worst.hex  # every random bit is kept
    assert accept_request_id(generated) == generated  # another service may pass it on


def test_generated_request_id_on_every_response(client_for: AppFactory) -> None:
    client = client_for()
    first = client.get("/api/v1/health").headers[REQUEST_ID_HEADER]
    second = client.get("/api/v1/health").headers[REQUEST_ID_HEADER]
    assert re.fullmatch(GENERATED_ID, first)
    assert first != second


@pytest.mark.parametrize(
    "supplied",
    ["a" * 65, "has space", "semi;colon", "", "under_score"],
)
def test_invalid_supplied_request_id_is_replaced(client_for: AppFactory, supplied: str) -> None:
    client = client_for()
    response = client.get("/api/v1/health", headers={REQUEST_ID_HEADER: supplied})
    returned = response.headers[REQUEST_ID_HEADER]
    assert returned != supplied
    assert re.fullmatch(GENERATED_ID, returned)


@pytest.mark.parametrize("supplied", ["a" * 64, "A-b-9", "1"])
def test_valid_supplied_request_id_is_kept(client_for: AppFactory, supplied: str) -> None:
    client = client_for()
    response = client.get("/api/v1/health", headers={REQUEST_ID_HEADER: supplied})
    assert response.headers[REQUEST_ID_HEADER] == supplied
    assert len(response.headers.get_list(REQUEST_ID_HEADER)) == 1


def test_accept_request_id_rules() -> None:
    assert accept_request_id("ok-1") == "ok-1"
    assert accept_request_id(None) != accept_request_id(None)
    assert re.fullmatch(GENERATED_ID, accept_request_id("x" * 65))


def _scope(headers: list[tuple[bytes, bytes]] | None = None) -> dict[str, Any]:
    return {"type": "http", "method": "GET", "path": "/", "headers": headers or []}


def _collect() -> tuple[list[Message], Send]:
    sent: list[Message] = []

    async def send(message: Message) -> None:
        sent.append(message)

    return sent, send


async def _receive() -> Message:
    return {"type": "http.request", "body": b"", "more_body": False}


def test_non_ascii_request_id_header_is_replaced() -> None:
    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    sent, send = _collect()
    scope = _scope([(b"x-request-id", "é".encode("latin-1"))])
    asyncio.run(RequestContextMiddleware(app)(scope, _receive, send))
    headers = dict(sent[0]["headers"])
    assert re.fullmatch(GENERATED_ID, headers[b"x-request-id"].decode())


def test_error_after_response_started_is_reraised() -> None:
    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise RuntimeError("mid-stream")

    sent, send = _collect()
    with pytest.raises(RuntimeError, match="mid-stream"):
        asyncio.run(RequestContextMiddleware(app)(_scope(), _receive, send))
    assert len(sent) == 1  # no second response start was attempted


def test_non_http_scopes_pass_through() -> None:
    seen: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["type"])

    _, send = _collect()
    asyncio.run(RequestContextMiddleware(app)({"type": "lifespan"}, _receive, send))
    assert seen == ["lifespan"]


def test_request_id_of_without_state_generates_one() -> None:
    request = Request({"type": "http", "headers": []})
    assert re.fullmatch(GENERATED_ID, request_id_of(request))


def test_http_handler_rejects_other_exception_types() -> None:
    request = Request({"type": "http", "headers": []})
    with pytest.raises(ValueError, match="other"):
        asyncio.run(_http_exception(request, ValueError("other")))


def test_unknown_status_uses_generic_phrase() -> None:
    request = Request({"type": "http", "headers": [], "state": {"request_id": "r-1"}})
    response = asyncio.run(_http_exception(request, StarletteHTTPException(599, detail=None)))
    assert response.status_code == 599
    assert b'"code":"http_error"' in response.body
    assert b'"request_id":"r-1"' in response.body


def test_status_phrase_falls_back_for_non_standard_codes() -> None:
    assert _phrase(404) == "Not Found"
    assert _phrase(599) == "Error"
