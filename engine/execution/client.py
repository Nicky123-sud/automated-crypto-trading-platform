"""A signed Binance Spot **Testnet** client for our own orders (S4-10; FR-19, NEW-6, NFR-05).

Built on the standard library like ``engine.keycheck`` (no CCXT, no new dependency): the client
needs five endpoints, and owning the transport lets the retry rules below be exact and tested.

**Lookup before every send.** :meth:`TestnetClient.place` asks the exchange for the client order
id first (``GET /api/v3/order?origClientOrderId=``) and sends only when the order is confirmed
absent. **One call sends at most once** (TD-50). After a send whose outcome is unknown (timeout,
connection error, 5xx, 429/418, an unreadable answer) the order is only looked up: the exchange may
still take the request for ``recvWindow``, and its reads can lag, so "absent" is no proof. A retry,
a duplicate request or a restart re-finds the order instead of placing a second one. When the
attempts run out, :class:`OutcomeUnknownError` tells the caller to reconcile later; it never
guesses. No send starts later than :data:`SEND_WITHIN_MS` after the call began, so whoever finds
the order absent :data:`TAKEN_BY_MS` after that knows that it will never exist.

**Safety.** The base URL is fixed to the testnet and re-checked on every request
(``hosts.require_allowed``); there is no way to point this at production. Keys come from the
environment, pass ``tradecore.keycheck`` first (refusing withdrawal, transfer or margin
permission) and are never logged or put in an exception: errors carry the exception type or the
exchange's own code and message, never the signed URL. Pairs are the three of A30; spot only.
Quantities and prices are Decimal, sent as their exact text (NEW-6).
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Final, Literal
from urllib.parse import urlencode

from engine.execution.hosts import TESTNET_BASE, no_redirect_opener, require_allowed
from engine.execution.order_ids import BINANCE_PATTERN
from engine.execution.ratelimit import (
    DEFAULT_SOFT_WEIGHT,
    Backoff,
    CircuitBreaker,
    CircuitOpenError,
    retry_after_ms,
    weight_pause_ms,
)
from engine.execution.states import State, from_binance
from tradecore.keycheck import check_testnet_key

__all__ = [
    "PAIRS",
    "ExchangeError",
    "ExchangeFill",
    "ExchangeOrder",
    "ExchangeTrade",
    "KeyRefusedError",
    "NotOnExchangeError",
    "OrderRequest",
    "OutcomeUnknownError",
    "ProtectiveStopError",
    "Response",
    "TestnetClient",
    "TransportError",
    "urllib_transport",
]

PAIRS: Final = {"BTC/USDT": "BTCUSDT", "ETH/USDT": "ETHUSDT", "BNB/USDT": "BNBUSDT"}  # A30
KEY_VAR: Final = "BINANCE_TESTNET_API_KEY"
SECRET_VAR: Final = "BINANCE_TESTNET_API_SECRET"  # noqa: S105 - the name of a variable
ORDER_DOES_NOT_EXIST: Final = -2013
UNKNOWN_ORDER_ON_CANCEL: Final = -2011
DUPLICATE_ORDER_MESSAGE: Final = "Duplicate order sent."
# A0 (#219, A60): cancel is for entry orders. A protective stop (or any order in an order list,
# whose legs Binance cancels together) is never cancelled here; nor is a type this client does
# not know (fail closed).
PROTECTIVE_STOP_TYPES: Final = frozenset({"STOP_LOSS", "STOP_LOSS_LIMIT"})
CANCELLABLE_TYPES: Final = frozenset({"LIMIT", "LIMIT_MAKER", "MARKET"})
NOT_IN_A_LIST: Final = -1
TIMEOUT_SECONDS: Final = 10
RECV_WINDOW_MS: Final = 5000
SEND_WITHIN_MS: Final = 60_000  # a call that has waited longer (rate limits) sends nothing
# When an order is certain to have been taken or not, from the start of its call: the last send,
# the request's timeout, the receive window, and 45 s for lagging reads and clocks.
TAKEN_BY_MS: Final = SEND_WITHIN_MS + TIMEOUT_SECONDS * 1000 + RECV_WINDOW_MS + 45_000

Side = Literal["buy", "sell"]
OrderType = Literal["limit", "market"]


@dataclass(frozen=True)
class Response:
    status: int
    headers: Mapping[str, str]
    body: bytes


class TransportError(OSError):
    """No whole answer (timeout, connection reset, cut short): whether the request took effect is
    unknown."""


Transport = Callable[[str, str, Mapping[str, str], int], Response]
# R3: redirects are never followed (a 3xx comes back as an answer and is refused), so the key
# header can never be sent to another host.
_OPENER = no_redirect_opener()


def urllib_transport(method: str, url: str, headers: Mapping[str, str], timeout: int) -> Response:
    request = urllib.request.Request(  # noqa: S310 - the URL passed hosts.require_allowed
        require_allowed(url), method=method, headers=dict(headers)
    )
    try:
        try:
            with _OPENER.open(request, timeout=timeout) as answer:
                return Response(answer.status, dict(answer.headers.items()), answer.read())
        except urllib.error.HTTPError as error:
            return Response(error.code, dict(error.headers.items()), error.read())
    except (OSError, http.client.HTTPException) as error:
        # No answer, or one cut short (HTTPException is not an OSError), also while reading an
        # error answer. The message can contain the signed URL: keep only the type.
        raise TransportError(type(error).__name__) from None


class ExchangeError(RuntimeError):
    """A definitive answer from the exchange (4xx with a code): the request did not take effect."""

    def __init__(self, status: int, code: int | None, message: str) -> None:
        super().__init__(f"exchange refused ({status}, code {code}): {message}")
        self.status, self.code, self.message = status, code, message


class NotOnExchangeError(ExchangeError):
    """A cancel's first lookup: the exchange confirms it has no such order. No DELETE was sent."""


