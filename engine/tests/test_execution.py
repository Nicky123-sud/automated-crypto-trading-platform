"""S4-10: client order ids, the state machine, backoff and the breaker, the host allowlist, and the
client against a mocked exchange (no network, no key: CI-safe).

The fake exchange keeps orders by client id, like Binance, and can be told to fail in exact ways:
time out *after* accepting an order, answer 5xx, rate-limit with Retry-After, or refuse lookups.
"""

from __future__ import annotations

import http.client
import io
import json
import random
import re
import urllib.error
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from email.message import Message
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import pytest

from engine.execution import hosts, order_ids, ratelimit, states
from engine.execution.client import (
    SEND_WITHIN_MS,
    ExchangeError,
    KeyRefusedError,
    OrderRequest,
    OutcomeUnknownError,
    ProtectiveStopError,
    Response,
    TestnetClient,
    TransportError,
    urllib_transport,
)
from engine.execution.states import State

D = Decimal


def seeded(seed: int) -> random.Random:
    return random.Random(seed)  # noqa: S311 - reproducible test jitter, not a secret


CID = order_ids.client_order_id("killswitch", "acct-1:ladder-7", "step-1")


# Client order ids -------------------------------------------------------------------------------


def test_the_same_parts_always_give_the_same_id() -> None:
    assert order_ids.client_order_id("ns", "src", "a1") == order_ids.client_order_id(
        "ns", "src", "a1"
    )


def test_the_id_is_32_base32_characters_inside_binances_pattern() -> None:
    assert len(CID) == 32
    assert set(CID) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")
    assert order_ids.BINANCE_PATTERN.fullmatch(CID)


def test_r6_the_pattern_check_is_an_explicit_refusal_not_an_assert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R6 (#219): the check holds under ``python -O``, so Bandit's B101 has nothing to flag."""
    monkeypatch.setattr(order_ids, "BINANCE_PATTERN", re.compile("never"))
    with pytest.raises(ValueError, match="allowed pattern"):
        order_ids.client_order_id("ns", "src", "a1")


def test_any_change_in_any_part_changes_the_id() -> None:
    ids = {
        order_ids.client_order_id(ns, src, scope)
        for ns in ("a", "b")
        for src in ("x", "y")
        for scope in ("1", "2")
    }
    assert len(ids) == 8


@pytest.mark.parametrize(
    "parts",
    [("a|b", "c", "d"), ("a", "", "d"), ("a", "b", "c\n"), ("a" * 129, "b", "c")],
)
def test_ambiguous_or_empty_parts_are_refused(parts: tuple[str, str, str]) -> None:
    with pytest.raises(ValueError, match="no '\\|'"):
        order_ids.client_order_id(*parts)


def test_the_known_answer_is_stable() -> None:
    # sha256("ns|src|a1"), base32, first 32 characters: pinned so the scheme never drifts.
    assert order_ids.client_order_id("ns", "src", "a1") == _expected("ns|src|a1")


def _expected(text: str) -> str:
    import base64  # noqa: PLC0415
    import hashlib  # noqa: PLC0415

    return base64.b32encode(hashlib.sha256(text.encode()).digest()).decode()[:32]


# The state machine ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (State.NEW, State.SUBMITTED),
        (State.SUBMITTED, State.PARTIALLY_FILLED),
        (State.PARTIALLY_FILLED, State.FILLED),
        (State.PARTIALLY_FILLED, State.CANCELLED),
        (State.SUBMITTED, State.REJECTED),
        (State.SUBMITTED, State.EXPIRED),
        (State.NEW, State.FILLED),  # found already filled after a restart
    ],
)
def test_allowed_moves(current: State, target: State) -> None:
    assert states.check(current, target) is True


@pytest.mark.parametrize("terminal", sorted(states.TERMINAL))
def test_a_terminal_state_never_changes(terminal: State) -> None:
    for target in State:
        if target != terminal:
            with pytest.raises(states.IllegalTransitionError):
                states.check(terminal, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (State.SUBMITTED, State.NEW),
        (State.PARTIALLY_FILLED, State.SUBMITTED),
        (State.PARTIALLY_FILLED, State.REJECTED),
    ],
)
def test_backward_moves_are_refused(current: State, target: State) -> None:
    with pytest.raises(states.IllegalTransitionError):
        states.check(current, target)


def test_the_same_state_again_is_a_no_op() -> None:
    assert states.check(State.SUBMITTED, State.SUBMITTED) is False


def test_binance_statuses_map_and_unknown_ones_are_refused() -> None:
    assert states.from_binance("CANCELED") == State.CANCELLED
    assert states.from_binance("EXPIRED_IN_MATCH") == State.EXPIRED
    assert states.from_binance("PENDING_CANCEL") == State.SUBMITTED
    with pytest.raises(ValueError, match="unknown"):
        states.from_binance("SOMETHING")


# Backoff, Retry-After, weight and the breaker ---------------------------------------------------


def test_backoff_grows_exponentially_with_jitter_and_a_cap() -> None:
    backoff = ratelimit.Backoff(base_ms=100, cap_ms=1_000, rng=seeded(1))
    for attempt in range(10):
        ceiling = min(1_000, 100 * 2**attempt)
        delays = [backoff.delay_ms(attempt) for _ in range(50)]
        assert all(0 <= d <= ceiling for d in delays)
    assert max(backoff.delay_ms(9) for _ in range(200)) > 500  # the cap is reached, jittered


