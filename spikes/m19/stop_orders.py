"""M19 spike (S1-11, CO-8a): how the Binance Spot Testnet handles exchange-side stop orders.

  python spikes/m19/stop_orders.py info                      # public, no key: order types, filters
  python spikes/m19/stop_orders.py check [--baseline FILE]   # read-only, testnet key
  python spikes/m19/stop_orders.py probe --case T1,T4,T2,T3,T6,T7   # owner only, authorised cases

Hardened as CO-8a section 12 requires. ``probe`` runs only the case IDs given (CO-8a section 6),
always in the section 6 order, on BTCUSDT, with a fixed 20 USDT buy, at most 8 order placements and
one cancel-replace. Every request is checked before a socket opens: the host must be the testnet
(``ALLOWED_HOSTS``), the method and path must be one of eight pairs (``ROUTES``) and every
parameter must be allowed for that route and order type. Redirects are never followed. Client
order IDs are ``m19-<run>-<case>``, unique per run. The ``finally`` path cancels every open order of
the run, sells the BTC gained back and checks ``openOrders``; if it cannot, the exit code is 2 and
a ``CLEANUP REQUIRED`` line lists the client IDs. The output keeps only allowlisted fields: never an
exchange order ID, other account fields or the key.

Exit codes: 0 every requested case ran; 1 refused, stopped or a usage error (cleanup succeeded);
2 CLEANUP REQUIRED.

The key is read from ``BINANCE_TESTNET_API_KEY`` and ``BINANCE_TESTNET_API_SECRET`` for one
session, and never written, printed or logged. Nothing here runs in CI: the tests use a mocked
transport. This script is not on the trading path and nothing imports it (ADR-014).
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_DOWN, Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Final, NoReturn
from urllib.parse import urlencode, urlsplit

HOST: Final = "testnet.binance.vision"
BASE: Final = f"https://{HOST}"
# The same allowlist as engine.execution.hosts.ALLOWED_HOSTS (a test pins the two together).
ALLOWED_HOSTS: Final = frozenset({"testnet.binance.vision"})
SYMBOL: Final = "BTCUSDT"
BASE_ASSET: Final = "BTC"
QUOTE_ASSET: Final = "USDT"
QUOTE_QTY: Final = "20"  # USDT per buy (CO-8a section 3); a constant, never an argument
MAX_PLACEMENTS: Final = 8  # POST /api/v3/order calls per run (CO-8a section 9)
MAX_CANCEL_REPLACE: Final = 1
MIN_FREE_USDT: Final = Decimal("30")  # P2 (CO-8a section 9)
RECV_WINDOW: Final = "5000"
TIMEOUT_S: Final = 10
KEY_ENV: Final = "BINANCE_TESTNET_API_KEY"
SECRET_ENV: Final = "BINANCE_TESTNET_API_SECRET"  # noqa: S105 - a variable name, not a secret

ORDER: Final = "/api/v3/order"
CANCEL_REPLACE: Final = "/api/v3/order/cancelReplace"
PUBLIC_ROUTES: Final = frozenset({("GET", "/api/v3/exchangeInfo"), ("GET", "/api/v3/ticker/price")})
# Method and path pairs (CO-8a section 11.2) and the parameters each may carry. POST ORDER is
# checked per side and type in ORDER_TYPES. Signing adds timestamp, recvWindow and signature.
ROUTES: Final[Mapping[tuple[str, str], frozenset[str] | None]] = {
    ("GET", "/api/v3/exchangeInfo"): frozenset({"symbol"}),
    ("GET", "/api/v3/ticker/price"): frozenset({"symbol"}),
    ("GET", "/api/v3/account"): frozenset(),
    ("GET", "/api/v3/openOrders"): frozenset({"symbol"}),
    ("GET", ORDER): frozenset({"symbol", "origClientOrderId"}),
    ("DELETE", ORDER): frozenset({"symbol", "origClientOrderId"}),
    ("POST", ORDER): None,
    ("POST", CANCEL_REPLACE): frozenset(
        {
            "symbol",
            "side",
            "type",
            "timeInForce",
            "quantity",
            "stopPrice",
            "price",
            "cancelReplaceMode",
            "cancelOrigClientOrderId",
            "newClientOrderId",
        }
    ),
}
ORDER_TYPES: Final[Mapping[tuple[str, str], frozenset[str]]] = {
    ("BUY", "MARKET"): frozenset({"symbol", "side", "type", "quoteOrderQty", "newClientOrderId"}),
    ("SELL", "MARKET"): frozenset({"symbol", "side", "type", "quantity", "newClientOrderId"}),
    ("SELL", "STOP_LOSS_LIMIT"): frozenset(
        {
            "symbol",
            "side",
            "type",
            "timeInForce",
            "quantity",
            "stopPrice",
            "price",
            "newClientOrderId",
        }
    ),
}
# A key or secret is visible ASCII only: a CR, LF, space or control character would reach the
# X-MBX-APIKEY header, and http.client's "invalid header value" error quotes the value.
KEY_CHARS_RE: Final = re.compile(r"[\x21-\x7e]{1,256}")
# The only refusals a case may tolerate (CO-8a section 6): HTTP 400, the code and the message.
# T4: the venue may word the immediate-trigger refusal either way.
T4_REFUSALS: Final = (
    (-2010, "Order would trigger immediately."),
    (-2010, "Stop price would trigger immediately."),
)
T8_REFUSAL: Final = (-2010, "Duplicate order sent.")
UNKNOWN_ORDER: Final = (-2011, "Unknown order sent.")
# What the venue may report for a stop that triggered before T6's first cancel (section 10).
TRIGGERED_STATUSES: Final = frozenset({"PARTIALLY_FILLED", "FILLED"})
CLIENT_ID_PARAMS: Final = ("newClientOrderId", "origClientOrderId", "cancelOrigClientOrderId")
# m19-<UTC YYYYMMDDHHMMSS><4 hex>-<case>; at most 26 characters (Binance allows 36).
CLIENT_ID_RE: Final = re.compile(r"^m19-\d{14}[0-9a-f]{4}-(T1|T2|T4|T5|T7|T9b|T9s|T9x|R2)$")

# Cases (CO-8a section 6): the order they always run in, what each needs, and the stop prices.
CASES: Final = ("T1", "T4", "T2", "T3", "T8", "T5", "T6", "T7", "T9")
NEEDS: Final[Mapping[str, frozenset[str]]] = {
    "T1": frozenset(),
    "T4": frozenset({"T1"}),
    "T2": frozenset({"T1"}),
    "T3": frozenset({"T1", "T2"}),
    "T8": frozenset({"T1", "T2"}),
    "T5": frozenset({"T1", "T2"}),
    "T6": frozenset({"T1", "T2"}),
    "T7": frozenset({"T1"}),
    "T9": frozenset({"T1", "T7"}),
}
# A case that leaves coins or a resting order needs the case that undoes it in the same set.
UNDONE_BY: Final[Mapping[str, str]] = {"T1": "T7", "T2": "T6"}
FACTORS: Final[Mapping[str, tuple[Decimal, Decimal]]] = {  # (stop, limit) x last price
    "T4": (Decimal("1.005"), Decimal("1.004")),
    "T2": (Decimal("0.995"), Decimal("0.994")),
    "T5": (Decimal("0.990"), Decimal("0.989")),
    "T9": (Decimal("0.999"), Decimal("0.998")),
}
FACTOR_CASE: Final[Mapping[str, str]] = {"T4": "T4", "T2": "T2", "T8": "T2", "T5": "T5", "T9": "T9"}
QUERY_WAITS_S: Final = (3, 3, 4)  # uncertain status: up to 3 queries over 10 s (section 10)
T9_POLL_S: Final = 30
T9_POLLS: Final = 30  # 15 minutes
UNCERTAIN_CODES: Final = frozenset({-1006, -1007})  # "execution status unknown"
OPEN_STATUSES: Final = frozenset({"NEW", "PARTIALLY_FILLED", "PENDING_NEW"})

# Fields that may appear in the output (CO-8a section 12, fix 10); everything else is dropped.
SAFE_KEYS: Final = frozenset(
    {
        "status",
        "type",
        "side",
        "timeInForce",
        "price",
        "stopPrice",
        "origQty",
        "executedQty",
        "cummulativeQuoteQty",
        "fills",
        "qty",
        "commission",
        "commissionAsset",
        "clientOrderId",
        "origClientOrderId",
        "cancelResult",
        "newOrderResult",
        "cancelResponse",
        "newOrderResponse",
        "code",
        "msg",
        "data",
    }
)

Transport = Callable[[str, str, Mapping[str, str]], tuple[int, bytes]]
Sleep = Callable[[int], None]


class ProbeError(Exception):
    """Base class: every failure the probe raises carries a message safe to print."""


class GuardError(ProbeError):
    """A request this script refuses to send (host, route, parameter, cap or client ID)."""


class RedirectError(ProbeError):
    """A 3xx answer: the run stops and the Location header is never read."""


class TransportError(ProbeError):
    """No answer (timeout or connection error): the order's status is uncertain."""