class OutcomeUnknownError(RuntimeError):
    """Every attempt ended without a definitive answer; reconcile by client order id later."""


class ProtectiveStopError(PermissionError):
    """A cancel refused before any DELETE: the order is a protective stop, part of an order list,
    or of a type this client does not know (A0, #219)."""


class KeyRefusedError(PermissionError):
    """The testnet key is missing, unreadable, or has a permission it must not have."""


class _UnansweredError(Exception):
    def __init__(self, delay_ms: int | None = None) -> None:
        super().__init__("no definitive answer")
        self.delay_ms = delay_ms


@dataclass(frozen=True)
class OrderRequest:
    pair: str
    side: Side
    order_type: OrderType
    quantity: Decimal
    client_order_id: str
    price: Decimal | None = None

    def __post_init__(self) -> None:
        if self.pair not in PAIRS:
            raise ValueError(f"{self.pair}: only {sorted(PAIRS)} (A30)")
        if self.side not in ("buy", "sell") or self.order_type not in ("limit", "market"):
            raise ValueError("side is buy or sell; type is limit or market (spot only)")
        for name, value in (("quantity", self.quantity), ("price", self.price)):
            if value is not None and (
                not isinstance(value, Decimal) or not value.is_finite() or value <= 0
            ):
                raise ValueError(f"{name} must be a positive, finite Decimal")
        if (self.order_type == "limit") != (self.price is not None):
            raise ValueError("a limit order has a price; a market order has none")
        if not BINANCE_PATTERN.fullmatch(self.client_order_id):
            raise ValueError("client_order_id is not a valid Binance client order id")


@dataclass(frozen=True)
class ExchangeOrder:
    client_order_id: str
    exchange_order_id: str
    pair: str
    state: State
    status: str  # the exchange's own status text
    quantity: Decimal
    filled: Decimal
    price: Decimal | None
    order_type: str = ""  # the exchange's own type text; "" when the answer had none
    order_list_id: int | None = None  # -1 when not in an order list; None when not given


@dataclass(frozen=True)
class ExchangeFill:
    trade_id: str
    quantity: Decimal
    price: Decimal
    fee: Decimal
    fee_asset: str
    at: datetime