def test_backoff_is_deterministic_with_a_seeded_generator() -> None:
    one = ratelimit.Backoff(rng=seeded(5))
    two = ratelimit.Backoff(rng=seeded(5))
    assert [one.delay_ms(i) for i in range(6)] == [two.delay_ms(i) for i in range(6)]


def test_backoff_refuses_bad_settings() -> None:
    with pytest.raises(ValueError):
        ratelimit.Backoff(base_ms=0)
    with pytest.raises(ValueError):
        ratelimit.Backoff(base_ms=10, cap_ms=5)
    with pytest.raises(ValueError):
        ratelimit.Backoff().delay_ms(-1)


def test_retry_after_is_honoured_in_milliseconds_and_capped() -> None:
    assert ratelimit.retry_after_ms({"Retry-After": "3"}, 99) == 3_000
    assert ratelimit.retry_after_ms({"retry-after": "7"}, 99) == 7_000
    assert ratelimit.retry_after_ms({}, 99) == 99
    assert ratelimit.retry_after_ms({"Retry-After": "soon"}, 99) == 99
    assert ratelimit.retry_after_ms({"Retry-After": "99999"}, 99) == 300_000


def test_used_weight_near_the_limit_waits_for_the_next_minute() -> None:
    headers = {"X-MBX-USED-WEIGHT-1M": "5000"}
    assert ratelimit.weight_pause_ms(headers, now_ms=125_000, soft_limit=4_800) == 55_000
    assert ratelimit.weight_pause_ms({"X-MBX-USED-WEIGHT-1M": "10"}, 0, 4_800) == 0
    assert ratelimit.weight_pause_ms({}, 0, 4_800) == 0


def test_the_breaker_opens_after_n_failures_and_emits_one_l1_event() -> None:
    now = [0]
    events: list[Mapping[str, object]] = []
    breaker = ratelimit.CircuitBreaker(
        threshold=3, cooldown_ms=1_000, on_open=events.append, clock=lambda: now[0]
    )
    for _ in range(2):
        breaker.failure("timeout")
    breaker.before_call()  # still closed
    breaker.failure("timeout")
    assert breaker.is_open
    assert events == [
        {"event_type": "exchange_errors", "level": "L1", "failures": 3, "reason": "timeout"}
    ]
    with pytest.raises(ratelimit.CircuitOpenError):
        breaker.before_call()
    now[0] = 1_000
    breaker.before_call()  # the cool-down is over: one trial call
    breaker.failure("timeout")  # the trial failed: open again, no second event
    assert breaker.is_open and len(events) == 1
    now[0] = 2_000
    breaker.before_call()
    breaker.success()
    closed_again = not breaker.is_open  # read after the call (mypy keeps the narrowing above)
    assert closed_again
    assert breaker.failures == 0


def test_the_breaker_refuses_bad_settings() -> None:
    with pytest.raises(ValueError):
        ratelimit.CircuitBreaker(threshold=0)


# The host allowlist (A46) -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://api.binance.com/api/v3/order",  # production
        "https://api1.binance.com/api/v3/order",
        "https://testnet.binance.vision.evil.example/api",
        "http://testnet.binance.vision/api/v3/order",  # not https
        "https://testnet.binance.vision:8443/api",  # another port
        "https://user:pw@testnet.binance.vision/api",  # credentials in the URL
        "https://evil.example/@testnet.binance.vision",
        "https://stream.binance.com:9443/ws",
    ],
)
def test_every_other_host_is_refused(url: str) -> None:
    with pytest.raises(hosts.HostRefusedError):
        hosts.require_allowed(url)


def test_the_testnet_host_is_allowed() -> None:
    assert hosts.require_allowed("https://testnet.binance.vision/api/v3/order?x=1")


@pytest.mark.parametrize(
    "config",
    [
        {"base_url": "https://api.binance.com"},
        {"base_url": "https://testnet.binance.vision/other"},
        {"base_url": 5},
        {"venue": "binance-spot"},
    ],
)
def test_config_validation_refuses_anything_but_the_testnet(config: Mapping[str, object]) -> None:
    with pytest.raises(hosts.HostRefusedError):
        hosts.validate_config(config)


def test_config_validation_accepts_the_testnet() -> None:
    assert hosts.validate_config({}) == hosts.TESTNET_BASE
    assert hosts.validate_config({"base_url": "https://testnet.binance.vision/"})


def test_the_urllib_transport_refuses_production_before_any_connection() -> None:
    with pytest.raises(hosts.HostRefusedError):
        urllib_transport("GET", "https://api.binance.com/api/v3/time", {}, 1)


# The mocked exchange ------------------------------------------------------------------------------