class VenueError(ProbeError):
    """A non-200 answer from the testnet."""

    def __init__(self, status: int, code: object, msg: object) -> None:
        self.status = status
        self.code = code if isinstance(code, int) else None
        self.msg = str(msg)[:200] if msg is not None else ""
        super().__init__(f"HTTP {status} code {self.code}: {self.msg}")

    def is_(self, expected: tuple[int, str]) -> bool:
        """HTTP 400 with exactly this code and message (case and surrounding space ignored)."""
        code, msg = expected
        return (
            self.status == 400
            and self.code == code
            and self.msg.strip().casefold() == msg.strip().casefold()
        )


class StopRunError(ProbeError):
    """Stop further cases; the cleanup still runs."""


class UsageError(ProbeError):
    """Bad command line, unknown case IDs or a case without the cases it needs."""


# --- Requests --------------------------------------------------------------------------------


def require_allowed(url: str) -> str:
    """The URL must be https on an allowed host, port 443, with no user information."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if (
        parts.scheme != "https"
        or host not in ALLOWED_HOSTS
        or parts.port not in (None, 443)
        or parts.username is not None
        or parts.password is not None
        or parts.netloc.lower() not in {host, f"{host}:443"}
    ):
        raise GuardError("only the Binance Spot Testnet host is allowed (A46)")
    return url


class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the 3xx comes back as an answer (CO-8a section 12, fix 7)."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_RefuseRedirect)


def urllib_transport(method: str, url: str, headers: Mapping[str, str]) -> tuple[int, bytes]:
    """Send one request; an HTTP error status is returned, not raised."""
    request = urllib.request.Request(  # noqa: S310 - https, host checked by require_allowed
        require_allowed(url), method=method, headers=dict(headers)
    )
    try:
        with _OPENER.open(request, timeout=TIMEOUT_S) as response:
            return int(response.status), bytes(response.read())
    except urllib.error.HTTPError as exc:
        return int(exc.code), bytes(exc.read() or b"")


def check_request(method: str, path: str, params: Mapping[str, str]) -> None:
    """Refuse anything outside the route, order-type and parameter allowlists (fixes 8 and 9)."""
    if (method, path) not in ROUTES:
        raise GuardError(f"{method} {path} is not an allowed route")
    allowed = ROUTES[(method, path)]
    if allowed is None:  # POST ORDER: per side and type
        kind = (params.get("side", ""), params.get("type", ""))
        if kind not in ORDER_TYPES:
            raise GuardError(f"order side and type {kind} are not allowed")
        allowed = ORDER_TYPES[kind]
    extra = sorted(set(params) - allowed)
    if extra:
        raise GuardError(f"parameter(s) not allowed on {method} {path}: {', '.join(extra)}")
    if "symbol" in allowed and params.get("symbol") != SYMBOL:
        raise GuardError(f"only {SYMBOL} is allowed")
    if "quoteOrderQty" in params and params["quoteOrderQty"] != QUOTE_QTY:
        raise GuardError(f"quoteOrderQty must be {QUOTE_QTY}")
    if "timeInForce" in params and params["timeInForce"] != "GTC":
        raise GuardError("timeInForce must be GTC")
    if path == CANCEL_REPLACE and (
        params.get("cancelReplaceMode") != "STOP_ON_FAILURE"
        or (params.get("side"), params.get("type")) != ("SELL", "STOP_LOSS_LIMIT")
    ):
        raise GuardError("cancelReplace must be STOP_ON_FAILURE to a SELL STOP_LOSS_LIMIT")
    for name in CLIENT_ID_PARAMS:
        if name in params and not CLIENT_ID_RE.match(params[name]):
            raise GuardError(f"{name} is not an m19 client ID of this run's form")


def require_key_chars(name: str, value: str | None) -> None:
    """Refuse a key with whitespace or a control character; the value itself is never shown."""
    if value is not None and value != "" and not KEY_CHARS_RE.fullmatch(value):
        raise UsageError(
            f"{name} holds a space, line break or control character (often a CR from a Windows "
            "file); remove it and set the variable again. The value is not shown."
        )


class Client:
    """Every request goes through :meth:`call`, which applies every check before sending."""

    def __init__(
        self,
        transport: Transport,
        key: str | None = None,
        secret: str | None = None,
        *,
        read_only: bool = False,
        clock_ms: Callable[[], int] = lambda: time.time_ns() // 1_000_000,
    ) -> None:
        for name, value in ((KEY_ENV, key), (SECRET_ENV, secret)):
            require_key_chars(name, value)
        self._transport = transport
        self._key = key
        self._secret = secret
        self._read_only = read_only
        self._clock_ms = clock_ms
        self.placements = 0
        self.cancel_replaces = 0

    def call(self, method: str, path: str, params: Mapping[str, str] | None = None) -> Any:
        params = dict(params or {})
        check_request(method, path, params)
        if self._read_only and method != "GET":
            raise GuardError("read-only: only GET requests are allowed")
        signed = (method, path) not in PUBLIC_ROUTES
        key, secret = self._key, self._secret
        if signed and not (key and secret):
            raise GuardError(f"set {KEY_ENV} and {SECRET_ENV}")
        if (method, path) == ("POST", ORDER):
            if self.placements >= MAX_PLACEMENTS:
                raise GuardError(f"at most {MAX_PLACEMENTS} order placements per run")
            self.placements += 1
        if (method, path) == ("POST", CANCEL_REPLACE):
            if self.cancel_replaces >= MAX_CANCEL_REPLACE:
                raise GuardError(f"at most {MAX_CANCEL_REPLACE} cancel-replace per run")
            self.cancel_replaces += 1
        query = urlencode(params)
        headers: dict[str, str] = {}
        if signed and key and secret:
            query = urlencode(
                {**params, "timestamp": str(self._clock_ms()), "recvWindow": RECV_WINDOW}
            )
            signature = hmac.new(secret.encode(), query.encode(), hashlib.sha256)
            query = f"{query}&signature={signature.hexdigest()}"
            headers["X-MBX-APIKEY"] = key
        url = require_allowed(f"{BASE}{path}?{query}" if query else f"{BASE}{path}")
        try:
            status, body = self._transport(method, url, headers)
        except (OSError, http.client.HTTPException) as exc:
            raise TransportError(f"no answer ({type(exc).__name__})") from None
        except ValueError:  # e.g. an invalid header: its message may quote the key
            raise GuardError("the request could not be built; nothing was shown") from None
        if 300 <= status < 400:
            raise RedirectError(f"HTTP {status}: redirects are never followed")
        try:
            data = json.loads(body) if body else {}
        except ValueError:
            data = {}
        if status == 200:
            return data
        error = data if isinstance(data, dict) else {}
        raise VenueError(status, error.get("code"), error.get("msg"))


# --- Values ----------------------------------------------------------------------------------


def is_stop_refusal(exc: VenueError) -> bool:
    """T2's refusal counts as evidence for ADR-010 only as HTTP 400, code -2010, and not for
    one of the known reasons that say nothing about stop orders (balance, duplicate, would
    trigger at once)."""
    unrelated = {
        m.casefold()
        for m in (
            "Account has insufficient balance for requested action.",
            T8_REFUSAL[1],
            *(msg for _, msg in T4_REFUSALS),
        )
    }
    return exc.status == 400 and exc.code == -2010 and exc.msg.strip().casefold() not in unrelated


def dec(value: object) -> Decimal:
    try:
        return Decimal(str(value))
    except InvalidOperation:
        raise StopRunError("the testnet sent a value that is not a number") from None


def round_down(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        raise StopRunError("a filter step is not positive")
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def redact(value: Any) -> Any:
    """Keep only allowlisted fields, at any depth (fix 10)."""
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items() if k in SAFE_KEYS}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def error_record(exc: BaseException) -> dict[str, Any]:
    if isinstance(exc, VenueError):
        return {"error": "venue", "http_status": exc.status, "code": exc.code, "msg": exc.msg}
    if isinstance(exc, ProbeError):
        return {"error": type(exc).__name__, "msg": str(exc)}
    return {"error": type(exc).__name__}  # never the message of an unknown exception


@dataclass(frozen=True)
class Rules:
    tick: Decimal
    step: Decimal
    min_notional: Decimal
    order_types: frozenset[str]
    ask_down: Decimal | None
    ask_up: Decimal | None


def load_rules(client: Client) -> Rules:
    body = client.call("GET", "/api/v3/exchangeInfo", {"symbol": SYMBOL})
    symbols = [s for s in body.get("symbols", []) if s.get("symbol") == SYMBOL]
    if not symbols:
        raise StopRunError(f"P0: {SYMBOL} is not listed")
    info = symbols[0]
    filters = {f.get("filterType"): f for f in info.get("filters", [])}
    notional = filters.get("NOTIONAL") or filters.get("MIN_NOTIONAL") or {}
    side = filters.get("PERCENT_PRICE_BY_SIDE")
    try:
        return Rules(
            tick=dec(filters["PRICE_FILTER"]["tickSize"]),
            step=dec(filters["LOT_SIZE"]["stepSize"]),
            min_notional=dec(notional["minNotional"]),
            order_types=frozenset(info.get("orderTypes", [])),
            ask_down=dec(side["askMultiplierDown"]) if side else None,
            ask_up=dec(side["askMultiplierUp"]) if side else None,
        )
    except KeyError as exc:
        raise StopRunError(f"P0: the {exc.args[0]} filter is missing") from None


def last_price(client: Client) -> Decimal:
    return dec(client.call("GET", "/api/v3/ticker/price", {"symbol": SYMBOL})["price"])


@dataclass(frozen=True)
class Balances:
    btc_free: Decimal
    btc_locked: Decimal
    usdt_free: Decimal
    usdt_locked: Decimal

    def as_record(self) -> dict[str, str]:
        return {
            "BTC_free": fmt(self.btc_free),
            "BTC_locked": fmt(self.btc_locked),
            "USDT_free": fmt(self.usdt_free),
            "USDT_locked": fmt(self.usdt_locked),
        }


def balances(client: Client) -> Balances:
    """BTC and USDT only; every other account field is ignored."""
    answer = client.call("GET", "/api/v3/account")
    listed = answer.get("balances") if isinstance(answer, dict) else None
    if not isinstance(listed, list) or not all(isinstance(b, dict) for b in listed):
        raise StopRunError("account did not answer with a balances list")
    rows = {b.get("asset"): b for b in listed}
    btc, usdt = rows.get(BASE_ASSET, {}), rows.get(QUOTE_ASSET, {})
    return Balances(
        dec(btc.get("free", "0")),
        dec(btc.get("locked", "0")),
        dec(usdt.get("free", "0")),
        dec(usdt.get("locked", "0")),
    )


def open_orders(client: Client) -> list[dict[str, Any]]:
    """Only a list of order objects is an answer; anything else is never read as "no orders"."""
    answer = client.call("GET", "/api/v3/openOrders", {"symbol": SYMBOL})
    if not isinstance(answer, list) or not all(isinstance(o, dict) for o in answer):
        raise StopRunError("openOrders did not answer with a list of orders")
    return answer


# --- Cases -----------------------------------------------------------------------------------


def parse_cases(text: str) -> tuple[str, ...]:
    """The requested case IDs in the CO-8a section 6 order (fix 5)."""
    wanted = [c.strip() for c in text.split(",") if c.strip()]
    if not wanted:
        raise UsageError("give --case with at least one case ID")
    unknown = sorted(set(wanted) - set(CASES))
    if unknown:
        raise UsageError(f"unknown case ID(s): {', '.join(unknown)}")
    chosen = set(wanted)
    for case in sorted(chosen):
        missing = sorted(NEEDS[case] - chosen)
        if missing:
            raise UsageError(f"{case} needs {', '.join(missing)}")
        undo = UNDONE_BY.get(case)
        if undo and undo not in chosen:
            raise UsageError(f"{case} needs {undo}, which undoes it")
    return tuple(c for c in CASES if c in chosen)


def new_run_id(now: datetime | None = None) -> str:
    moment = now or datetime.now(UTC)
    return moment.strftime("%Y%m%d%H%M%S") + secrets.token_hex(2)


@dataclass
class Probe:
    client: Client
    cases: tuple[str, ...]
    run_id: str
    sleep: Sleep = time.sleep
    records: list[dict[str, Any]] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)
    issued: list[str] = field(default_factory=list)
    rules: Rules | None = None
    p2: Balances | None = None
    q: Decimal = Decimal(0)
    open_stop: str | None = None
    t2_params: dict[str, str] | None = None
    # The sell-back cap: BTC this run's buys added, and BTC it has sold since (fix: cap R2/T7/T9x).
    bought: Decimal = Decimal(0)
    sold: Decimal = Decimal(0)

    @property
    def prefix(self) -> str:
        return f"m19-{self.run_id}-"

    def cid(self, suffix: str) -> str:
        value = f"{self.prefix}{suffix}"
        if value not in self.issued:
            self.issued.append(value)
        return value

    def note(self, case: str, **fields: Any) -> dict[str, Any]:
        record = {"case": case, **fields}
        self.records.append(record)
        return record

    # -- requests with the section 10 rules ----------------------------------------------

    def place(self, case: str, path: str, params: Mapping[str, str], query_id: str) -> Any:
        """Send one placement; on no answer, a 5xx or 'status unknown', never re-send."""
        try:
            return self.client.call("POST", path, params)
        except VenueError as exc:
            if exc.status < 500 and exc.code not in UNCERTAIN_CODES:
                raise
            first: ProbeError = exc
        except TransportError as exc:
            first = exc
        self.note(case, uncertain=error_record(first))
        for wait in QUERY_WAITS_S:
            self.sleep(wait)
            try:
                found = self.client.call(
                    "GET", ORDER, {"symbol": SYMBOL, "origClientOrderId": query_id}
                )
            except VenueError as exc:
                if exc.code == -2013:  # "Order does not exist."
                    continue
                raise
            except TransportError:
                continue
            self.note(case, uncertain_resolved="found", response=redact(found))
            return found
        raise StopRunError(f"{case}: status still unknown or not placed after 10 s; not re-sent")

    def stop_params(self, case: str, suffix: str, last: Decimal, qty: Decimal) -> dict[str, str]:
        rules = self._rules()
        stop_factor, limit_factor = FACTORS[FACTOR_CASE[case]]
        return {
            "symbol": SYMBOL,
            "side": "SELL",
            "type": "STOP_LOSS_LIMIT",
            "timeInForce": "GTC",
            "quantity": fmt(qty),
            "stopPrice": fmt(round_down(last * stop_factor, rules.tick)),
            "price": fmt(round_down(last * limit_factor, rules.tick)),
            "newClientOrderId": self.cid(suffix),
        }

    def _rules(self) -> Rules:
        if self.rules is None:
            raise StopRunError("filters not loaded")
        return self.rules

    def _p2(self) -> Balances:
        if self.p2 is None:
            raise StopRunError("P2 balances not recorded")
        return self.p2

    # -- the run -------------------------------------------------------------------------

    def run(self) -> int:
        code = 0
        stopped: dict[str, Any] | None = None
        try:
            self._cases()
        except KeyboardInterrupt:
            stopped, code = {"error": "KeyboardInterrupt"}, 1
        except Exception as exc:  # any unexpected error stops the run (fix 4)
            stopped, code = error_record(exc), 1
        finally:
            clean = self._cleanup()
        if stopped is not None:
            self.records.append({"case": "STOP", **stopped})
        if not clean:
            code = 2
        return code

    def _cases(self) -> None:
        # P0: public filters and the figures fit them.
        self.rules = load_rules(self.client)
        last = last_price(self.client)
        self._check_p0(self.rules, last)
        # P2: balances and no open orders.
        self.p2 = balances(self.client)
        resting = open_orders(self.client)
        self.note("P2", balances=self.p2.as_record(), open_orders=len(resting))
        if self.p2.usdt_free < MIN_FREE_USDT:
            raise StopRunError(f"P2: less than {MIN_FREE_USDT} USDT free")
        if resting:
            raise StopRunError(f"P2: {SYMBOL} has open orders")
        steps: dict[str, Callable[[], None]] = {
            "T1": self._t1,
            "T4": self._t4,
            "T2": self._t2,
            "T3": self._t3,
            "T8": self._t8,
            "T5": self._t5,
            "T6": self._t6,
            "T7": self._t7,
            "T9": self._t9,
        }
        for case in self.cases:
            steps[case]()

    def _check_p0(self, rules: Rules, last: Decimal) -> None:
        missing = sorted({"MARKET", "STOP_LOSS_LIMIT"} - rules.order_types)
        if missing:
            raise StopRunError(f"P0: {SYMBOL} does not list {', '.join(missing)}")
        if Decimal(QUOTE_QTY) <= rules.min_notional:
            raise StopRunError("P0: 20 USDT is not above minNotional; the owner sets new figures")
        if rules.ask_down is not None and rules.ask_up is not None:
            for case in sorted({FACTOR_CASE[c] for c in self.cases if c in FACTOR_CASE}):
                for factor in FACTORS[case]:
                    if not rules.ask_down <= factor <= rules.ask_up:
                        raise StopRunError(
                            f"P0: {case} prices fall outside PERCENT_PRICE_BY_SIDE; "
                            "the owner sets new figures"
                        )
        self.note("P0", last=fmt(last), tick=fmt(rules.tick), step=fmt(rules.step))

    def _t1(self) -> None:
        cid = self.cid("T1")
        params = {
            "symbol": SYMBOL,
            "side": "BUY",
            "type": "MARKET",
            "quoteOrderQty": QUOTE_QTY,
            "newClientOrderId": cid,
        }
        answer = self.place("T1", ORDER, params, cid)
        after = balances(self.client)
        rules, p2 = self._rules(), self._p2()
        self._count_buy(answer, after.btc_free - p2.btc_free)
        # Q is the free-BTC increase (a fee taken in BTC is already deducted), never executedQty.
        self.q = round_down(after.btc_free - p2.btc_free, rules.step)
        self.note("T1", client_id=cid, response=redact(answer), q=fmt(self.q))
        if self.q * last_price(self.client) < rules.min_notional:
            raise StopRunError("T1: the BTC received is below the notional minimum")

    def _t4(self) -> None:
        last = last_price(self.client)
        params = self.stop_params("T4", "T4", last, self.q)
        cid = params["newClientOrderId"]
        try:
            answer = self.place("T4", ORDER, params, cid)
        except VenueError as exc:
            if any(exc.is_(r) for r in T4_REFUSALS):  # expected; any other -2010 stops the run
                still = [o for o in open_orders(self.client) if o.get("clientOrderId") == cid]
                self.note("T4", client_id=cid, **error_record(exc), order_created=bool(still))
                if still:
                    self.findings.append("T4: refused, yet an order exists")
                return
            raise
        self.findings.append("T4 accepted: our pre-trade validation (S4-04) is the only guard")
        self.note("T4", client_id=cid, response=redact(answer), finding="accepted")
        self.client.call("DELETE", ORDER, {"symbol": SYMBOL, "origClientOrderId": cid})

    def _t2(self) -> None:
        last = last_price(self.client)
        params = self.stop_params("T2", "T2", last, self.q)
        self.t2_params = params
        cid = params["newClientOrderId"]
        try:
            answer = self.place("T2", ORDER, params, cid)
        except VenueError as exc:
            if not is_stop_refusal(exc):  # not evidence about stops: stop; cleanup sells back
                raise
            # CO-8a section 10: skip T3, T5, T6 and T8, sell back (T7), then stop.
            self.note("T2", client_id=cid, **error_record(exc))
            if "T7" in self.cases:
                self._t7()
            raise StopRunError("T2 refused; ADR-010 is amended") from None
        self.open_stop = cid
        self.note("T2", client_id=cid, response=redact(answer))

    def _t3(self) -> None:
        stop = self._open_stop()
        answer = self.client.call("GET", ORDER, {"symbol": SYMBOL, "origClientOrderId": stop})
        now = balances(self.client)
        self.note(
            "T3",
            client_id=stop,
            response=redact(answer),
            btc_locked=fmt(now.btc_locked),
            locked_equals_q=now.btc_locked - self._p2().btc_locked == self.q,
        )

    def _t8(self) -> None:
        params = self.t2_params
        if params is None:
            raise StopRunError("T8 needs T2's request")
        try:
            # A refused duplicate is the expected answer, so T8 is sent once and never queried.
            answer = self.client.call("POST", ORDER, params)
        except VenueError as exc:
            if exc.is_(T8_REFUSAL):  # any other -2010 (e.g. insufficient balance) stops the run
                stops = [o for o in open_orders(self.client) if o.get("type") == "STOP_LOSS_LIMIT"]
                self.note("T8", **error_record(exc), open_stops=len(stops))
                return
            raise
        self.findings.append("T8: a duplicate client order ID was accepted")
        self.note("T8", response=redact(answer), finding="accepted")

    def _t5(self) -> None:
        old = self._open_stop()
        last = last_price(self.client)
        params = self.stop_params("T5", "T5", last, self.q)
        params.update({"cancelReplaceMode": "STOP_ON_FAILURE", "cancelOrigClientOrderId": old})
        new = params["newClientOrderId"]
        try:
            answer = self.place("T5", CANCEL_REPLACE, params, new)
        except StopRunError:
            # The answer was lost and the new stop was not found: T2's stop may still rest.
            self._track_stop("T5", old)
            raise
        self.note("T5", client_id=new, response=redact(answer))
        if not isinstance(answer, dict):
            raise StopRunError("T5: the cancel-replace answer is not an object")
        if "newOrderResult" in answer:  # the venue's own cancel-replace answer
            if answer.get("newOrderResult") != "SUCCESS":
                self._track_stop("T5", old)
                raise StopRunError("T5: the new stop was not placed")
            self.open_stop = new
            return
        # Lost answer, then found by querying the new stop (section 10): track what it reports.
        if answer.get("status") in OPEN_STATUSES:
            self.open_stop = new
            self._track_stop("T5", old, keep=False)
            return
        self.open_stop = None
        raise StopRunError(f"T5: the new stop is {answer.get('status')}, not open")

    def _track_stop(self, case: str, cid: str, *, keep: bool = True) -> None:
        """Query a stop whose state is uncertain; keep it as the open stop while it rests."""
        state = self.client.call("GET", ORDER, {"symbol": SYMBOL, "origClientOrderId": cid})
        status = state.get("status") if isinstance(state, dict) else None
        self.note(case, tracked=cid, order=redact(state))
        if status in OPEN_STATUSES:
            if keep:
                self.open_stop = cid
            else:
                self.findings.append(f"{case}: the replaced stop is still open")
        elif self.open_stop == cid:
            self.open_stop = None

    def _t6(self) -> None:
        stop = self._open_stop()
        target = {"symbol": SYMBOL, "origClientOrderId": stop}
        try:
            first = self.client.call("DELETE", ORDER, target)
        except VenueError as exc:
            # Tolerated only as "Unknown order sent." for a stop that the venue reports as
            # triggered (section 10); any other error, or any other status, stops the run.
            if not exc.is_(UNKNOWN_ORDER):
                raise
            filled = self.client.call("GET", ORDER, target)
            status = filled.get("status") if isinstance(filled, dict) else None
            self.note("T6", client_id=stop, cancel=error_record(exc), order=redact(filled))
            if status not in TRIGGERED_STATUSES:
                raise StopRunError(
                    f"T6: cancel refused, and the stop's status is {status}"
                ) from None
            self.findings.append("T6: the stop had triggered before the cancel")
        else:
            self.note("T6", client_id=stop, cancel=redact(first))
            status = first.get("status") if isinstance(first, dict) else None
            if status != "CANCELED":
                self.findings.append(f"T6: the cancel answered {status}, not CANCELED")
        self.open_stop = None
        try:
            again = self.client.call("DELETE", ORDER, target)
        except VenueError as exc:
            if not exc.is_(UNKNOWN_ORDER):  # the expected answer; any other error stops the run
                raise
            self.note("T6", repeat_cancel=error_record(exc))
        else:
            self.findings.append("T6: a repeat cancel was accepted")
            self.note("T6", repeat_cancel=redact(again))
        now = balances(self.client)
        self.note("T6", open_orders=len(open_orders(self.client)), btc_free=fmt(now.btc_free))

    def _t7(self) -> None:
        sold = self._sell_back("T7")
        now = balances(self.client)
        self.note("T7", sold=sold, leftover=fmt(now.btc_free - self._p2().btc_free))

    def _t9(self) -> None:
        rules, before = self._rules(), balances(self.client)
        buy_id = self.cid("T9b")
        buy = {
            "symbol": SYMBOL,
            "side": "BUY",
            "type": "MARKET",
            "quoteOrderQty": QUOTE_QTY,
            "newClientOrderId": buy_id,
        }
        bought = self.place("T9", ORDER, buy, buy_id)
        self.note("T9", client_id=buy_id, response=redact(bought))
        gain = balances(self.client).btc_free - before.btc_free
        self._count_buy(bought, gain)
        q2 = round_down(gain, rules.step)
        params = self.stop_params("T9", "T9s", last_price(self.client), q2)
        stop = params["newClientOrderId"]
        self.note("T9", client_id=stop, response=redact(self.place("T9", ORDER, params, stop)))
        self.open_stop = stop
        target = {"symbol": SYMBOL, "origClientOrderId": stop}
        state: Any = {}
        for _ in range(T9_POLLS):
            self.sleep(T9_POLL_S)
            state = self.client.call("GET", ORDER, target)
            if state.get("status") not in OPEN_STATUSES:
                break
        self.note("T9", client_id=stop, watched=redact(state))
        if state.get("status") in OPEN_STATUSES:
            self.note("T9", cancel=redact(self.client.call("DELETE", ORDER, target)))
        self.open_stop = None
        self.note("T9", sold=self._sell_back("T9x"))

    def _open_stop(self) -> str:
        if self.open_stop is None:
            raise StopRunError("no open stop")
        return self.open_stop

    def _count_buy(self, answer: Any, gain: Decimal) -> None:
        """Add a buy to the cap: the free-BTC gain, never more than the order's executedQty."""
        executed = answer.get("executedQty") if isinstance(answer, dict) else None
        added = max(gain, Decimal(0))
        if executed is not None:
            added = min(added, dec(executed))
        self.bought += added

    def _sell_back(self, suffix: str) -> dict[str, Any]:
        """Sell the free-BTC gain over P2, rounded down, if it is above the notional minimum.

        Never more than this run's buys added less what it has sold: BTC that arrived from
        elsewhere stays, and the R3 check then reports CLEANUP REQUIRED.
        """
        rules, p2 = self._rules(), self._p2()
        gain = round_down(balances(self.client).btc_free - p2.btc_free, rules.step)
        cap = round_down(max(self.bought - self.sold, Decimal(0)), rules.step)
        delta = min(gain, cap)
        capped = {"capped_from": fmt(gain), "cap": fmt(cap)} if gain > cap else {}
        last = last_price(self.client)
        if delta <= 0 or delta * last < rules.min_notional:
            return {
                "quantity": fmt(max(delta, Decimal(0))),
                "skipped": "below the notional minimum",
                **capped,
            }
        cid = self.cid(suffix)
        params = {
            "symbol": SYMBOL,
            "side": "SELL",
            "type": "MARKET",
            "quantity": fmt(delta),
            "newClientOrderId": cid,
        }
        self.sold += delta  # counted before sending: a lost answer never allows a second sale
        answer = self.place(suffix, ORDER, params, cid)
        return {"client_id": cid, "response": redact(answer), **capped}

    # -- cleanup (sections 7 and 8) --------------------------------------------------------

    def _cleanup(self) -> bool:
        if self.client.placements == 0 and self.client.cancel_replaces == 0:
            self.note("CLEANUP", result="nothing was placed")
            return True
        report: dict[str, Any] = {}
        clean = False
        try:
            cancelled = []
            for order in open_orders(self.client):  # R1
                cid = str(order.get("clientOrderId", ""))
                if cid.startswith(self.prefix):
                    try:
                        self.client.call(
                            "DELETE", ORDER, {"symbol": SYMBOL, "origClientOrderId": cid}
                        )
                    except VenueError as exc:
                        if exc.code != -2011:  # already gone
                            raise
                    cancelled.append(cid)
            report["R1_cancelled"] = cancelled
            left = [
                str(o.get("clientOrderId", ""))
                for o in open_orders(self.client)
                if str(o.get("clientOrderId", "")).startswith("m19-")
            ]
            report["open_m19_orders"] = left
            if self.rules is not None and self.p2 is not None:
                report["R2"] = self._sell_back("R2")
                now, p2 = balances(self.client), self.p2
                btc_back = abs(now.btc_free - p2.btc_free) < self.rules.step
                locked_back = now.btc_locked == p2.btc_locked
                report["R3"] = {
                    "btc_free_within_one_step": btc_back,
                    "btc_locked_as_p2": locked_back,
                    "usdt_change": fmt(now.usdt_free - p2.usdt_free),
                }
                clean = not left and btc_back and locked_back
            else:
                clean = not left
        except BaseException as exc:  # Ctrl+C in cleanup too: report, never hide
            report["error"] = error_record(exc)
            clean = False
        report["result"] = "clean" if clean else "CLEANUP REQUIRED"
        self.note("CLEANUP", **report)
        if not clean:
            sys.stderr.write(f"CLEANUP REQUIRED: {' '.join(self.issued) or 'no client IDs'}\n")
        return clean

    def report(self, code: int) -> dict[str, Any]:
        return {
            "run": self.run_id,
            "cases": list(self.cases),
            "placements": self.client.placements,
            "records": self.records,
            "findings": self.findings,
            "client_ids": self.issued,
            "exit_code": code,
        }


