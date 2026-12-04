"""Redaction: every sensitive key pattern, header shapes, and credentials inside free text."""

from __future__ import annotations

import logging

import pytest
import structlog

from tradeapi.logging import REDACTED, configure_logging, get_logger, redact, scrub_text

from .conftest import LogCapture

# Built at runtime so no credential-shaped literal sits in the source.
TOKEN = "abc" + "x9Z" * 10


@pytest.fixture(autouse=True)
def json_logs(logs: LogCapture) -> None:
    configure_logging("DEBUG", stream=logs.stream)


@pytest.mark.parametrize(
    "key",
    [
        "secret",
        "client_secret",
        "token",
        "access_token",
        "password",
        "DB_PASSWORD",
        "key",
        "api_key",
        "apiKey",
        "authorization",
        "Authorization",
        "cookie",
        "Set-Cookie",
        "X-Auth-Token",
    ],
)
def test_every_sensitive_key_pattern_is_redacted(logs: LogCapture, key: str) -> None:
    get_logger("t").info("event", **{key: TOKEN})
    record = logs.records()[-1]
    assert record[key] == REDACTED
    assert TOKEN not in logs.text


def test_non_sensitive_fields_are_kept(logs: LogCapture) -> None:
    get_logger("t").info("event", route="/api/v1/health", status=200, latency_ms=1.5)
    record = logs.records()[-1]
    assert record["route"] == "/api/v1/health"
    assert record["status"] == 200
    assert record["latency_ms"] == 1.5
    assert record["level"] == "info"
    assert record["event"] == "event"
    assert "timestamp" in record


def test_header_mapping_is_redacted(logs: LogCapture) -> None:
    headers = {"Authorization": f"Bearer {TOKEN}", "Cookie": f"session={TOKEN}", "Accept": "x"}
    get_logger("t").info("event", headers=headers)
    record = logs.records()[-1]
    assert record["headers"]["Authorization"] == REDACTED
    assert record["headers"]["Cookie"] == REDACTED
    assert record["headers"]["Accept"] == "x"
    assert TOKEN not in logs.text


def test_asgi_header_list_is_redacted(logs: LogCapture) -> None:
    raw = [(b"authorization", f"Bearer {TOKEN}".encode()), (b"accept", b"*/*")]
    get_logger("t").info("event", raw_headers=raw)
    record = logs.records()[-1]
    assert record["raw_headers"][0][1] == REDACTED
    assert record["raw_headers"][1] == ["accept", "*/*"]
    assert TOKEN not in logs.text


@pytest.mark.parametrize(
    ("text", "leak"),
    [
        (f"header was Bearer {TOKEN}", TOKEN),
        (f"basic auth: Basic {TOKEN}", TOKEN),
        ("dsn postgresql+psycopg://owner:pw-123-value@db:5432/trading", "pw-123-value"),
        ("redis://:only-pw-here@cache:6379/0", "only-pw-here"),
    ],
)
def test_credentials_inside_text_are_scrubbed(logs: LogCapture, text: str, leak: str) -> None:
    assert leak not in scrub_text(text)
    get_logger("t").info(text)
    assert leak not in logs.text
    assert REDACTED in logs.records()[-1]["event"]


def test_url_without_password_is_unchanged() -> None:
    assert scrub_text("http://example.invalid/path") == "http://example.invalid/path"


def test_traceback_is_scrubbed(logs: LogCapture) -> None:
    try:
        raise ConnectionError("cannot reach postgresql+psycopg://owner:tb-pw-value@db/trading")
    except ConnectionError:
        get_logger("t").exception("failed")
    record = logs.records()[-1]
    assert "Traceback" in record["exception"]
    assert "tb-pw-value" not in logs.text


def test_standard_library_records_are_json_and_redacted(logs: LogCapture) -> None:
    logging.getLogger("uvicorn.error").warning("auth Bearer %s", TOKEN)
    record = logs.records()[-1]
    assert record["logger"] == "uvicorn.error"
    assert record["level"] == "warning"
    assert TOKEN not in logs.text


def test_uvicorn_access_log_with_raw_path_is_never_written(logs: LogCapture) -> None:
    # Regression (CI stack job, PR #112): uvicorn's access line carries the raw path, so a token
    # placed in a URL reached the log. The API's own access line logs the route template only.
    logging.getLogger("uvicorn.access").info('"GET /no-such-route/%s HTTP/1.1" 404', TOKEN)
    assert TOKEN not in logs.text
    assert logs.text == ""


def test_bound_context_is_merged_and_redacted(logs: LogCapture) -> None:
    with structlog.contextvars.bound_contextvars(request_id="req-1", session_token=TOKEN):
        get_logger("t").info("event")
    record = logs.records()[-1]
    assert record["request_id"] == "req-1"
    assert record["session_token"] == REDACTED


def test_redact_handles_bytes_depth_and_other_types() -> None:
    assert redact(f"Bearer {TOKEN}".encode()) == f"Bearer {REDACTED}"
    assert redact(42) == 42
    assert redact(None) is None
    deep: object = "x"
    for _ in range(12):
        deep = {"nested": deep}
    assert REDACTED in str(redact(deep))
    assert redact(("password", "v")) == ("password", REDACTED)
    assert redact(["a", "b"]) == ["a", "b"]


def test_log_level_filters_records(logs: LogCapture) -> None:
    configure_logging("WARNING", stream=logs.stream)
    get_logger("t").info("hidden")
    get_logger("t").warning("shown")
    assert [r["event"] for r in logs.records()] == ["shown"]