@dataclass
class FakeExchange:
    """Binance-like order book by client id, with scripted failures per request."""

    orders: dict[str, dict[str, Any]] = field(default_factory=dict)
    script: list[str] = field(default_factory=list)  # one entry per request: "ok" or a failure
    requests: list[tuple[str, str]] = field(default_factory=list)
    next_id: int = 1000
    fill_on_create: str = "NEW"  # status a new order gets
    executed: str = "0"
    trades: list[dict[str, Any]] = field(default_factory=list)

    def __call__(self, method: str, url: str, headers: Mapping[str, str], timeout: int) -> Response:
        hosts.require_allowed(url)
        assert headers.get("X-MBX-APIKEY") == "test-key"
        parts = urlsplit(url)
        params = dict(parse_qsl(parts.query))
        assert "signature" in params and "timestamp" in params
        self.requests.append((method, parts.path))
        mode = self.script.pop(0) if self.script else "ok"
        if mode == "timeout":
            raise TransportError("TimeoutError")
        if mode == "5xx":
            return Response(503, {}, b"{}")
        if mode == "429":
            return Response(429, {"Retry-After": "2"}, b'{"code":-1003,"msg":"Too many"}')
        if mode == "-1021":  # a definitive refusal that says nothing about the order
            return Response(400, {}, b'{"code":-1021,"msg":"Timestamp outside recvWindow."}')
        result = self._handle(method, parts.path, params)
        if mode == "timeout_after":  # the exchange acted, but the answer never arrived
            raise TransportError("TimeoutError")
        return result

    def _order_json(self, order: dict[str, Any]) -> bytes:
        return json.dumps(order).encode()

    def _handle(self, method: str, path: str, params: dict[str, str]) -> Response:  # noqa: PLR0911
        cid = params.get("origClientOrderId") or params.get("newClientOrderId", "")
        if path == "/api/v3/order" and method == "GET":
            if cid not in self.orders:
                return Response(400, {}, b'{"code":-2013,"msg":"Order does not exist."}')
            return Response(200, {}, self._order_json(self.orders[cid]))
        if path == "/api/v3/order" and method == "POST":
            if cid in self.orders and self.orders[cid]["status"] == "NEW":
                return Response(400, {}, b'{"code":-2010,"msg":"Duplicate order sent."}')
            self.next_id += 1
            self.orders[cid] = {
                "symbol": params["symbol"],
                "orderId": self.next_id,
                "clientOrderId": cid,
                "price": params.get("price", "0.00000000"),
                "origQty": params["quantity"],
                "executedQty": self.executed,
                "status": self.fill_on_create,
                "type": params["type"],
                "orderListId": -1,
            }
            return Response(200, {"X-MBX-USED-WEIGHT-1M": "10"}, self._order_json(self.orders[cid]))
        if path == "/api/v3/order" and method == "DELETE":
            order = self.orders.get(cid)
            if order is None or order["status"] not in ("NEW", "PARTIALLY_FILLED"):
                return Response(400, {}, b'{"code":-2011,"msg":"Unknown order sent."}')
            order["status"] = "CANCELED"
            return Response(200, {}, self._order_json(order))
        if path == "/api/v3/order/amend/keepPriority":
            self.orders[cid]["origQty"] = params["newQty"]
            return Response(200, {}, b"{}")
        if path == "/api/v3/myTrades":
            return Response(200, {}, json.dumps(self.trades).encode())
        raise AssertionError(f"unexpected {method} {path}")

    def sends(self) -> int:
        return sum(1 for method, path in self.requests if method == "POST")


def client(exchange: FakeExchange, **kwargs: Any) -> TestnetClient:
    slept: list[int] = []
    return TestnetClient(
        "test-key",
        "test-secret",
        transport=exchange,
        clock_ms=lambda: 1_700_000_000_000,
        sleep_ms=slept.append,
        backoff=ratelimit.Backoff(rng=seeded(0)),
        **kwargs,
    )


LIMIT = OrderRequest("BTC/USDT", "buy", "limit", D("0.001"), CID, price=D("50000.01"))


def test_a_new_order_is_looked_up_then_sent_once() -> None:
    exchange = FakeExchange()
    placed = client(exchange).place(LIMIT)
    assert placed.state == State.SUBMITTED and placed.client_order_id == CID
    assert exchange.requests == [("GET", "/api/v3/order"), ("POST", "/api/v3/order")]
    assert exchange.orders[CID]["price"] == "50000.01"  # the Decimal's exact text


def test_a_timeout_after_send_leads_to_a_lookup_that_finds_it_so_no_resend() -> None:
    exchange = FakeExchange(script=["ok", "timeout_after"])
    placed = client(exchange).place(LIMIT)
    assert placed.client_order_id == CID
    assert exchange.sends() == 1
    assert exchange.requests[-1] == ("GET", "/api/v3/order")


@pytest.mark.parametrize("failure", ["timeout", "5xx", "429"])
def test_td50_a_send_that_never_arrived_is_not_repeated(failure: str) -> None:
    exchange = FakeExchange(script=["ok", failure])
    with pytest.raises(OutcomeUnknownError):
        client(exchange).place(LIMIT)
    assert exchange.sends() == 1 and exchange.orders == {}


class TakesItLate(FakeExchange):
    """The send gets no answer; the exchange takes it after the next lookup said "absent"."""

    def __call__(self, method: str, url: str, headers: Mapping[str, str], timeout: int) -> Response:
        if method == "POST" and self.sends() == 0:
            self.requests.append((method, urlsplit(url).path))
            self.late = url
            raise TransportError("TimeoutError")
        answer = super().__call__(method, url, headers, timeout)
        if method == "GET" and self.sends() and (late := self.__dict__.pop("late", None)):
            self._handle("POST", "/api/v3/order", dict(parse_qsl(urlsplit(late).query)))
        return answer