@dataclass(frozen=True)
class ExchangeTrade:
    """One trade of the account on a pair, as the reconciler sees it (S4-12)."""

    pair: str
    trade_id: str
    exchange_order_id: str
    at: datetime


def _at_ms(raw: object) -> datetime:
    """An exchange timestamp in milliseconds, exactly (integer arithmetic, no float)."""
    if isinstance(raw, bool) or not isinstance(raw, int | str):
        raise ValueError("time: unexpected type")
    ms = int(raw)
    if ms < 0:
        raise ValueError("time: negative")
    return datetime.fromtimestamp(ms // 1000, tz=UTC) + timedelta(milliseconds=ms % 1000)


def _text(value: Decimal) -> str:
    return format(value, "f")


def _decimal(raw: object, name: str) -> Decimal:
    if isinstance(raw, bool) or not isinstance(raw, str | int | Decimal):
        raise ValueError(f"{name}: unexpected type")
    value = Decimal(str(raw))
    if not value.is_finite():
        raise ValueError(f"{name}: not finite")
    return value


def _pair_of(symbol: str) -> str:
    for pair, exchange_symbol in PAIRS.items():
        if exchange_symbol == symbol:
            return pair
    raise ValueError(f"unexpected symbol {symbol!r}")


def _order(body: Mapping[str, Any]) -> ExchangeOrder:
    price = _decimal(body.get("price", "0"), "price")
    list_id = body.get("orderListId")
    return ExchangeOrder(
        client_order_id=str(body["clientOrderId"]),
        exchange_order_id=str(body["orderId"]),
        pair=_pair_of(str(body["symbol"])),
        state=from_binance(str(body["status"])),
        status=str(body["status"]),
        quantity=_decimal(body["origQty"], "origQty"),
        filled=_decimal(body["executedQty"], "executedQty"),
        price=price if price > 0 else None,
        order_type=str(body.get("type", "")),
        order_list_id=list_id
        if isinstance(list_id, int) and not isinstance(list_id, bool)
        else None,
    )


def require_cancellable(order: ExchangeOrder) -> None:
    """Refuse to cancel anything but a plain entry order (A0): checked on a fresh lookup."""
    if order.order_type in PROTECTIVE_STOP_TYPES:
        raise ProtectiveStopError("a protective stop is never cancelled here")
    if order.order_list_id != NOT_IN_A_LIST:
        raise ProtectiveStopError("an order in an order list (or of unknown list) is not cancelled")
    if order.order_type not in CANCELLABLE_TYPES:
        raise ProtectiveStopError("an order of unknown type is not cancelled (fail closed)")


def _json(response: Response) -> Any:
    try:
        return json.loads(response.body, parse_float=Decimal)
    except (ValueError, RecursionError):  # RecursionError: absurdly deep nesting
        raise ExchangeError(response.status, None, "unreadable answer") from None


# What reading an answer of the wrong form raises (:func:`_json`, :func:`_order`).
_UNREADABLE: Final = (
    ExchangeError,
    KeyError,
    TypeError,
    ValueError,
    ArithmeticError,
    AttributeError,
)


# The codes that say the order was not taken (Binance errors.md, read 25 Dec 2026). Any other code
# is not proof: -1006 and -1007 mean "execution status unknown", and a code we do not know may too.
_CLEAR_REFUSALS: Final = frozenset(
    {-1002, -1013, -1014, -1015, -1018, -1020, -1021, -1022, *range(-1199, -1099)}
    | {-2010, -2014, -2015, -2016, -2039}
)


def _refused(error: BaseException) -> bool:
    """The exchange clearly refused the request."""
    return (
        isinstance(error, ExchangeError)
        and error.code in _CLEAR_REFUSALS
        and error.message != DUPLICATE_ORDER_MESSAGE  # -2010, but the order exists
    )


def _ours(order: ExchangeOrder, request: OrderRequest) -> ExchangeOrder:
    if (order.client_order_id, order.pair) != (request.client_order_id, request.pair):
        raise ValueError("the answer names another order")
    return order


def _refusal(response: Response) -> ExchangeError:
    body = _json(response)
    if isinstance(body, dict):
        code = body.get("code")
        return ExchangeError(
            response.status, code if isinstance(code, int) else None, str(body.get("msg", ""))
        )
    return ExchangeError(response.status, None, "unexpected answer")


def _wall_ms() -> int:
    return time.time_ns() // 1_000_000


def _sleep_ms(ms: int) -> None:
    time.sleep(ms / 1000)  # time.sleep takes seconds; a delay, never an amount


@dataclass
class TestnetClient:
    key: str = field(repr=False)
    secret: str = field(repr=False)
    transport: Transport = urllib_transport
    clock_ms: Callable[[], int] = _wall_ms
    sleep_ms: Callable[[int], None] = _sleep_ms
    backoff: Backoff = field(default_factory=Backoff)
    breaker: CircuitBreaker = field(default_factory=CircuitBreaker)
    max_attempts: int = 4
    soft_weight: int = DEFAULT_SOFT_WEIGHT
    sends: int = 0  # order-creating requests actually sent (evidence for the duplicate tests)
    _uncertain: bool = field(default=False, repr=False)

    __test__ = False  # not a pytest test class, despite the name

    def __post_init__(self) -> None:
        if not self.key or not self.secret:
            raise KeyRefusedError("a testnet key and secret are required")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        account: Callable[[str, str], Mapping[str, object]] | None = None,
        **kwargs: Any,
    ) -> TestnetClient:
        """Read the testnet key from the environment and refuse it unless keycheck accepts it."""
        source = os.environ if env is None else env
        key, secret = source.get(KEY_VAR, ""), source.get(SECRET_VAR, "")
        if not key or not secret:
            raise KeyRefusedError("set the testnet key variables on the owner's machine")
        if account is None:
            from engine.keycheck.__main__ import fetch_account  # noqa: PLC0415

            account = fetch_account
        try:
            permissions = account(key, secret)
        except (urllib.error.URLError, OSError, ValueError) as error:
            raise KeyRefusedError(
                f"permissions could not be read ({type(error).__name__})"
            ) from None
        verdict = check_testnet_key(permissions)
        if not verdict.accepted:
            raise KeyRefusedError("; ".join(verdict.reasons))
        return cls(key, secret, **kwargs)

    # Transport ------------------------------------------------------------------------------

    def _signed_url(self, path: str, params: Mapping[str, str]) -> str:
        query = urlencode(
            {**params, "timestamp": str(self.clock_ms()), "recvWindow": str(RECV_WINDOW_MS)}
        )
        signature = hmac.new(self.secret.encode(), query.encode(), hashlib.sha256).hexdigest()
        return require_allowed(f"{TESTNET_BASE}{path}?{query}&signature={signature}")

    def _call(
        self,
        method: str,
        path: str,
        params: Mapping[str, str],
        *,
        bypass_breaker: bool = False,
        signed: bool = True,
    ) -> Response:
        """One request. Raises :class:`_UnansweredError` when the outcome is not definitive.

        ``bypass_breaker`` skips the breaker's cool-down (R4: a cancel reduces exposure); the
        call's result still counts towards it.
        """
        if not bypass_breaker:
            self.breaker.before_call()
        url = (
            self._signed_url(path, params)
            if signed
            else require_allowed(f"{TESTNET_BASE}{path}?{urlencode(params)}")
        )
        try:
            response = self.transport(method, url, {"X-MBX-APIKEY": self.key}, TIMEOUT_SECONDS)
        except TransportError as error:
            self.breaker.failure(f"transport: {error}")
            raise _UnansweredError from None
        pause = weight_pause_ms(response.headers, self.clock_ms(), self.soft_weight)
        if pause:
            self.sleep_ms(pause)
        if response.status in (418, 429):
            self.breaker.failure(f"rate limited ({response.status})")
            raise _UnansweredError(retry_after_ms(response.headers, self.backoff.cap_ms))
        if response.status >= 500:
            self.breaker.failure(f"server error ({response.status})")
            raise _UnansweredError
        self.breaker.success()
        if 300 <= response.status < 400:  # R3: a redirect is a definitive refusal, never followed
            raise ExchangeError(response.status, None, "redirect refused")
        return response

    def _wait(self, attempt: int, unanswered: _UnansweredError | None) -> None:
        if unanswered is not None and unanswered.delay_ms is not None:
            self.sleep_ms(unanswered.delay_ms)
        else:
            self.sleep_ms(self.backoff.delay_ms(attempt))

    # Endpoints ------------------------------------------------------------------------------

    def get(
        self, pair: str, client_order_id: str, *, bypass_breaker: bool = False
    ) -> ExchangeOrder | None:
        """The order by client id; None only when the exchange confirms it does not exist."""
        response = self._call(
            "GET",
            "/api/v3/order",
            {"symbol": PAIRS[pair], "origClientOrderId": client_order_id},
            bypass_breaker=bypass_breaker,
        )
        if response.status == 200:
            return _order(_json(response))
        refusal = _refusal(response)
        if refusal.code == ORDER_DOES_NOT_EXIST:
            return None
        raise refusal

    def lookup(
        self, pair: str, client_order_id: str, *, bypass_breaker: bool = False
    ) -> ExchangeOrder | None:
        """:meth:`get`, retried; raises :class:`OutcomeUnknownError` if it never answers or the
        circuit breaker is open (R4)."""
        last: _UnansweredError | None = None
        for attempt in range(self.max_attempts):
            if attempt:
                self._wait(attempt, last)
            try:
                return self.get(pair, client_order_id, bypass_breaker=bypass_breaker)
            except _UnansweredError as unanswered:
                last = unanswered
            except CircuitOpenError:
                raise OutcomeUnknownError("the circuit breaker is open; reconcile later") from None
        raise OutcomeUnknownError("the order could not be looked up; reconcile later")

    def place(self, request: OrderRequest) -> ExchangeOrder:
        """Send ``request`` at most once: look up, send only if confirmed absent, then look up.

        R2: once a send went out without a definitive answer, the order may exist. A later
        definitive refusal (other than "does not exist" on the lookup) then raises
        :class:`OutcomeUnknownError`, never :class:`ExchangeError`, so the caller leaves the
        order ``new`` for reconcile and never records it as rejected. TD-47: an answer that is
        neither our order nor a clear refusal (:data:`_CLEAR_REFUSALS`) says nothing: on the
        lookup nothing is sent; on the send the order may have been taken. TD-50: after any send
        without a clear refusal the order is only looked up, never sent again. R4: an open
        circuit breaker also raises :class:`OutcomeUnknownError`.
        """
        self._uncertain = False  # set once a send goes out and its outcome is unknown
        try:
            return self._place(request)
        except CircuitOpenError:
            raise OutcomeUnknownError("the circuit breaker is open; reconcile later") from None
        except ExchangeError:
            if self._uncertain:
                raise OutcomeUnknownError(
                    "refused after a send with no answer; the order may exist; reconcile later"
                ) from None
            raise

    def _place(self, request: OrderRequest) -> ExchangeOrder:
        last: _UnansweredError | None = None
        sent = False
        began = self.clock_ms()
        for attempt in range(self.max_attempts):
            if attempt:
                self._wait(attempt, last)
            try:
                found = self.get(request.pair, request.client_order_id)
                if found is not None:
                    return _ours(found, request)
            except _UnansweredError as unanswered:
                last = unanswered
                continue  # no confirmed absence: never send
            except _UNREADABLE as unreadable:
                if _refused(unreadable):
                    raise
                last = None
                continue  # something answered, perhaps our order: never send
            if sent or self.clock_ms() - began > SEND_WITHIN_MS:
                last = None
                continue
            params = {
                "symbol": PAIRS[request.pair],
                "side": request.side.upper(),
                "type": request.order_type.upper(),
                "quantity": _text(request.quantity),
                "newClientOrderId": request.client_order_id,
                "newOrderRespType": "RESULT",
            }
            if request.price is not None:
                params |= {"price": _text(request.price), "timeInForce": "GTC"}
            self.sends += 1
            sent = self._uncertain = True  # until this send is clearly refused
            try:
                response = self._call("POST", "/api/v3/order", params)
                if response.status == 200:
                    return _ours(_order(_json(response)), request)
                raise _refusal(response)
            except _UnansweredError as unanswered:
                last = unanswered
            except _UNREADABLE as unreadable:
                if _refused(unreadable):
                    self._uncertain = False
                    raise
                last = None
        raise OutcomeUnknownError("no definitive answer after every attempt; reconcile later")

    def cancel(self, pair: str, client_order_id: str) -> ExchangeOrder:
        """Cancel an entry order by client id; the order's state afterwards (it may have filled).

        A0 (#219): the order is looked up first, and nothing is deleted unless that lookup
        answers and shows a plain entry order (:func:`require_cancellable`). A protective stop,
        an order in an order list, an unknown type, an absent order or an unanswered lookup is
        refused with no DELETE sent.
        """
        found = self.lookup(pair, client_order_id, bypass_breaker=True)
        if found is None:
            raise NotOnExchangeError(400, ORDER_DOES_NOT_EXIST, "no such order")
        require_cancellable(found)
        for attempt in range(self.max_attempts):
            if attempt:
                self._wait(attempt, None)
            try:
                response = self._call(
                    "DELETE",
                    "/api/v3/order",
                    {"symbol": PAIRS[pair], "origClientOrderId": client_order_id},
                    bypass_breaker=True,  # R4: a cancel reduces exposure; no cool-down for it
                )
            except _UnansweredError:
                continue
            if response.status == 200:
                return _order(_json(response))
            refusal = _refusal(response)
            if refusal.code != UNKNOWN_ORDER_ON_CANCEL:
                raise refusal
            break  # not cancellable: already done, or absent; the lookup says which
        found = self.lookup(pair, client_order_id, bypass_breaker=True)
        if found is None:
            raise ExchangeError(400, ORDER_DOES_NOT_EXIST, "no such order")
        return found

    def amend_quantity(self, pair: str, client_order_id: str, quantity: Decimal) -> ExchangeOrder:
        """Reduce an open order's quantity, keeping its queue priority (``keepPriority``)."""
        if not isinstance(quantity, Decimal) or not quantity.is_finite() or quantity <= 0:
            raise ValueError("quantity must be a positive, finite Decimal")
        try:
            response = self._call(
                "PUT",
                "/api/v3/order/amend/keepPriority",
                {
                    "symbol": PAIRS[pair],
                    "origClientOrderId": client_order_id,
                    "newQty": _text(quantity),
                },
            )
        except _UnansweredError:
            response = None
        except CircuitOpenError:
            raise OutcomeUnknownError("the circuit breaker is open; reconcile later") from None
        if response is not None and response.status != 200:
            raise _refusal(response)
        found = self.lookup(pair, client_order_id)  # the amended state, read back
        if found is None:
            raise ExchangeError(400, ORDER_DOES_NOT_EXIST, "no such order")
        return found

    def fills(self, pair: str, exchange_order_id: str) -> Sequence[ExchangeFill]:
        """The trades of one order (partial fills included)."""
        try:
            response = self._call(
                "GET", "/api/v3/myTrades", {"symbol": PAIRS[pair], "orderId": exchange_order_id}
            )
        except (_UnansweredError, CircuitOpenError):
            raise OutcomeUnknownError("fills could not be read; reconcile later") from None
        if response.status != 200:
            raise _refusal(response)
        body = _json(response)
        if not isinstance(body, list):
            raise ExchangeError(response.status, None, "unexpected trades answer")
        return [
            ExchangeFill(
                trade_id=str(item["id"]),
                quantity=_decimal(item["qty"], "qty"),
                price=_decimal(item["price"], "price"),
                fee=_decimal(item["commission"], "commission"),
                fee_asset=str(item["commissionAsset"]),
                at=_at_ms(item["time"]),
            )
            for item in body
        ]

    # Read-only views for the reconciler (S4-12, ADR-011): it never places, amends or cancels.

    def _read(self, path: str, params: Mapping[str, str], *, signed: bool = True) -> Any:
        """A GET, retried; :class:`OutcomeUnknownError` if it never answers (the run is stale)."""
        last: _UnansweredError | None = None
        for attempt in range(self.max_attempts):
            if attempt:
                self._wait(attempt, last)
            try:
                response = self._call("GET", path, params, signed=signed)
            except _UnansweredError as unanswered:
                last = unanswered
                continue
            except CircuitOpenError:
                raise OutcomeUnknownError("the circuit breaker is open; reconcile later") from None
            if response.status != 200:
                raise _refusal(response)
            return _json(response)
        raise OutcomeUnknownError(f"{path} could not be read; reconcile later")

    def open_orders(self, pair: str) -> Sequence[ExchangeOrder]:
        """The account's open orders on one pair (of A30)."""
        body = self._read("/api/v3/openOrders", {"symbol": PAIRS[pair]})
        if not isinstance(body, list):
            raise ExchangeError(200, None, "unexpected open orders answer")
        return [_order(item) for item in body]

    def balances(self) -> dict[str, Decimal]:
        """Each asset's total (free plus locked), exactly as the exchange reports it."""
        body = self._read("/api/v3/account", {"omitZeroBalances": "false"})
        if not isinstance(body, dict) or not isinstance(body.get("balances"), list):
            raise ExchangeError(200, None, "unexpected account answer")
        out: dict[str, Decimal] = {}
        for item in body["balances"]:
            asset = str(item["asset"])
            if asset in out:
                raise ExchangeError(200, None, "an asset was reported twice")
            out[asset] = _decimal(item["free"], "free") + _decimal(item["locked"], "locked")
        return out

    def free_balance(self, asset: str) -> Decimal:
        """One asset's **free** balance (S4-13: a sweep never counts what an open order holds).
        Zero when the exchange does not list the asset."""
        body = self._read("/api/v3/account", {"omitZeroBalances": "false"})
        if not isinstance(body, dict) or not isinstance(body.get("balances"), list):
            raise ExchangeError(200, None, "unexpected account answer")
        free = [_decimal(i["free"], "free") for i in body["balances"] if i["asset"] == asset]
        if len(free) > 1:
            raise ExchangeError(200, None, "an asset was reported twice")
        return free[0] if free else Decimal(0)

    def step_sizes(self) -> dict[str, Decimal]:
        """Each pair's quantity step (``LOT_SIZE.stepSize``), the R5a tolerance for its base."""
        symbols = json.dumps(sorted(PAIRS.values()), separators=(",", ":"))
        body = self._read("/api/v3/exchangeInfo", {"symbols": symbols}, signed=False)
        if not isinstance(body, dict) or not isinstance(body.get("symbols"), list):
            raise ExchangeError(200, None, "unexpected exchange info answer")
        out: dict[str, Decimal] = {}
        for item in body["symbols"]:
            steps = [f for f in item.get("filters", []) if f.get("filterType") == "LOT_SIZE"]
            if len(steps) != 1:
                raise ExchangeError(200, None, "no single LOT_SIZE filter")
            step = _decimal(steps[0]["stepSize"], "stepSize")
            if step <= 0:
                raise ExchangeError(200, None, "a step size must be positive")
            out[_pair_of(str(item["symbol"]))] = step
        if set(out) != set(PAIRS):
            raise ExchangeError(200, None, "step sizes missing for a pair")
        return out

    def trades(self, pair: str, since: datetime) -> Sequence[ExchangeTrade]:
        """The account's trades on one pair from ``since`` (inclusive), with their order ids."""
        start_ms = int((since - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1))
        body = self._read(
            "/api/v3/myTrades", {"symbol": PAIRS[pair], "startTime": str(max(start_ms, 0))}
        )
        if not isinstance(body, list):
            raise ExchangeError(200, None, "unexpected trades answer")
        return [
            ExchangeTrade(
                pair=pair,
                trade_id=str(item["id"]),
                exchange_order_id=str(item["orderId"]),
                at=_at_ms(item["time"]),
            )
            for item in body
        ]
