"""The ledger's reads and writes for one account (S4-13 Part A), as ``trading_app``.

``capital_ledger`` is append-only for ``trading_app`` (no UPDATE or DELETE grant, 0001): a
correction is a new ``reversal`` row, never an edit. ``amount`` is signed as its effect on the
account, except ``sweep_instruction``, which is advice and moves nothing. Migration 0023 makes
``(account_id, entry_type, reference)`` unique, so posting twice is a no-op, and refuses
``sweep_confirmed`` rows from ``trading_app``: only the account owner confirms, through the API.

Every statement filters by account explicitly as well as by row-level security (ADR-011 R1).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from sqlalchemy import Connection, text

from engine.ledger.accounting import FillRow
from engine.reconcile.classify import IN_FLIGHT_KINDS

__all__ = [
    "Entry",
    "Opening",
    "entries",
    "event",
    "fills",
    "insert",
    "opening",
    "reverse",
    "roundings",
]

# Runs that confirmed balances with nothing in flight: the reconciler's own baselines (S4-12).
_OPENING: Final = text(
    "SELECT r.id, r.balances, r.fills_through FROM reconciliation_runs r"
    " WHERE r.account_id = CAST(:a AS uuid) AND r.outcome <> 'stale'"
    " AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r.differences) x"
    "  WHERE x->>'kind' = ANY(:kinds) OR x->>'kind' LIKE 'unconfirmed\\_%')"
    " ORDER BY r.id LIMIT 1"
)
_ROUNDINGS: Final = text(
    "SELECT r.id, d->>'subject' AS asset, d->>'difference' AS difference"
    " FROM reconciliation_runs r, jsonb_array_elements(r.differences) d"
    " WHERE r.account_id = CAST(:a AS uuid) AND r.outcome <> 'stale'"
    " AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r.differences) x"
    "  WHERE x->>'kind' = ANY(:kinds) OR x->>'kind' LIKE 'unconfirmed\\_%')"
    " AND r.id > :after AND d->>'kind' = 'balance_rounding' ORDER BY r.id"
)


@dataclass(frozen=True)
class Entry:
    id: int
    entry_type: str
    amount: Decimal
    currency: str
    reference: str | None
    details: Mapping[str, object]

    @property
    def kind(self) -> str:
        """What the row counts as: a reversal counts as the type it reverses."""
        return str(self.details.get("reverses_type", self.entry_type))


@dataclass(frozen=True)
class Opening:
    """The first settled reconciliation: where the ledger-to-balance check starts from."""

    run_id: int
    balances: Mapping[str, Decimal]
    fills_through: int


def fills(conn: Connection, account: str, through: int) -> list[FillRow]:
    rows = conn.execute(
        text(
            "SELECT f.id, o.pair, o.side, f.quantity, f.price, f.fee, f.fee_asset, f.filled_at"
            " FROM fills f JOIN orders o ON o.id = f.order_id AND o.account_id = f.account_id"
            " WHERE f.account_id = CAST(:a AS uuid) AND f.id <= :through ORDER BY f.id"
        ),
        {"a": account, "through": through},
    ).all()
    return [
        FillRow(
            int(r.id),
            r.pair,
            r.side,
            Decimal(r.quantity),
            Decimal(r.price),
            Decimal(r.fee),
            r.fee_asset,
            r.filled_at,
        )
        for r in rows
    ]


def entries(conn: Connection, account: str) -> list[Entry]:
    rows = conn.execute(
        text(
            "SELECT id, entry_type, amount, currency, reference, details FROM capital_ledger"
            " WHERE account_id = CAST(:a AS uuid) ORDER BY id"
        ),
        {"a": account},
    ).all()
    return [
        Entry(int(r.id), r.entry_type, Decimal(r.amount), r.currency, r.reference, dict(r.details))
        for r in rows
    ]


def insert(  # noqa: PLR0913, PLR0917 - the row's columns
    conn: Connection,
    account: str,
    entry_type: str,
    amount: Decimal,
    currency: str,
    reference: str,
    details: Mapping[str, object],
) -> int | None:
    """The new row's id, or None when this reference was already posted (nothing is changed)."""
    row = conn.execute(
        text(
            "INSERT INTO capital_ledger"
            " (account_id, entry_type, amount, currency, reference, details)"
            " VALUES (CAST(:a AS uuid), :t, :n, :c, :r, CAST(:d AS jsonb))"
            " ON CONFLICT (account_id, entry_type, reference) WHERE reference IS NOT NULL"
            " DO NOTHING RETURNING id"
        ),
        {
            "a": account,
            "t": entry_type,
            "n": amount,
            "c": currency,
            "r": reference,
            "d": json.dumps(dict(details)),
        },
    ).first()
    return None if row is None else int(row.id)


def reverse(conn: Connection, account: str, entry_id: int, reason: str) -> int | None:
    """Correct a posting with a new row of the opposite amount; None if already reversed.

    Only postings are reversed: an instruction is replaced by the next one, and a confirmation is
    the owner's own statement."""
    original = next((e for e in entries(conn, account) if e.id == entry_id), None)
    if original is None:
        raise LookupError("no such ledger entry for this account")
    if original.entry_type not in ("realised_pnl", "fee", "reconciliation_adjustment"):
        raise ValueError("only a posting can be reversed")
    details: dict[str, object] = {
        **original.details,
        "reverses": original.id,
        "reverses_type": original.entry_type,
        "reason": reason[:200],
    }
    value = original.details.get("usdt_value")
    if value is not None:
        details["usdt_value"] = format(-Decimal(str(value)), "f")
    return insert(
        conn,
        account,
        "reversal",
        -original.amount,
        original.currency,
        f"entry:{original.id}",
        details,
    )


def opening(conn: Connection, account: str) -> Opening | None:
    row = conn.execute(_OPENING, {"a": account, "kinds": sorted(IN_FLIGHT_KINDS)}).first()
    if row is None:
        return None
    balances = {asset: Decimal(str(value)) for asset, value in dict(row.balances).items()}
    return Opening(int(row.id), balances, int(row.fills_through))


def roundings(conn: Connection, account: str, after_run: int) -> Sequence[tuple[int, str, Decimal]]:
    """``(run, asset, difference)`` of every explained rounding a settled run accepted since."""
    params = {"a": account, "kinds": sorted(IN_FLIGHT_KINDS), "after": after_run}
    rows = conn.execute(_ROUNDINGS, params).all()
    return [(int(r.id), str(r.asset), Decimal(str(r.difference))) for r in rows]


def event(conn: Connection, account: str, kind: str, details: Mapping[str, object]) -> None:
    conn.execute(
        text(
            "INSERT INTO risk_events (account_id, event_type, severity, details)"
            " VALUES (CAST(:a AS uuid), :k, 'warning', CAST(:d AS jsonb))"
        ),
        {"a": account, "k": kind, "d": json.dumps(dict(details))},
    )