@pytest.mark.parametrize(
    "request_",
    [LIMIT, OrderRequest("BTC/USDT", "buy", "market", D("0.001"), CID)],
    ids=["limit", "market"],
)
def test_td50_a_send_taken_after_an_absent_lookup_makes_one_order(request_: OrderRequest) -> None:
    exchange = TakesItLate(fill_on_create="FILLED", executed="0.001")  # its id is free again
    placed = client(exchange).place(request_)
    assert placed.state == State.FILLED and exchange.sends() == 1
    assert exchange.next_id == 1001  # exactly one order was ever created


def test_td50_a_call_that_waited_too_long_sends_nothing() -> None:
    now = [0]
    exchange = FakeExchange(script=["429"])
    c = client(exchange)
    c.clock_ms = lambda: now[0]
    c.sleep_ms = lambda ms: now.__setitem__(0, now[0] + SEND_WITHIN_MS + 1)
    with pytest.raises(OutcomeUnknownError):
        c.place(LIMIT)
    assert exchange.sends() == 0


def test_a_lookup_that_never_answers_means_nothing_is_sent() -> None:
    exchange = FakeExchange(script=["timeout"] * 10)
    with pytest.raises(OutcomeUnknownError):
        client(exchange).place(LIMIT)
    assert exchange.sends() == 0


def test_a_duplicate_request_places_exactly_one_order() -> None:
    exchange = FakeExchange()
    c = client(exchange)
    first, second = c.place(LIMIT), c.place(LIMIT)
    assert first.exchange_order_id == second.exchange_order_id
    assert exchange.sends() == 1 and len(exchange.orders) == 1


def test_an_already_filled_order_is_not_placed_again() -> None:
    exchange = FakeExchange(fill_on_create="FILLED", executed="0.001")
    c = client(exchange)
    c.place(LIMIT)
    again = c.place(LIMIT)  # Binance would accept a re-used id once the first is filled
    assert again.state == State.FILLED
    assert exchange.sends() == 1


def test_a_duplicate_answer_from_the_exchange_returns_the_existing_order() -> None:
    exchange = FakeExchange()
    exchange.orders[CID] = {
        "symbol": "BTCUSDT",
        "orderId": 7,
        "clientOrderId": CID,
        "price": "50000.01",
        "origQty": "0.001",
        "executedQty": "0",
        "status": "NEW",
    }
    # The first lookup times out; the send then meets the existing order.
    exchange.script = ["timeout"]
    found = client(exchange).place(LIMIT)
    assert found.exchange_order_id == "7"
    assert exchange.sends() == 0  # the second attempt's lookup found it before any send


def test_a_definitive_refusal_is_raised_and_not_retried() -> None:
    class Refusing(FakeExchange):
        def _handle(self, method: str, path: str, params: dict[str, str]) -> Response:
            if method == "POST":
                return Response(400, {}, b'{"code":-1013,"msg":"Filter failure: LOT_SIZE"}')
            return super()._handle(method, path, params)

    exchange = Refusing()
    with pytest.raises(ExchangeError) as refused:
        client(exchange).place(LIMIT)
    assert refused.value.code == -1013
    assert exchange.sends() == 1


def test_retry_after_is_waited_for_on_a_rate_limit() -> None:
    exchange = FakeExchange(script=["429"])
    slept: list[int] = []
    c = client(exchange)
    c.sleep_ms = slept.append
    c.place(LIMIT)
    assert 2_000 in slept


def test_repeated_failures_open_the_breaker_and_stop_calls() -> None:
    events: list[Mapping[str, object]] = []
    exchange = FakeExchange(script=["timeout"] * 20)
    breaker = ratelimit.CircuitBreaker(
        threshold=3, cooldown_ms=60_000, on_open=events.append, clock=lambda: 0
    )
    c = client(exchange, breaker=breaker, max_attempts=6)
    with pytest.raises(OutcomeUnknownError, match="circuit breaker"):  # R4
        c.place(LIMIT)
    assert len(exchange.requests) == 3
    assert events and events[0]["event_type"] == "exchange_errors"


def test_cancel_by_client_id_and_an_already_finished_order() -> None:
    exchange = FakeExchange()
    c = client(exchange)
    c.place(LIMIT)
    assert c.cancel("BTC/USDT", CID).state == State.CANCELLED
    assert c.cancel("BTC/USDT", CID).state == State.CANCELLED  # unknown to cancel: looked up
    with pytest.raises(ExchangeError):
        c.cancel("BTC/USDT", order_ids.client_order_id("x", "y", "z"))


def test_amend_reduces_the_quantity_and_reads_it_back() -> None:
    exchange = FakeExchange()
    c = client(exchange)
    c.place(LIMIT)
    assert c.amend_quantity("BTC/USDT", CID, D("0.0005")).quantity == D("0.0005")
    with pytest.raises(ValueError):
        c.amend_quantity("BTC/USDT", CID, D(0))


