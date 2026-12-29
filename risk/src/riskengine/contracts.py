"""The approval contract, version 1 (S4-02, ADR-003, ADR-012).

A strategy never calls the exchange; it asks the risk service for an approval, per account.
Every money value is a **Decimal string** (NEW-6): a JSON number, a float, is refused.

Request ``POST /v1/approvals``::

    {"request_id", "account_id", "strategy", "config_version", "symbol", "side": "buy",
     "entry_price", "stop_price", "signal_ts"}

Response, always the same shape::

    {"contract_version": "v1", "decision": "approve" | "refuse", "reasons": [...],
     "quantity", "client_order_id", "risk_amount", "approval_id"}

**How a caller reads it (S4-09 relies on this):** only HTTP 200 with ``decision == "approve"`` is an
approval. Every other answer is a refusal: a 200 with ``refuse``, any other status, a timeout, a
body that does not parse. The service itself answers 200 with ``refuse`` for every invalid
request and every pipeline error, and 503 with a ``refuse`` body when it cannot record the
decision (database unavailable): an unrecorded decision is never an approval.

**Accepted notations (TD-30).** Only the documented forms are accepted; anything else is refused
as ``invalid_request`` before any check runs, so a value the caller and the service could read
differently never reaches a decision:

- money (``entry_price``, ``stop_price``): plain ASCII decimal, ``0`` or a non-zero digit first,
  at most 20 integer and 18 fractional digits, greater than zero. No sign, exponent, whitespace,
  non-ASCII digit or superfluous leading zero (``0.5`` and ``3100.050`` are accepted);
- ``signal_ts``: an ISO-8601 string ``YYYY-MM-DDTHH:MM:SS[.ffffff]`` with ``Z`` or ``+HH:MM`` /
  ``-HH:MM``. A JSON number or a numeric string (a Unix time) is refused;
- ``request_id``, ``account_id``: canonical lower-case hyphenated UUID strings, never the nil UUID.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Annotated, Any, Final, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

__all__ = [
    "CONTRACT_VERSION",
    "PAIRS",
    "ApprovalRequest",
    "ApprovalResponse",
    "CanonicalUUID",
    "DecimalString",
    "IsoTimestamp",
    "PracticeClosedOrder",
    "PracticeFill",
    "PracticeHeartbeat",
    "PracticeOrder",
    "PracticeOrders",
    "PracticeReport",
    "PracticeSignal",
    "PracticeUnusedApproval",
    "canonical_uuid",
    "unique_keys",
]

CONTRACT_VERSION: Final = "v1"
PAIRS: Final = ("BTC/USDT", "ETH/USDT", "BNB/USDT")  # A13, A30 (ADR-013)
MAX_OPEN_ORDERS: Final = 12  # one entry or one exit and one stop per pair, with room


def _positive(value: str) -> str:
    if Decimal(value) <= 0:
        raise ValueError("must be greater than zero")
    return value


# TD-30: every pattern spells its digits as [0-9]. ``\d`` would also match non-ASCII digits.
_UUID: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_NIL_UUID: Final = "00000000-0000-0000-0000-000000000000"
_TIMESTAMP: Final = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})"
)


def canonical_uuid(value: object) -> UUID | None:
    """``value`` as a UUID if it is a canonical lower-case hyphenated string other than the nil
    UUID; else None. The service records an invalid request's ids by the same rule."""
    if not isinstance(value, str) or value == _NIL_UUID or _UUID.fullmatch(value) is None:
        return None
    return UUID(value)


def _uuid_string(value: object) -> object:
    if canonical_uuid(value) is None:
        raise ValueError("must be a canonical lower-case hyphenated UUID string, not nil")
    return value


def _iso_string(value: object) -> object:
    if not isinstance(value, str) or _TIMESTAMP.fullmatch(value) is None:
        raise ValueError("must be an ISO-8601 string with an explicit offset")
    return value


CanonicalUUID = Annotated[UUID, BeforeValidator(_uuid_string)]
IsoTimestamp = Annotated[AwareDatetime, BeforeValidator(_iso_string)]