# --- Commands --------------------------------------------------------------------------------


def info(client: Client) -> dict[str, Any]:
    body = client.call("GET", "/api/v3/exchangeInfo", {"symbol": SYMBOL})
    out: dict[str, Any] = {}
    for s in body.get("symbols", []):
        f = {x.get("filterType"): x for x in s.get("filters", [])}
        out[s.get("symbol")] = {
            "orderTypes": s.get("orderTypes"),
            "PRICE_FILTER": f.get("PRICE_FILTER"),
            "LOT_SIZE": f.get("LOT_SIZE"),
            "NOTIONAL": f.get("NOTIONAL") or f.get("MIN_NOTIONAL"),
            "PERCENT_PRICE_BY_SIDE": f.get("PERCENT_PRICE_BY_SIDE"),
        }
    return out


def check(client: Client, baseline: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Read-only (section 7.4): open orders and BTC/USDT balances, with deltas against P2."""
    now = balances(client)
    orders = open_orders(client)
    out: dict[str, Any] = {
        "open_orders": redact(orders),
        "open_m19_orders": sum(str(o.get("clientOrderId", "")).startswith("m19-") for o in orders),
        "balances": now.as_record(),
        "usdt_free_at_least_30": now.usdt_free >= MIN_FREE_USDT,
    }
    if baseline is not None:
        out["deltas_vs_p2"] = {
            name: fmt(dec(value) - dec(baseline[name]))
            for name, value in now.as_record().items()
            if name in baseline
        }
    return out


def p2_from_report(path: Path) -> dict[str, Any]:
    report = json.loads(path.read_text(encoding="utf-8"))
    for record in report.get("records", []):
        if record.get("case") == "P2":
            return dict(record["balances"])
    raise UsageError("the baseline file holds no P2 record")


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:  # exit 1, never argparse's 2 (2 is CLEANUP REQUIRED)
        raise UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="stop_orders.py", description="M19 Binance Spot Testnet stop-order probe (CO-8a)"
    )
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    commands.add_parser("info")
    check_cmd = commands.add_parser("check")
    check_cmd.add_argument("--baseline", type=Path)
    probe_cmd = commands.add_parser("probe")
    probe_cmd.add_argument("--case", required=True)
    return parser


def _keys(environ: Mapping[str, str]) -> tuple[str, str]:
    key, secret = environ.get(KEY_ENV, ""), environ.get(SECRET_ENV, "")
    if not key or not secret:
        raise UsageError(f"set {KEY_ENV} and {SECRET_ENV}")
    require_key_chars(KEY_ENV, key)
    require_key_chars(SECRET_ENV, secret)
    return key, secret


def _emit(value: Any) -> None:
    sys.stdout.write(json.dumps(value, indent=2, default=str) + "\n")


def main(
    argv: Iterable[str] | None = None,
    *,
    transport: Transport = urllib_transport,
    environ: Mapping[str, str] | None = None,
    sleep: Sleep = time.sleep,
) -> int:
    env = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
        if args.command == "info":
            _emit(info(Client(transport, read_only=True)))
            return 0
        if args.command == "check":
            baseline = p2_from_report(args.baseline) if args.baseline else None
            _emit(check(Client(transport, *_keys(env), read_only=True), baseline))
            return 0
        cases = parse_cases(args.case)
        key, secret = _keys(env)
    except (UsageError, OSError) as exc:  # our own messages, or a baseline file path
        sys.stderr.write(f"stop_orders.py: {exc}\n")
        return 1
    except Exception as exc:  # a ProbeError's safe message; otherwise the type name only
        sys.stderr.write(f"stop_orders.py: {json.dumps(error_record(exc))}\n")
        return 1
    probe = Probe(Client(transport, key, secret), cases, new_run_id(), sleep)
    code = probe.run()
    _emit(probe.report(code))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