def test_fills_are_read_as_decimal() -> None:
    exchange = FakeExchange(
        trades=[
            {
                "id": 9,
                "qty": "0.0004",
                "price": "50000.01",
                "commission": "0.0000004",
                "commissionAsset": "BTC",
                "time": 1_700_000_000_123,
            }
        ]
    )
    (fill,) = client(exchange).fills("BTC/USDT", "1001")
    assert fill.trade_id == "9" and fill.quantity == D("0.0004") and fill.fee_asset == "BTC"


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"pair": "SOL/USDT"}, "A30"),
        ({"side": "short"}, "spot only"),
        ({"quantity": D(0)}, "positive"),
        ({"quantity": D("NaN")}, "positive"),
        ({"price": None}, "limit order has a price"),
        ({"client_order_id": "bad id!"}, "client order id"),
    ],
)
def test_order_requests_refuse_what_spot_testnet_cannot_do(
    kwargs: dict[str, Any], message: str
) -> None:
    values: dict[str, Any] = {
        "pair": "BTC/USDT",
        "side": "buy",
        "order_type": "limit",
        "quantity": D("0.001"),
        "client_order_id": CID,
        "price": D("50000"),
    }
    values.update(kwargs)
    with pytest.raises(ValueError, match=message):
        OrderRequest(**values)


# Keys --------------------------------------------------------------------------------------------


def _account(permissions: Mapping[str, object]) -> Callable[[str, str], Mapping[str, object]]:
    return lambda key, secret: permissions


SPOT_ONLY = {
    "canTrade": True,
    "canWithdraw": False,
    "canDeposit": False,
    "permissions": ["SPOT"],
    "accountType": "SPOT",
}


def test_a_key_is_read_from_the_environment_and_checked_first() -> None:
    env = {"BINANCE_TESTNET_API_KEY": "key-7f3a", "BINANCE_TESTNET_API_SECRET": "secret-9c2b"}
    made = TestnetClient.from_env(env, account=_account(SPOT_ONLY))
    assert made.key == "key-7f3a"
    assert "secret-9c2b" not in repr(made) and "key-7f3a" not in repr(made)


def test_a_missing_or_over_permitted_key_is_refused() -> None:
    with pytest.raises(KeyRefusedError):
        TestnetClient.from_env({}, account=_account(SPOT_ONLY))
    env = {"BINANCE_TESTNET_API_KEY": "k", "BINANCE_TESTNET_API_SECRET": "s"}
    with pytest.raises(KeyRefusedError):
        TestnetClient.from_env(env, account=_account({**SPOT_ONLY, "canWithdraw": True}))

    def broken(key: str, secret: str) -> Mapping[str, object]:
        raise OSError("https://testnet.binance.vision/api/v3/account?signature=abc")

    with pytest.raises(KeyRefusedError) as refused:
        TestnetClient.from_env(env, account=broken)
    assert "signature" not in str(refused.value)


def test_a_transport_error_never_carries_the_signed_url() -> None:
    exchange = FakeExchange(script=["timeout"] * 10)
    with pytest.raises(OutcomeUnknownError) as unknown:
        client(exchange).place(LIMIT)
    assert "signature" not in str(unknown.value) and "test-secret" not in str(unknown.value)


# Error paths ------------------------------------------------------------------------------------


def test_the_urllib_transport_maps_answers_and_hides_the_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from engine.execution import client as client_module  # noqa: PLC0415

    url = "https://testnet.binance.vision/api/v3/order?signature=abc"

    class Answer(io.BytesIO):
        status = 200
        headers = Message()

        def __enter__(self) -> Answer:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(client_module._OPENER, "open", lambda request, timeout: Answer(b"{}"))
    assert urllib_transport("GET", url, {}, 1) == Response(200, {}, b"{}")

    def http_error(request: object, timeout: int) -> None:
        raise urllib.error.HTTPError(url, 400, "bad", Message(), io.BytesIO(b'{"code":-1}'))

    monkeypatch.setattr(client_module._OPENER, "open", http_error)
    assert urllib_transport("GET", url, {}, 1).status == 400

    def unreachable(request: object, timeout: int) -> None:
        raise urllib.error.URLError(f"failed {url}")

    monkeypatch.setattr(client_module._OPENER, "open", unreachable)
    with pytest.raises(TransportError) as failed:
        urllib_transport("GET", url, {}, 1)
    assert "signature" not in str(failed.value)


@pytest.mark.parametrize("cut", [http.client.IncompleteRead(b"{"), http.client.BadStatusLine("x")])
@pytest.mark.parametrize("status", [200, 400])
def test_an_answer_cut_short_is_no_answer(
    monkeypatch: pytest.MonkeyPatch, cut: http.client.HTTPException, status: int
) -> None:
    from engine.execution import client as client_module  # noqa: PLC0415

    class Cut(io.BytesIO):
        headers = Message()

        def read(self, size: int | None = -1) -> bytes:
            raise cut

    Cut.status = status  # type: ignore[attr-defined]
    url = "https://testnet.binance.vision/api/v3/order?signature=abc"

    def answer(request: object, timeout: int) -> Cut:
        if status == 200:
            return Cut()
        raise urllib.error.HTTPError(url, status, "bad", Message(), Cut())

    monkeypatch.setattr(client_module._OPENER, "open", answer)
    with pytest.raises(TransportError) as failed:
        urllib_transport("GET", url, {}, 1)
    assert str(failed.value) == type(cut).__name__


