"""Recording approval decisions in ``risk_approvals`` (S4-02, migration 0011).

The service connects as ``risk_login`` (member of ``risk_app``). Every write first sets
``app.account_id``, so row-level security confines it to the request's account. A repeated
``(account_id, request_id)`` does not record a second decision: the first one is returned.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.contracts import CONTRACT_VERSION
from riskengine.pipeline import Decision

__all__ = ["Recorded", "record"]

_COLUMNS = (
    "strategy",
    "config_version",
    "symbol",
    "side",
    "entry_price",
    "stop_price",
    "signal_ts",
)


@dataclass(frozen=True)
class Recorded:
    approval_id: UUID
    decision: str
    reasons: tuple[str, ...]
    quantity: Decimal | None
    client_order_id: str | None
    risk_amount: Decimal | None
    repeated: bool


_INSERT = text(
    "INSERT INTO risk_approvals (account_id, request_id, contract_version, strategy,"
    " config_version, symbol, side, entry_price, stop_price, signal_ts, decision, reasons,"
    " quantity, client_order_id, risk_amount)"
    " VALUES (:account_id, :request_id, :contract_version, :strategy, :config_version, :symbol,"
    " :side, :entry_price, :stop_price, :signal_ts, :decision, :reasons, :quantity,"
    " :client_order_id, :risk_amount)"
    " ON CONFLICT (account_id, request_id) DO NOTHING"
    " RETURNING id, decision, reasons, quantity, client_order_id, risk_amount"
)
_EXISTING = text(
    "SELECT id, decision, reasons, quantity, client_order_id, risk_amount FROM risk_approvals"
    " WHERE account_id = :account_id AND request_id = :request_id"
)


async def record(
    conn: AsyncConnection,
    account_id: UUID,
    request_id: UUID,
    fields: Mapping[str, object],
    decision: Decision,
) -> Recorded:
    """Record ``decision`` for the request (or return the first one recorded for it)."""
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )
    params: dict[str, object] = {name: fields.get(name) for name in _COLUMNS}
    params.update(
        account_id=account_id,
        request_id=request_id,
        contract_version=CONTRACT_VERSION,
        decision=decision.decision,
        reasons=list(decision.reasons),
        quantity=decision.quantity,
        client_order_id=decision.client_order_id,
        risk_amount=decision.risk_amount,
    )
    row = (await conn.execute(_INSERT, params)).one_or_none()
    repeated = row is None
    if row is None:
        row = (
            await conn.execute(_EXISTING, {"account_id": account_id, "request_id": request_id})
        ).one()
    return Recorded(
        approval_id=row[0],
        decision=str(row[1]),
        reasons=tuple(row[2]),
        quantity=row[3],
        client_order_id=row[4],
        risk_amount=row[5],
        repeated=repeated,
    )
