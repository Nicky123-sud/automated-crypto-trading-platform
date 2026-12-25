"""TD-43: a closed page frees its price connection and its Redis subscription at once, not at the
next send. A real server and real sockets: the in-process test client cannot show the delay between
a browser's close and the API noticing it. Runs where the services run (CI ``quality`` job)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import httpx
import pytest
import redis as redis_sync
import uvicorn
from fastapi import FastAPI
from websockets.exceptions import InvalidStatus
from websockets.sync.client import ClientConnection, connect
from websockets.typing import Origin

from tradeapi.app import create_app
from tradeapi.auth.cookies import SESSION_COOKIE
from tradeapi.auth.passwords import Passwords
from tradeapi.auth.totp import INTERVAL, code_at
from tradeapi.market.ws import HEARTBEAT_MS, MAX_SOCKETS_PER_SESSION, PAIRS

from ..auth.conftest import (
    AUTH,
    FAST_HASHER,
    HMAC_KEY,
    KEK_B64,
    Services,
    require_services,
    seed_user,
    services,  # noqa: F401 - the session fixture
)
from ..conftest import make_settings

require_services()

ORIGIN = "https://app.example.test"


def until(condition: Callable[[], bool], seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return condition()


@dataclass
class Live:
    app: FastAPI
    port: int
    cookie: str
    redis: redis_sync.Redis

    def open(self) -> ClientConnection:
        ws = connect(
            f"ws://127.0.0.1:{self.port}/api/v1/ws/prices",
            origin=Origin(ORIGIN),
            additional_headers={"Cookie": self.cookie},
            legacy=True,  # a plain connection object: these tests hold several open at once
        )
        for _ in PAIRS:  # the first heartbeat: the relay is running and subscribed
            ws.recv(timeout=3)
        return ws

    def held(self) -> int:
        return sum(self.app.state.price_sockets.values())

    def subscriptions(self) -> int:
        return sum(int(c["psub"]) for c in self.redis.client_list(_type="pubsub"))


@pytest.fixture
def live(services: Services) -> Iterator[Live]:  # noqa: F811
    settings = make_settings(
        DATABASE_URL=services.api_url,
        REDIS_URL=services.redis_url,
        TOTP_KEK=KEK_B64,
        AUTH_HMAC_KEY=HMAC_KEY,
        WEB_ORIGINS=ORIGIN,
    )
    app = create_app(settings, passwords=Passwords(FAST_HASHER))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    assert until(lambda: server.started, 10)
    port = server.servers[0].sockets[0].getsockname()[1]
    user = seed_user(services)
    cookies: dict[str, str] = {}
    # The cookies are Secure, so they are carried by hand over this test's plain http.
    with httpx.Client(base_url=f"http://127.0.0.1:{port}{AUTH}") as client:

        def send(method: str, path: str, body: dict[str, str] | None = None) -> httpx.Response:
            headers = {"Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items())}
            headers["X-CSRF-Token"] = csrf
            response = client.request(method, path, json=body, headers=headers)
            assert response.status_code == 200, response.text
            cookies.update(response.cookies.items())
            return response

        csrf = ""
        csrf = str(send("GET", "/csrf").json()["csrf"])
        send("POST", "/login", {"email": user.email, "password": user.password})
        send("POST", "/totp", {"code": code_at(user.secret, int(time.time()) // INTERVAL)})
    redis = redis_sync.Redis.from_url(services.redis_url)
    yield Live(app, port, f"{SESSION_COOKIE}={cookies[SESSION_COOKIE]}", redis)
    redis.close()
    server.should_exit = True
    thread.join(timeout=10)


def test_ten_quick_reloads_are_never_refused(live: Live) -> None:
    before = live.subscriptions()
    started = time.monotonic()
    for _ in range(10):
        live.open().close()  # a 403 raises InvalidStatus here
    # All of it inside one heartbeat, so no send could have found the closed connections.
    assert time.monotonic() - started < HEARTBEAT_MS / 1000
    assert until(lambda: live.held() == 0, 1), live.held()
    assert until(lambda: live.subscriptions() == before, 1), live.subscriptions()


def test_a_page_that_vanishes_without_a_close_message_is_freed_too(live: Live) -> None:
    before = live.subscriptions()
    ws = live.open()
    assert live.held() == 1 and live.subscriptions() == before + 1
    ws.socket.close()  # a killed tab: the connection drops with no close message
    assert until(lambda: live.held() == 0, 1), live.held()
    assert until(lambda: live.subscriptions() == before, 1), live.subscriptions()


def test_connections_that_are_really_open_still_count(live: Live) -> None:
    opened = [live.open() for _ in range(MAX_SOCKETS_PER_SESSION)]
    try:
        opened[0].send("anything")  # what a page sends is ignored and frees nothing
        with pytest.raises(InvalidStatus) as refused:
            live.open()
        assert refused.value.response.status_code == 403
        opened.pop().close()
        assert until(lambda: live.held() == MAX_SOCKETS_PER_SESSION - 1, 1)
        opened.append(live.open())
        assert live.held() == MAX_SOCKETS_PER_SESSION
    finally:
        for ws in opened:
            ws.close()