def test_an_absurdly_nested_answer_is_unreadable() -> None:
    from engine.execution import client as client_module  # noqa: PLC0415

    with pytest.raises(ExchangeError, match="unreadable answer"):
        client_module._json(Response(200, {}, b"[" * 200_000))


class Scripted:
    """A transport that answers from a fixed list (status, body) and records the paths."""

    def __init__(self, *answers: tuple[int, bytes] | str) -> None:
        self.answers = list(answers)
        self.paths: list[str] = []

    def __call__(self, method: str, url: str, headers: Mapping[str, str], timeout: int) -> Response:
        self.paths.append(f"{method} {urlsplit(url).path}")
        answer = self.answers.pop(0)
        if isinstance(answer, str):  # "timeout"
            raise TransportError("TimeoutError")
        status, body = answer
        return Response(status, {}, body)


def scripted(*answers: tuple[int, bytes] | str, **kwargs: Any) -> TestnetClient:
    return TestnetClient(
        "test-key",
        "test-secret",
        transport=Scripted(*answers),
        clock_ms=lambda: 0,
        sleep_ms=lambda ms: None,
        backoff=ratelimit.Backoff(rng=seeded(0)),
        **kwargs,
    )


ORDER = json.dumps(
    {
        "symbol": "BTCUSDT",
        "orderId": 1,
        "clientOrderId": CID,
        "price": "1",
        "origQty": "0.001",
        "executedQty": "0",
        "status": "NEW",
        "type": "LIMIT",
        "orderListId": -1,
    }
).encode()


def test_unreadable_and_unexpected_answers_are_definitive_errors() -> None:
    with pytest.raises(ExchangeError, match="unreadable"):
        scripted((400, b"not json")).get("BTC/USDT", CID)
    with pytest.raises(ExchangeError, match="unexpected answer"):
        scripted((400, b"[1]")).get("BTC/USDT", CID)
    with pytest.raises(ExchangeError) as other:
        scripted((400, b'{"code":-1121,"msg":"Invalid symbol."}')).get("BTC/USDT", CID)
    assert other.value.code == -1121
    bad_symbol = ORDER.replace(b"BTCUSDT", b"SOLUSDT")
    with pytest.raises(ValueError, match="unexpected symbol"):
        scripted((200, bad_symbol)).get("BTC/USDT", CID)
    for field_value in (b'"origQty": true', b'"origQty": "NaN"'):
        broken = ORDER.replace(b'"origQty": "0.001"', field_value)
        with pytest.raises(ValueError):
            scripted((200, broken)).get("BTC/USDT", CID)


def test_a_lookup_that_never_answers_raises_outcome_unknown() -> None:
    with pytest.raises(OutcomeUnknownError):
        scripted(*["timeout"] * 4).lookup("BTC/USDT", CID)


def test_cancel_retries_unanswered_calls_and_raises_other_refusals() -> None:
    cancelled = ORDER.replace(b'"NEW"', b'"CANCELED"')
    # A0: every cancel starts with the lookup (200, ORDER), then the DELETE.
    assert (
        scripted((200, ORDER), "timeout", (200, cancelled)).cancel("BTC/USDT", CID).state
        == State.CANCELLED
    )
    with pytest.raises(ExchangeError) as refused:
        scripted((200, ORDER), (400, b'{"code":-1100,"msg":"Illegal characters"}')).cancel(
            "BTC/USDT", CID
        )
    assert refused.value.code == -1100


def test_amend_reports_refusals_and_reads_back_after_no_answer() -> None:
    with pytest.raises(ExchangeError):
        scripted((400, b'{"code":-2038,"msg":"no"}')).amend_quantity("BTC/USDT", CID, D(1))
    after = scripted("timeout", (200, ORDER)).amend_quantity("BTC/USDT", CID, D("0.001"))
    assert after.quantity == D("0.001")
    with pytest.raises(ExchangeError, match="no such order"):
        scripted((200, b"{}"), (400, b'{"code":-2013,"msg":"x"}')).amend_quantity(
            "BTC/USDT", CID, D("0.001")
        )


def test_fills_fail_clearly() -> None:
    with pytest.raises(OutcomeUnknownError):
        scripted("timeout").fills("BTC/USDT", "1")
    with pytest.raises(ExchangeError):
        scripted((400, b'{"code":-1,"msg":"x"}')).fills("BTC/USDT", "1")
    with pytest.raises(ExchangeError, match="unexpected trades"):
        scripted((200, b"{}")).fills("BTC/USDT", "1")


def test_a_client_needs_a_key_and_at_least_one_attempt() -> None:
    with pytest.raises(KeyRefusedError):
        TestnetClient("", "secret")
    with pytest.raises(ValueError):
        TestnetClient("key", "secret", max_attempts=0)


# Review changes R2 to R4 (#219) -------------------------------------------------------------------


