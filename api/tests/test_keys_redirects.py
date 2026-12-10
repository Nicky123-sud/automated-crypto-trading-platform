"""S2-14a review fix (#180): the key check never follows a redirect.

A recording fake "testnet" answers every request with a redirect; a recording fake target stands in
for an external host. The check's real opener (``check.NO_REDIRECTS``) is used: only the URL's
origin is rewritten from ``https://testnet.binance.vision`` to the local fake, so the request,
headers and signature are exactly what production would send. Any attempt to connect anywhere but
localhost (the production Binance host, a plain-http testnet URL) fails the test.
"""

from __future__ import annotations

import asyncio
import secrets
import socket
import threading
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from tradeapi.keys import check
from tradeapi.keys.check import TESTNET_URL, check_on_testnet
from tradeapi.keys.seal import ExchangeKey
from tradeapi.logging import configure_logging

from .conftest import LogCapture

REDIRECTS = (301, 302, 303, 307, 308)


@dataclass
class Recorder:
    """A local HTTP server that records every request (path, query and headers)."""

    status: int = 200
    location: str = ""
    seen: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    port: int = 0

    def handler(self) -> type[BaseHTTPRequestHandler]:
        recorder = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                recorder.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
                self.send_response(recorder.status)
                if recorder.location:
                    self.send_header("Location", recorder.location)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_POST = do_GET  # noqa: N815 - a 307/308 would repeat the method

            def log_message(self, *args: Any) -> None:  # quiet
                return None

        return Handler


@pytest.fixture
def servers() -> Iterator[Callable[[Recorder], Recorder]]:
    running: list[ThreadingHTTPServer] = []

    def start(recorder: Recorder) -> Recorder:
        server = ThreadingHTTPServer(("127.0.0.1", 0), recorder.handler())
        recorder.port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        running.append(server)
        return recorder

    yield start
    for server in running:
        server.shutdown()
        server.server_close()


@pytest.fixture
def localhost_only(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record and refuse every connection that is not to 127.0.0.1."""
    attempts: list[str] = []
    real = socket.create_connection

    def guarded(address: Any, *args: Any, **kwargs: Any) -> socket.socket:
        host = str(address[0])
        if host != "127.0.0.1":
            attempts.append(host)
            raise OSError("test: only localhost may be contacted")
        return real(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", guarded)
    return attempts


def routed_to(port: int) -> Callable[..., Any]:
    """The real no-redirect opener, with the testnet origin replaced by the local fake."""

    def opener(request: urllib.request.Request, timeout: float) -> Any:
        url = request.full_url.replace(TESTNET_URL, f"http://127.0.0.1:{port}", 1)
        local = urllib.request.Request(url, headers=dict(request.header_items()))  # noqa: S310
        return check.NO_REDIRECTS.open(local, timeout=timeout)

    return opener


def fake_key() -> ExchangeKey:
    return ExchangeKey(secrets.token_hex(32), secrets.token_hex(32))


@pytest.mark.parametrize("code", REDIRECTS)
@pytest.mark.parametrize("target_kind", ["external", "production", "plain_http_testnet"], ids=str)
def test_a_redirect_is_never_followed(
    code: int,
    target_kind: str,
    servers: Callable[[Recorder], Recorder],
    localhost_only: list[str],
    logs: LogCapture,
) -> None:
    target = servers(Recorder())
    location = {
        "external": f"http://127.0.0.1:{target.port}/steal?from=redirect",
        "production": "https://api.binance.com/api/v3/account",
        "plain_http_testnet": "http://testnet.binance.vision/api/v3/account",
    }[target_kind]
    testnet = servers(Recorder(status=code, location=location))
    key = fake_key()
    configure_logging("DEBUG", stream=logs.stream)  # capture anything the check might log

    result = asyncio.run(check_on_testnet(key, opener=routed_to(testnet.port)))

    assert result.outcome == "unreachable"
    assert result.reasons == () and result.permissions is None
    # Exactly one request, to the testnet stand-in, carrying the key header and the signature.
    ((path, headers),) = testnet.seen
    assert headers["x-mbx-apikey"] == key.api_key
    assert "signature=" in path
    signature = path.split("signature=", 1)[1]
    # No second request anywhere: not to the recording target, not to any other host.
    assert target.seen == []
    assert localhost_only == []
    # Nothing about the key, the signature or the redirect target is reported or logged.
    for text in (repr(result), logs.text):
        for value in (key.api_key, key.secret, signature, location):
            assert value not in text


def test_the_default_opener_refuses_redirects() -> None:
    handlers = {type(h) for h in getattr(check.NO_REDIRECTS, "handlers", [])}
    assert urllib.request.HTTPRedirectHandler not in handlers
    assert any(issubclass(h, urllib.request.HTTPRedirectHandler) for h in handlers)
    defaults = check_on_testnet.__kwdefaults__ or {}
    assert defaults["opener"] == check.NO_REDIRECTS.open
