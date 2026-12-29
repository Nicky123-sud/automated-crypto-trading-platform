"""Recording approval decisions in ``risk_approvals`` (S4-02, migration 0011).

The service connects as ``risk_login`` (member of ``risk_app``). Every write first sets
``app.account_id``, so row-level security confines it to the request's account. A repeated
``(account_id, request_id)`` does not record a second decision: the first one is returned.

TD-17: a repeated ``request_id`` whose fields differ from the first request's is not answered with
the first decision either: it is refused with ``request_id_reuse`` and nothing new is recorded, so
a caller cannot get a different answer by reusing an id.

TD-75: an approval that the practice bot gave back (``practice_unused_approvals``) is never answered
again: the same request is refused with ``approval_given_back``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.contracts import CONTRACT_VERSION
from riskengine.pipeline import Decision

__all__ = ["GIVEN_BACK", "REQUEST_ID_REUSE", "Recorded", "record"]

REQUEST_ID_REUSE = "request_id_reuse"
GIVEN_BACK = "approval_given_back"  # also the reason practice_unused_approval (0047) records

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
    "SELECT id, decision, reasons, quantity, client_order_id, risk_amount,"
    " strategy, config_version, symbol, side, entry_price, stop_price, signal_ts,"  # = _COLUMNS
    " EXISTS (SELECT 1 FROM practice_unused_approvals u WHERE u.account_id = :account_id"
    "  AND u.approval_id = risk_approvals.id) AS given_back"
    " FROM risk_approvals WHERE account_id = :account_id AND request_id = :request_id"
)


def _normal(name: str, value: object) -> object:
    """A field as comparable: prices as Decimal (``3100.050`` is ``3100.05``); the signal time
    arrives as an aware datetime and compares by instant."""
    if value is None:
        return None
    if name in ("entry_price", "stop_price"):
        return Decimal(str(value))
    return value


def _same_request(stored: Sequence[object], params: Mapping[str, object]) -> bool:
    return all(
        _normal(name, stored[i]) == _normal(name, params.get(name))
        for i, name in enumerate(_COLUMNS)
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
        refused = None if _same_request(row[6:], params) else REQUEST_ID_REUSE
        if row.given_back or tuple(row.reasons) == (GIVEN_BACK,):
            refused = GIVEN_BACK
        if refused is not None:
            return Recorded(
                approval_id=row[0],
                decision="refuse",
                reasons=(refused,),
                quantity=None,
                client_order_id=None,
                risk_amount=None,
                repeated=True,
            )
    return Recorded(
        approval_id=row[0],
        decision=str(row[1]),
        reasons=tuple(row[2]),
        quantity=row[3],
        client_order_id=row[4],
        risk_amount=row[5],
        repeated=repeated,
    )