def test_r2_a_refusal_after_an_unanswered_send_is_outcome_unknown_not_rejected() -> None:
    # The send reaches the exchange but no answer arrives; the next lookup is refused (-1021).
    exchange = FakeExchange(script=["ok", "timeout_after", "-1021"])
    with pytest.raises(OutcomeUnknownError, match="may exist"):
        client(exchange).place(LIMIT)
    assert len(exchange.orders) == 1  # it does exist: recording it as rejected would be wrong


def test_r2_a_lookup_refusal_after_an_unanswered_send_is_outcome_unknown() -> None:
    exchange = FakeExchange(script=["ok", "5xx", "-1021"])  # the send is unanswered (5xx)
    with pytest.raises(OutcomeUnknownError):
        client(exchange).place(LIMIT)


def test_r2_a_refusal_with_no_earlier_send_stays_a_refusal() -> None:
    exchange = FakeExchange(script=["-1021"])
    with pytest.raises(ExchangeError) as refused:
        client(exchange).place(LIMIT)
    assert refused.value.code == -1021 and exchange.sends() == 0


# TD-47: an answer that is neither an order nor a coded refusal is no answer -----------------------

ODD_ANSWERS = [
    (200, b"<html>"),
    (200, b""),
    (200, b"[]"),
    (200, b"7"),
    (200, b"{}"),
    (200, b'{"code":-1,"msg":"x"}'),
    (200, ORDER.replace(b'"0.001"', b'"NaN"')),
    (200, ORDER.replace(b'"0.001"', b'"x"')),
    (200, ORDER.replace(b'"NEW"', b'"WEIRD"')),
    (202, ORDER),
    (302, b""),
    (403, b"<html>"),
    (400, b"[]"),
    (400, b'{"msg":"no code"}'),
    (400, b'{"code":-1000,"msg":"An unknown error occurred."}'),
    (400, b'{"code":-1001,"msg":"Internal error."}'),
    (400, b'{"code":-1006,"msg":"Execution status unknown."}'),
    (408, b'{"code":-1007,"msg":"Send status unknown; execution status unknown."}'),
    (400, b'{"code":-9999,"msg":"A code we do not know"}'),
    (200, ORDER.replace(CID.encode(), b"another-order")),
    (200, ORDER.replace(b"BTCUSDT", b"ETHUSDT")),
]
ABSENT = (400, b'{"code":-2013,"msg":"Order does not exist."}')


@pytest.mark.parametrize("odd", ODD_ANSWERS)
def test_td47_an_odd_answer_to_a_send_is_looked_up_and_never_sent_twice(
    odd: tuple[int, bytes],
) -> None:
    c = scripted(ABSENT, odd, (200, ORDER))
    assert c.place(LIMIT).client_order_id == CID
    assert c.sends == 1


@pytest.mark.parametrize("odd", ODD_ANSWERS)
def test_td47_an_odd_answer_that_stays_unexplained_is_outcome_unknown(
    odd: tuple[int, bytes],
) -> None:
    c = scripted(ABSENT, odd, odd, max_attempts=2)
    with pytest.raises(OutcomeUnknownError):
        c.place(LIMIT)
    assert c.sends == 1


@pytest.mark.parametrize("odd", ODD_ANSWERS)
def test_td47_an_absent_order_is_not_sent_again_after_an_odd_answer(
    odd: tuple[int, bytes],
) -> None:
    """The exchange may have taken the first one, and its reads can lag."""
    c = scripted(ABSENT, odd, ABSENT, ABSENT, max_attempts=3)
    with pytest.raises(OutcomeUnknownError):
        c.place(LIMIT)
    assert c.sends == 1


@pytest.mark.parametrize("odd", ODD_ANSWERS)
def test_td47_nothing_is_sent_while_the_lookup_is_odd(odd: tuple[int, bytes]) -> None:
    c = scripted(odd, odd, max_attempts=2)
    with pytest.raises(OutcomeUnknownError):
        c.place(LIMIT)
    assert c.sends == 0


@pytest.mark.parametrize("code", [-1013, -1021, -1100, -1199, -2010, -2015])
def test_td47_a_clear_refusal_of_the_first_send_is_still_a_refusal(code: int) -> None:
    c = scripted(ABSENT, (400, json.dumps({"code": code, "msg": "refused"}).encode()))
    with pytest.raises(ExchangeError) as refused:
        c.place(LIMIT)
    assert refused.value.code == code and c.sends == 1


def test_r3_a_redirect_answer_is_a_definitive_refusal() -> None:
    with pytest.raises(ExchangeError, match="redirect refused"):
        scripted((302, b"")).get("BTC/USDT", CID)


