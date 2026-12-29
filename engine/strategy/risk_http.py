"""The risk service over HTTP (S4-09, #67; folds TD-21, #217): fail closed, stake from the approval.

Standard library only (it runs inside the pinned Freqtrade image with no extra package); it
imports neither Freqtrade nor pandas, so it is tested on the host too.

- :meth:`HttpRiskClient.size` (``custom_stake_amount``): one signed ``POST /v1/approvals``. Only
  an HTTP 200 whose body is a complete ``approve`` (contract ``v1``, a positive Decimal-string
  quantity, a canonical approval id and a Binance-safe client order id) is an approval. It is
  cached for its pair with the time it arrived; the stake is computed from its quantity only.
- :meth:`HttpRiskClient.approve` (``confirm_trade_entry``, the last callback before Freqtrade
  sends the order): the cached approval is taken **once**; it must be younger than
  :data:`APPROVAL_TTL_SECONDS` and cover the amount. Then, as the very last step, the halt is
  read again through the signed ``POST /v1/halt-check`` (TD-21, A1.3): only a 200 that says
  ``halted: false`` lets the entry go. A halt is ``halted_before_send``; anything else is
  ``halt_unknown``.

- :meth:`HttpRiskClient.report_fill` (ADR-017): one filled simulated order to the practice
  account's own books, ``POST /v1/practice/fills``. True only for a verified 200 that says
  ``recorded``. It never approves anything. :meth:`HttpRiskClient.report_open_orders` (S4-22)
  does the same for the complete list of open orders, ``POST /v1/practice/orders``, and
  :meth:`HttpRiskClient.report_closed_order` (TD-51) for an exit order that closed without a
  fill, ``POST /v1/practice/closed-orders``. :meth:`HttpRiskClient.report_signal` (S4-26) records
  an entry signal and what became of it, ``POST /v1/practice/signals``.
- :meth:`HttpRiskClient.return_unused` (TD-75): tells the service about every approval request
  whose answer this client will never use, ``POST /v1/practice/unused-approvals``, so the pair is
  free again. The client forgets the approval **first**, and only then reports it: a request that
  came too late, an approval that Freqtrade or :meth:`HttpRiskClient.approve` dropped.
- :meth:`HttpRiskClient.configurations` (S4-23): the owner-approved strategy configurations in
  force, for the launcher that starts the bot.

Every failure is a refusal with a fixed reason, never an exception: a timeout (1 s), a refused
connection, an answer whose ``X-Risk-Response-Signature`` is missing or wrong (F1: unsigned, another
key, a changed body, or an answer taken from another request; ``risk_answer_unverified`` for an
approval, ``halt_unknown`` for the halt check), any status but 200, a body that does not parse or
is incomplete, ``refuse``, a missing or stale approval, an amount above the approved quantity, a
halt or an unreadable halt. Exits never come here. The transport ignores proxy settings from the
environment and follows no redirect (F2): a request goes to the configured URL or nowhere.
Requests are signed exactly as ``riskengine.auth`` verifies (TD-17); the key is never logged or
put in an error. Request bodies use only the contract's notations (TD-30):
prices as ``format(d, "f")`` of a Decimal quantized to 8 places (entry up, stop down),
``signal_ts`` as an aware UTC ISO-8601 time, ids as canonical ``str(uuid)``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation
from typing import Any, Final
from urllib.parse import urlsplit

from engine.strategy.risk_client import EntryRequest, RiskDecision, refusal

__all__ = [
    "APPROVAL_TTL_SECONDS",
    "RESPONSE_SIGNATURE_HEADER",
    "SIGNATURE_HEADER",
    "TIMESTAMP_HEADER",
    "Approval",
    "FilledOrder",
    "HttpRiskClient",
    "PlacedOrder",
    "Signal",
    "approval_body",
    "response_signature",
    "sign",
    "signed_headers",
    "strategy_name",
]

APPROVALS_PATH: Final = "/v1/approvals"
HALT_CHECK_PATH: Final = "/v1/halt-check"
CONFIGURATIONS_PATH: Final = "/v1/strategy-configurations"
PRACTICE_FILLS_PATH: Final = "/v1/practice/fills"
PRACTICE_ORDERS_PATH: Final = "/v1/practice/orders"
PRACTICE_CLOSED_ORDERS_PATH: Final = "/v1/practice/closed-orders"
PRACTICE_UNUSED_PATH: Final = "/v1/practice/unused-approvals"
PRACTICE_SIGNALS_PATH: Final = "/v1/practice/signals"
PRACTICE_HEARTBEAT_PATH: Final = "/v1/practice/heartbeat"
TIMESTAMP_HEADER: Final = "X-Risk-Timestamp"
SIGNATURE_HEADER: Final = "X-Risk-Signature"
KEY_ID_HEADER: Final = "X-Risk-Key-Id"  # TD-33: the caller's own key, covered by the signature
RESPONSE_SIGNATURE_HEADER: Final = "x-risk-response-signature"  # lower case: transport keys
TIMEOUT_SECONDS: Final = 1.0
# Provisional (A1.0): an approval is used within this many seconds or not at all. It may only be
# lowered; the constructor refuses a larger value.
APPROVAL_TTL_SECONDS: Final = 10.0
UNUSED_SECONDS: Final = 15 * 60.0  # by then the service has stopped counting it by itself
PRICE_PLACES: Final = Decimal("0.00000001")

# Fixed refusal words (logged by the base as ``reason=``; never a value).
NO_SIGNAL_TIME: Final = "no_signal_time"
INVALID_PRICE: Final = "invalid_price"
RISK_UNREACHABLE: Final = "risk_unreachable"
RISK_STATUS: Final = "risk_status_not_200"
RISK_MALFORMED: Final = "risk_answer_malformed"
RISK_UNVERIFIED: Final = "risk_answer_unverified"
RISK_REFUSED: Final = "risk_refused"
APPROVAL_INCOMPLETE: Final = "approval_incomplete"
APPROVAL_MISSING: Final = "approval_missing"
APPROVAL_STALE: Final = "approval_stale"
ABOVE_APPROVED: Final = "above_approved_quantity"
RATE_ABOVE_APPROVED: Final = "rate_above_approved_price"  # TD-37
HALTED_BEFORE_SEND: Final = "halted_before_send"
HALT_UNKNOWN: Final = "halt_unknown"
APPROVED: Final = "approved"

_UUID: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_DECIMAL: Final = re.compile(r"(0|[1-9][0-9]{0,19})(\.[0-9]{1,18})?")
_CLIENT_ORDER_ID: Final = re.compile(r"[A-Za-z0-9_-]{1,36}")  # Binance's newClientOrderId rule
_CAMEL: Final = re.compile(r"(?<!^)(?=[A-Z])")

# (url, body, headers, timeout) -> (status, answer headers with lower-case names, body); raises
# OSError when nothing answered.
Transport = Callable[[str, bytes, Mapping[str, str], float], tuple[int, Mapping[str, str], bytes]]


def sign(  # noqa: PLR0913 - each argument is one part of the signed message
    key: bytes, method: str, path: str, timestamp: int, body: bytes, *, key_id: str | None = None
) -> str:
    """``HMAC-SHA-256(key, METHOD \\n PATH \\n TIMESTAMP \\n [KEY_ID \\n] + body)``, as
    ``riskengine.auth`` (TD-33: the key id line only with a per-account key)."""
    head = f"{method.upper()}\n{path}\n{timestamp}\n"
    if key_id is not None:
        head += f"{key_id}\n"
    return hmac.new(key, head.encode() + body, hashlib.sha256).hexdigest()


def response_signature(key: bytes, path: str, request_signature: str, body: bytes) -> str:
    """What ``riskengine.auth.response_signature`` puts on the answer to one request (F1)."""
    message = b"\n".join(
        (b"RESPONSE", path.encode("latin-1"), request_signature.encode("latin-1"), body)
    )
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def signed_headers(
    key: bytes, path: str, body: bytes, timestamp: int, *, key_id: str | None = None
) -> dict[str, str]:
    headers = {
        TIMESTAMP_HEADER: str(timestamp),
        SIGNATURE_HEADER: sign(key, "POST", path, timestamp, body, key_id=key_id),
        "Content-Type": "application/json",
    }
    if key_id is not None:
        headers[KEY_ID_HEADER] = key_id
    return headers


def strategy_name(class_name: str) -> str:
    """``SignalWithStop`` -> ``signal_with_stop`` (the contract's strategy pattern)."""
    return _CAMEL.sub("_", class_name).lower()


def _price(value: Decimal, rounding: str) -> str | None:
    """TD-30 money notation: 8 places, plain digits, positive; else None. The entry rounds up and
    the stop down, so rounding can only widen the stop distance (a smaller size, never larger)."""
    try:
        quantized = value.quantize(PRICE_PLACES, rounding=rounding)
    except InvalidOperation:
        return None
    text = format(quantized, "f")
    return text if quantized > 0 and _DECIMAL.fullmatch(text) else None


def approval_body(  # noqa: PLR0913 - each argument is one field of the contract
    request: EntryRequest,
    *,
    account_id: str,
    strategy: str,
    config_version: str,
    request_id: str,
    code_sha256: str | None = None,
) -> bytes | None:
    """The exact ``POST /v1/approvals`` body, or None if a value has no valid notation."""
    entry = _price(request.entry_price, ROUND_CEILING)
    stop = _price(request.stop_price, ROUND_FLOOR)
    signal_ts = request.signal_ts
    if entry is None or stop is None:
        return None
    if signal_ts is None or signal_ts.tzinfo is None:
        return None
    body = {
        "request_id": request_id,
        "account_id": account_id,
        "strategy": strategy,
        "config_version": config_version,
        "symbol": request.pair,
        "side": "buy",
        "entry_price": entry,
        "stop_price": stop,
        "signal_ts": signal_ts.astimezone(UTC).isoformat(),
    }
    if code_sha256 is not None:
        body["code_sha256"] = code_sha256
    return json.dumps(body, separators=(",", ":")).encode()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None  # a redirect is an answer other than 200: refused


MAX_ANSWER_BYTES: Final = 65_536


def _opener() -> urllib.request.OpenerDirector:
    """F2: no proxy (``ProxyHandler({})`` replaces the one that reads ``HTTP_PROXY`` and
    ``HTTPS_PROXY``) and no redirect. Built per call, so no setting read earlier can apply."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def _answer_headers(message: Any) -> dict[str, str]:
    """Only the response signature, and only when the answer carries exactly one."""
    if message is None:
        return {}
    found = message.get_all(RESPONSE_SIGNATURE_HEADER) or []
    return {RESPONSE_SIGNATURE_HEADER: found[0]} if len(found) == 1 else {}


def urllib_transport(
    url: str, body: bytes, headers: Mapping[str, str], timeout: float
) -> tuple[int, Mapping[str, str], bytes]:
    request = urllib.request.Request(url, data=body, headers=dict(headers), method="POST")  # noqa: S310 - http(s) only, checked in HttpRiskClient
    try:
        with _opener().open(request, timeout=timeout) as answer:
            return (
                int(answer.status),
                _answer_headers(answer.headers),
                answer.read(MAX_ANSWER_BYTES),
            )
    except urllib.error.HTTPError as error:
        return int(error.code), _answer_headers(error.headers), error.read(MAX_ANSWER_BYTES)


@dataclass(frozen=True)
class Approval:
    pair: str
    quantity: Decimal
    approval_id: str
    client_order_id: str
    entry_price: Decimal  # the price it was sized at (TD-37)
    obtained_at: float  # monotonic seconds
    request_id: str


@dataclass(frozen=True)
class PlacedOrder:
    """One simulated order, as Freqtrade placed it (ADR-017)."""

    order_ref: str
    client_order_id: str | None  # the approval's, on an entry
    pair: str
    side: str
    order_type: str  # limit, market or stop
    quantity: Decimal
    price: Decimal | None  # None for a market order
    placed_at: datetime


@dataclass(frozen=True)
class FilledOrder:
    """A closed simulated order and what it filled (ADR-017)."""

    order: PlacedOrder
    quantity: Decimal
    price: Decimal
    filled_at: datetime


@dataclass(frozen=True)
class Signal:
    """An entry signal of one candle and what became of it (S4-26)."""

    pair: str
    timeframe: str
    candle_at: datetime  # when the signal candle opened
    entry_price: Decimal  # its close
    stop_price: Decimal | None  # None: the strategy gave no usable stop
    outcome: str  # approved | refused | not_asked
    reason: str | None  # a fixed word; None exactly when approved
    request_id: str | None  # the approval request that decided it, if one was sent


def _plain(value: Decimal) -> str:
    return format(value.quantize(PRICE_PLACES), "f")


def _order_body(order: PlacedOrder) -> dict[str, str | None]:
    return {
        "order_ref": order.order_ref,
        "client_order_id": order.client_order_id,
        "symbol": order.pair,
        "side": order.side,
        "order_type": order.order_type,
        "quantity": _plain(order.quantity),
        "price": None if order.price is None else _plain(order.price),
        "placed_at": order.placed_at.astimezone(UTC).isoformat(),
    }


def _approval(pair: str, status: int, raw: bytes, now: float, request_id: str) -> Approval | str:
    """The approval in an answer, or the fixed reason it is not one."""
    if status != 200:
        return RISK_STATUS
    try:
        body = json.loads(raw)
    except ValueError:
        return RISK_MALFORMED
    if not isinstance(body, dict) or body.get("contract_version") != "v1":
        return RISK_MALFORMED
    if body.get("decision") != "approve":
        return RISK_REFUSED
    quantity, price, approval_id, client_id = (
        body.get("quantity"),
        body.get("entry_price"),
        body.get("approval_id"),
        body.get("client_order_id"),
    )
    if not (
        isinstance(quantity, str)
        and _DECIMAL.fullmatch(quantity)
        and Decimal(quantity) > 0
        and isinstance(price, str)
        and _DECIMAL.fullmatch(price)
        and Decimal(price) > 0
        and isinstance(approval_id, str)
        and _UUID.fullmatch(approval_id)
        and isinstance(client_id, str)
        and _CLIENT_ORDER_ID.fullmatch(client_id)
    ):
        return APPROVAL_INCOMPLETE
    return Approval(
        pair, Decimal(quantity), approval_id, client_id, Decimal(price), now, request_id
    )


class HttpRiskClient:
    """The risk client for dry-run: every entry needs a fresh approval and a clear halt."""

    def __init__(  # noqa: PLR0913 - each value is one setting of the client
        self,
        base_url: str,
        key: bytes,
        *,
        account_id: str,
        strategy: str,
        config_version: str,
        timeout: float = TIMEOUT_SECONDS,
        ttl: float = APPROVAL_TTL_SECONDS,
        transport: Transport = urllib_transport,
        monotonic: Callable[[], float] = time.monotonic,
        wall_seconds: Callable[[], int] = lambda: int(time.time()),
        new_request_id: Callable[[], str] = lambda: str(uuid.uuid4()),
        key_id: str | None = None,
        code_sha256: str | None = None,
    ) -> None:
        if urlsplit(base_url).scheme not in ("http", "https"):
            raise ValueError("the risk service URL must be http or https")
        if not _UUID.fullmatch(account_id):
            raise ValueError("account_id must be a canonical uuid")
        if not 0 < ttl <= APPROVAL_TTL_SECONDS:
            raise ValueError("the approval TTL may only be lowered")
        if not 0 < timeout <= TIMEOUT_SECONDS:
            raise ValueError("the timeout may only be lowered")
        self._base = base_url.rstrip("/")
        self._key = key
        self._key_id = key_id  # TD-33: None in single-key mode
        self._account_id = account_id
        self._strategy = strategy
        self._config_version = config_version
        self._code_sha256 = code_sha256  # S4-28: what the launcher started; None is refused there
        self._timeout = timeout
        self._ttl = ttl
        self._transport = transport
        self._monotonic = monotonic
        self._wall = wall_seconds
        self._new_request_id = new_request_id  # TD-36: a fresh id per halt check (tests replace it)
        self._approvals: dict[str, Approval] = {}
        # Approval requests to give back, and when their first report was tried.
        self._unused: dict[str, float | None] = {}

    def __repr__(self) -> str:  # the key never appears
        return f"HttpRiskClient(base_url={self._base!r}, account_id={self._account_id!r})"

    def _post(self, path: str, body: bytes) -> tuple[int, bytes] | str:
        """``(status, body)`` of an answer whose signature verifies (F1), else a fixed word:
        :data:`RISK_UNREACHABLE` (no answer) or :data:`RISK_UNVERIFIED`."""
        headers = signed_headers(self._key, path, body, self._wall(), key_id=self._key_id)
        try:
            status, answer_headers, raw = self._transport(
                self._base + path, body, headers, self._timeout
            )
        except Exception:  # timeout, refused connection, anything: no answer
            return RISK_UNREACHABLE
        received = answer_headers.get(RESPONSE_SIGNATURE_HEADER)
        expected = response_signature(self._key, path, headers[SIGNATURE_HEADER], raw)
        if not isinstance(received, str) or not hmac.compare_digest(
            received.encode("latin-1", "replace"), expected.encode("ascii")
        ):
            return RISK_UNVERIFIED
        return status, raw

    def size(self, request: EntryRequest) -> RiskDecision:
        """Ask for an approval now; the stake is computed from its quantity only."""
        self._forget(request.pair)  # never reuse an older approval
        request_id = str(uuid.uuid4())
        try:
            body = approval_body(
                request,
                account_id=self._account_id,
                strategy=self._strategy,
                config_version=self._config_version,
                request_id=request_id,
                code_sha256=self._code_sha256,
            )
            if body is None:
                return refusal(NO_SIGNAL_TIME if request.signal_ts is None else INVALID_PRICE)
            answer = self._post(APPROVALS_PATH, body)
            if isinstance(answer, str):
                self.give_back(request_id)  # it may be approved all the same
                return refusal(answer, request_id)
            found = _approval(request.pair, *answer, self._monotonic(), request_id)
        except Exception:
            self.give_back(request_id)
            return refusal(RISK_MALFORMED, request_id)
        if isinstance(found, str):
            if found != RISK_REFUSED:  # a verified refusal reserved nothing
                self.give_back(request_id)
            return refusal(found, request_id)
        self._approvals[request.pair] = found
        return RiskDecision(
            approved=True,
            quantity=found.quantity,
            reason=APPROVED,
            approval_id=found.approval_id,
            client_order_id=found.client_order_id,
            request_id=request_id,
        )

    def approve(self, request: EntryRequest) -> RiskDecision:
        """Use the pair's approval once, then re-check the halt as the very last step (TD-21)."""
        found = self._approvals.pop(request.pair, None)
        if found is None:
            return refusal(APPROVAL_MISSING)
        decision = self._checked(request, found)
        if not decision.approved:
            self.give_back(found.request_id)
        return decision

    def _checked(self, request: EntryRequest, found: Approval) -> RiskDecision:
        if self._monotonic() - found.obtained_at > self._ttl:
            return refusal(APPROVAL_STALE)
        if request.quantity <= 0 or request.quantity > found.quantity:
            return refusal(ABOVE_APPROVED)
        # A higher price is further from the stop, so the loss there would pass the approved risk.
        if not request.entry_price <= found.entry_price:
            return refusal(RATE_ABOVE_APPROVED)
        halt = self.halt_reason()
        if halt is not None:
            return refusal(halt)
        return RiskDecision(
            approved=True,
            quantity=request.quantity,
            reason=APPROVED,
            approval_id=found.approval_id,
            client_order_id=found.client_order_id,
            request_id=found.request_id,
        )

    def _forget(self, pair: str) -> None:
        found = self._approvals.pop(pair, None)
        if found is not None:
            self.give_back(found.request_id)

    def give_back(self, request_id: str) -> None:
        """This client will never use the answer to ``request_id``. The caller must have dropped
        the approval already. Nothing is sent here: :meth:`return_unused` does that."""
        self._unused.setdefault(request_id, None)

    def return_unused(self) -> int:
        """Between two rounds of the bot (TD-75): drop every approval still held, because no order
        came of it, and report all that will not be used, oldest first. It stops at the first one
        without a verified answer, or after one timeout; the rest goes with the next round. How
        many still wait. Until a report arrives, the approval keeps counting."""
        for pair in list(self._approvals):
            self._forget(pair)
        started = self._monotonic()
        waiting = {name: started if at is None else at for name, at in self._unused.items()}
        self._unused = {**waiting}
        for request_id, since in waiting.items():
            now = self._monotonic()
            if now - since <= UNUSED_SECONDS and (
                now - started >= self._timeout or not self._returned(request_id)
            ):
                break
            del self._unused[request_id]
        return len(self._unused)

    def _returned(self, request_id: str) -> bool:
        """The service has answered for good: taken (200), still in use (409), or not a request it
        takes from this account (400, 403)."""
        body = json.dumps(
            {"account_id": self._account_id, "request_id": request_id}, separators=(",", ":")
        ).encode()
        answer = self._post(PRACTICE_UNUSED_PATH, body)
        return not isinstance(answer, str) and answer[0] in {200, 400, 403, 409}

    def report_fill(self, fill: FilledOrder) -> bool:
        """Report one fill to the practice books; True once they hold it (a repeat is safe)."""
        return self._report(
            PRACTICE_FILLS_PATH,
            lambda: {
                "order": _order_body(fill.order),
                "quantity": _plain(fill.quantity),
                "price": _plain(fill.price),
                "filled_at": fill.filled_at.astimezone(UTC).isoformat(),
                "reported_at": datetime.now(UTC).isoformat(),
            },
        )

    def report_open_orders(self, orders: Sequence[PlacedOrder], listed_at: datetime) -> bool:
        """Report **every** order open at ``listed_at``; one left out has closed (S4-22). False
        if the books ignored the list because they hold a newer one (TD-45)."""
        return self._report(
            PRACTICE_ORDERS_PATH,
            lambda: {
                "listed_at": listed_at.astimezone(UTC).isoformat(),
                "open_orders": [_order_body(o) for o in orders],
            },
            results=frozenset({"recorded"}),
        )

    def configurations(self) -> dict[str, Any] | None:
        """S4-23: the approved configurations in force, as the service answers them; ``None``
        unless a verified 200 answers this very request (a fresh ``request_id``, as TD-36)."""
        request_id = self._new_request_id()
        body = json.dumps(
            {"account_id": self._account_id, "request_id": request_id}, separators=(",", ":")
        ).encode()
        answer = self._post(CONFIGURATIONS_PATH, body)
        if isinstance(answer, str) or answer[0] != 200:
            return None
        try:
            parsed = json.loads(answer[1])
        except ValueError:
            return None
        if not isinstance(parsed, dict) or parsed.get("request_id") != request_id:
            return None
        return parsed

    def report_closed_order(self, order: PlacedOrder) -> bool:
        """Report an exit order that closed without a fill (TD-51); a repeat is safe."""
        return self._report(
            PRACTICE_CLOSED_ORDERS_PATH,
            lambda: {"order": _order_body(order), "reported_at": datetime.now(UTC).isoformat()},
        )

    def heartbeat(self) -> bool:
        """The trading loop is running (S6-16)."""
        return self._report(PRACTICE_HEARTBEAT_PATH, dict)

    def report_signal(self, signal: Signal) -> bool:
        """Record one entry signal and what became of it (S4-26); a repeat is safe."""
        return self._report(
            PRACTICE_SIGNALS_PATH,
            lambda: {
                "strategy": self._strategy,
                "config_version": self._config_version,
                "symbol": signal.pair,
                "timeframe": signal.timeframe,
                "candle_at": signal.candle_at.astimezone(UTC).isoformat(),
                "entry_price": _plain(signal.entry_price),
                "stop_price": None if signal.stop_price is None else _plain(signal.stop_price),
                "outcome": signal.outcome,
                "reason": signal.reason,
                "request_id": signal.request_id,
            },
        )

    def _report(
        self,
        path: str,
        content: Callable[[], dict[str, Any]],
        results: frozenset[str] = frozenset({"recorded", "duplicate"}),
    ) -> bool:
        """True only for a verified 200 that says ``recorded`` with one of ``results``; never
        raises."""
        try:
            body = json.dumps(
                {"account_id": self._account_id, **content()}, separators=(",", ":")
            ).encode()
            answer = self._post(path, body)
            if isinstance(answer, str) or answer[0] != 200:
                return False
            parsed = json.loads(answer[1])
        except Exception:
            return False
        return (
            isinstance(parsed, dict)
            and parsed.get("recorded") is True
            and parsed.get("result") in results
        )

    def halt_reason(self) -> str | None:
        """None only for a verified 200 that says the account and platform are not halted; an
        unreachable, unverified (F1) or unreadable answer is ``halt_unknown``.

        TD-36 (#267): each check sends a fresh ``request_id`` (uuid4) inside the signed body and
        accepts only an answer whose signed body echoes it, so an answer captured for one check
        (a "not halted" from just before a halt was raised) is refused for any other."""
        request_id = self._new_request_id()
        body = json.dumps(
            {"account_id": self._account_id, "request_id": request_id}, separators=(",", ":")
        ).encode()
        answer = self._post(HALT_CHECK_PATH, body)
        if isinstance(answer, str) or answer[0] != 200:
            return HALT_UNKNOWN
        try:
            parsed = json.loads(answer[1])
        except ValueError:
            return HALT_UNKNOWN
        if not isinstance(parsed, dict) or not isinstance(parsed.get("reasons"), list):
            return HALT_UNKNOWN
        if parsed.get("request_id") != request_id:
            return HALT_UNKNOWN  # an answer to another check (replayed or reordered): no entry
        if parsed.get("halted") is False and parsed["reasons"] == []:
            return None
        return HALTED_BEFORE_SEND if parsed.get("halted") is True else HALT_UNKNOWN