# Plain ASCII decimal notation only: no exponent, no sign, no float, no superfluous leading zero.
# Pydantic does not turn a JSON number into a str, so a float in the body fails validation.
DecimalString = Annotated[
    str,
    StringConstraints(pattern=r"^(0|[1-9][0-9]{0,19})(\.[0-9]{1,18})?$"),
    AfterValidator(_positive),
]


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: CanonicalUUID
    account_id: CanonicalUUID
    strategy: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    config_version: str = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")
    symbol: Literal["BTC/USDT", "ETH/USDT", "BNB/USDT"]
    side: Literal["buy"]  # long only (spot, no shorting); exits do not ask for an approval
    entry_price: DecimalString
    stop_price: DecimalString
    signal_ts: IsoTimestamp  # a time zone is required
    # S4-28: the hash of the code the bot loaded; without it no strategy test counts.
    code_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class ApprovalResponse(BaseModel):
    contract_version: Literal["v1"] = CONTRACT_VERSION
    decision: Literal["approve", "refuse"]
    reasons: list[str]
    quantity: str | None = None
    client_order_id: str | None = None
    risk_amount: str | None = None
    entry_price: str | None = None  # TD-37: the price an approval was sized at; None on a refusal
    approval_id: UUID | None = None


class PracticeOrder(BaseModel):
    """One simulated order of a practice account, as the bot placed it (ADR-017)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    order_ref: str = Field(pattern=r"^[A-Za-z0-9._:/-]{1,128}$")
    client_order_id: str | None = Field(pattern=r"^[A-Za-z0-9_-]{1,36}$")  # the approval's (buys)
    symbol: Literal["BTC/USDT", "ETH/USDT", "BNB/USDT"]
    side: Literal["buy", "sell"]
    order_type: Literal["limit", "market", "stop"]
    quantity: DecimalString
    price: DecimalString | None  # None exactly for a market order
    placed_at: IsoTimestamp

    @model_validator(mode="after")
    def _priced(self) -> Self:
        if (self.order_type == "market") != (self.price is None):
            raise ValueError("a price is needed unless the order is a market order")
        return self


class PracticeReport(BaseModel):
    """What a practice account's bot reports (ADR-017)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    account_id: CanonicalUUID


class PracticeHeartbeat(PracticeReport):
    """``POST /v1/practice/heartbeat`` (S6-16): the bot's trading loop is running."""


class PracticeUnusedApproval(PracticeReport):
    """``POST /v1/practice/unused-approvals`` (TD-75): the bot will never use the answer to its
    approval request ``request_id``, whether it saw that answer or not."""

    request_id: CanonicalUUID


class PracticeOrders(PracticeReport):
    """``POST /v1/practice/orders``: **every** order of the account that is open now."""

    listed_at: IsoTimestamp  # the bot's clock, as each order's placed_at
    open_orders: list[PracticeOrder] = Field(max_length=MAX_OPEN_ORDERS)

    @model_validator(mode="after")
    def _unique(self) -> Self:
        if len({order.order_ref for order in self.open_orders}) != len(self.open_orders):
            raise ValueError("an order is listed twice")
        return self


class PracticeFill(PracticeReport):
    """``POST /v1/practice/fills`` (ADR-017): one filled simulated order of a practice account.
    ``quantity`` and ``price`` are the fill's; ``order`` is the order as placed."""

    order: PracticeOrder
    quantity: DecimalString
    price: DecimalString
    filled_at: IsoTimestamp
    reported_at: IsoTimestamp  # when the bot reported it, the same clock as a list's listed_at


class PracticeClosedOrder(PracticeReport):
    """``POST /v1/practice/closed-orders`` (TD-51): an exit order that closed without a fill. A
    filled order arrives with its fill; Freqtrade deletes an entry that never filled."""

    order: PracticeOrder
    reported_at: IsoTimestamp  # as PracticeFill

    @model_validator(mode="after")
    def _exit(self) -> Self:
        if self.order.side != "sell":
            raise ValueError("only an exit order is reported without a fill")
        return self


class PracticeSignal(PracticeReport):
    """``POST /v1/practice/signals`` (S4-26): one entry signal of a practice account's bot and what
    became of it. ``request_id`` names the approval request that decided it, if one was sent."""

    strategy: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    config_version: str = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")
    symbol: Literal["BTC/USDT", "ETH/USDT", "BNB/USDT"]
    timeframe: str = Field(pattern=r"^[1-9][0-9]?[mhdw]$")
    candle_at: IsoTimestamp
    entry_price: DecimalString
    stop_price: DecimalString | None
    outcome: Literal["approved", "refused", "not_asked"]
    reason: str | None = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    request_id: CanonicalUUID | None

    @model_validator(mode="after")
    def _explained(self) -> Self:
        if (self.outcome == "approved") != (self.reason is None):
            raise ValueError("a reason is needed unless the signal was approved")
        if self.outcome == "approved" and self.request_id is None:
            raise ValueError("an approved signal names its approval request")
        return self


def unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A JSON object, refused if a key repeats (TD-30): no reader may see another value."""
    found: dict[str, Any] = {}
    for key, value in pairs:
        if key in found:
            raise ValueError("duplicate key")
        found[key] = value
    return found