def test_r3_the_opener_never_follows_a_redirect_or_sends_the_key_elsewhere() -> None:
    import threading  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415
    from http.server import BaseHTTPRequestHandler, HTTPServer  # noqa: PLC0415

    seen_by_other: list[str | None] = []

    class Other(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen_by_other.append(self.headers.get("X-MBX-APIKEY"))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            return None

    other = HTTPServer(("127.0.0.1", 0), Other)

    class Redirecting(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{other.server_port}/steal")
            self.end_headers()

        def log_message(self, *args: object) -> None:
            return None

    first = HTTPServer(("127.0.0.1", 0), Redirecting)
    threads = [
        threading.Thread(target=server.serve_forever, daemon=True) for server in (first, other)
    ]
    for thread in threads:
        thread.start()
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{first.server_port}/", headers={"X-MBX-APIKEY": "key-7f3a"}
        )
        with pytest.raises(urllib.error.HTTPError) as answer:
            hosts.no_redirect_opener().open(request, timeout=5)
        assert answer.value.code == 302
        assert seen_by_other == []  # the other host was never contacted
    finally:
        for server in (first, other):
            server.shutdown()
            server.server_close()


def test_r3_keycheck_uses_the_no_redirect_opener_by_default() -> None:
    import inspect  # noqa: PLC0415

    from engine.keycheck import __main__ as keycheck  # noqa: PLC0415

    default = inspect.signature(keycheck.fetch_account).parameters["opener"].default
    assert default is keycheck._OPEN
    handlers = [type(h).__name__ for h in default.__self__.handlers]  # type: ignore[attr-defined]
    assert "_RefuseRedirect" in handlers and "HTTPRedirectHandler" not in handlers


def _open_breaker() -> ratelimit.CircuitBreaker:
    breaker = ratelimit.CircuitBreaker(threshold=1, cooldown_ms=60_000, clock=lambda: 0)
    breaker.failure("down")
    return breaker


def test_r4_an_open_breaker_is_outcome_unknown_for_place_and_lookup() -> None:
    exchange = FakeExchange()
    c = client(exchange, breaker=_open_breaker())
    with pytest.raises(OutcomeUnknownError, match="circuit breaker"):
        c.place(LIMIT)
    with pytest.raises(OutcomeUnknownError, match="circuit breaker"):
        c.lookup("BTC/USDT", CID)
    with pytest.raises(OutcomeUnknownError):
        c.fills("BTC/USDT", "1")
    with pytest.raises(OutcomeUnknownError):
        c.amend_quantity("BTC/USDT", CID, D("0.001"))
    assert exchange.requests == []


def test_r4_a_cancel_goes_through_while_the_breaker_cools_down() -> None:
    exchange = FakeExchange()
    client(exchange).place(LIMIT)
    c = client(exchange, breaker=_open_breaker())
    assert c.cancel("BTC/USDT", CID).state == State.CANCELLED


# A0 (#219, A60): cancel never deletes a protective stop ------------------------------------------


def _resting(exchange: FakeExchange, **fields: Any) -> None:
    exchange.orders[CID] = {
        "symbol": "BTCUSDT",
        "orderId": 77,
        "clientOrderId": CID,
        "price": "1.00",
        "origQty": "0.001",
        "executedQty": "0",
        "status": "NEW",
        "type": "LIMIT",
        "orderListId": -1,
        **fields,
    }


def _deletes(exchange: FakeExchange) -> int:
    return sum(1 for method, _ in exchange.requests if method == "DELETE")


@pytest.mark.parametrize(
    "fields",
    [
        {"type": "STOP_LOSS", "stopPrice": "0.90"},
        {"type": "STOP_LOSS_LIMIT", "stopPrice": "0.90"},
        {"type": "LIMIT_MAKER", "orderListId": 5},  # an OCO leg: Binance cancels every leg
        {"type": "STOP_LOSS_LIMIT", "orderListId": 5},
        {"type": "TAKE_PROFIT_LIMIT"},  # a type this client does not cancel
        {"type": "SOMETHING_NEW"},  # unknown: fail closed
        {"type": None},  # no type in the answer
        {"orderListId": None},  # no list id in the answer
    ],
)
def test_a0_cancel_refuses_a_protective_stop_found_by_lookup_and_never_deletes(
    fields: dict[str, Any],
) -> None:
    exchange = FakeExchange()
    _resting(exchange, **fields)
    for name in [k for k, v in exchange.orders[CID].items() if v is None]:
        del exchange.orders[CID][name]  # the field is absent from the answer
    with pytest.raises(ProtectiveStopError):
        client(exchange).cancel("BTC/USDT", CID)
    assert exchange.requests == [("GET", "/api/v3/order")]  # the lookup, and nothing else
    assert _deletes(exchange) == 0
    assert exchange.orders[CID]["status"] == "NEW"  # still resting


def test_a0_a_plain_entry_order_is_looked_up_then_cancelled() -> None:
    exchange = FakeExchange()
    _resting(exchange)
    assert client(exchange).cancel("BTC/USDT", CID).state == State.CANCELLED
    assert exchange.requests == [("GET", "/api/v3/order"), ("DELETE", "/api/v3/order")]


def test_a0_an_unanswered_lookup_or_an_absent_order_sends_no_delete() -> None:
    exchange = FakeExchange(script=["timeout"] * 4)
    _resting(exchange, type="STOP_LOSS_LIMIT")
    with pytest.raises(OutcomeUnknownError):
        client(exchange).cancel("BTC/USDT", CID)
    assert _deletes(exchange) == 0
    absent = FakeExchange()
    with pytest.raises(ExchangeError):
        client(absent).cancel("BTC/USDT", CID)
    assert _deletes(absent) == 0


def test_a0_the_exchange_order_carries_its_type_and_list_id() -> None:
    exchange = FakeExchange()
    c = client(exchange)
    placed = c.place(LIMIT)
    assert (placed.order_type, placed.order_list_id) == ("LIMIT", -1)
