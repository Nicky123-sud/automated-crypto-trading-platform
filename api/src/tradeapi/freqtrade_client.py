"""Read-only client for the local dry-run Freqtrade REST API (S2-08).

Standard library only (``http.client`` in a worker thread: HTTP(S) to the configured host only),
a 2 s timeout, HTTP Basic auth from settings (never logged). JSON is parsed with
``parse_float=Decimal``, so no float ever exists; the caller turns amounts into Decimal strings.
Any failure (unreachable, slow, 401, bad JSON) raises :class:`FreqtradeUnavailable` with a short
fixed reason, and the API answers ``unavailable`` with ``null`` numbers: never zero, never cached.
"""

from __future__ import annotations

import asyncio
import base64
import http.client
import json
from decimal import Decimal
from http import HTTPStatus
from typing import Any, Final
from urllib.parse import urlsplit

from tradeapi.logging import get_logger
from tradeapi.settings import Settings

__all__ = ["TIMEOUT_SECONDS", "FreqtradeUnavailable", "get_json"]

TIMEOUT_SECONDS: Final = 2
log = get_logger("tradeapi.freqtrade")


class FreqtradeUnavailable(Exception):  # noqa: N818 - reads as a state, not a bug
    """The bot could not answer; ``reason`` is a fixed, credential-free text."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _request(settings: Settings, path: str) -> Any:
    if settings.freqtrade_api_url is None:
        raise FreqtradeUnavailable("bot not configured")
    parts = urlsplit(settings.freqtrade_api_url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:  # checked in settings too
        raise FreqtradeUnavailable("bot not configured")
    pair = f"{settings.freqtrade_api_username}:{settings.freqtrade_api_password.get_secret_value()}"
    connection_class = (
        http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    )
    connection = connection_class(parts.hostname, parts.port, timeout=TIMEOUT_SECONDS)
    try:
        connection.request(
            "GET",
            f"{parts.path.rstrip('/')}/api/v1/{path}",
            headers={"Authorization": "Basic " + base64.b64encode(pair.encode()).decode()},
        )
        response = connection.getresponse()
        body = response.read()
    except (OSError, http.client.HTTPException):  # unreachable, refused, timed out, broken
        raise FreqtradeUnavailable("bot unreachable") from None
    finally:
        connection.close()
    if response.status != HTTPStatus.OK:
        raise FreqtradeUnavailable(f"bot answered HTTP {response.status}")
    try:
        return json.loads(body, parse_float=Decimal)
    except ValueError:
        raise FreqtradeUnavailable("bot answered invalid JSON") from None


async def get_json(settings: Settings, path: str) -> Any:
    """GET ``/api/v1/<path>`` from the bot; raises :class:`FreqtradeUnavailable` on any failure."""
    try:
        return await asyncio.to_thread(_request, settings, path)
    except FreqtradeUnavailable as exc:
        log.warning("freqtrade_unavailable", path=path, reason=exc.reason)
        raise
