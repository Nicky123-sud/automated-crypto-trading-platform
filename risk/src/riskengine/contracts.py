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
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

__all__ = [
    "CONTRACT_VERSION",
    "PAIRS",
    "ApprovalRequest",
    "ApprovalResponse",
    "DecimalString",
]

CONTRACT_VERSION: Final = "v1"
PAIRS: Final = ("BTC/USDT", "ETH/USDT", "BNB/USDT")  # A13, A30 (ADR-013)


def _positive(value: str) -> str:
    if Decimal(value) <= 0:
        raise ValueError("must be greater than zero")
    return value


# Plain decimal notation only: no exponent, no sign, no float. Pydantic does not turn a JSON
# number into a str, so a float in the body fails validation.
DecimalString = Annotated[
    str, StringConstraints(pattern=r"^\d{1,20}(\.\d{1,18})?$"), AfterValidator(_positive)
]


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: UUID
    account_id: UUID
    strategy: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    config_version: str = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")
    symbol: Literal["BTC/USDT", "ETH/USDT", "BNB/USDT"]
    side: Literal["buy"]  # long only (spot, no shorting); exits do not ask for an approval
    entry_price: DecimalString
    stop_price: DecimalString
    signal_ts: AwareDatetime  # a time zone is required


class ApprovalResponse(BaseModel):
    contract_version: Literal["v1"] = CONTRACT_VERSION
    decision: Literal["approve", "refuse"]
    reasons: list[str]
    quantity: str | None = None
    client_order_id: str | None = None
    risk_amount: str | None = None
    approval_id: UUID | None = None
