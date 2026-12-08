"""The retention schedule example (TD-07, A48 condition 8): no invented statutory period."""

from __future__ import annotations

import tomllib
from pathlib import Path

SCHEDULE = Path(__file__).resolve().parents[2] / "config" / "retention.example.toml"
PENDING = "pending-legal-review"
REQUIRED = {"holds_personal_data", "erasure", "legal_basis", "retention_period"}


def test_every_period_and_legal_basis_is_pending_legal_review() -> None:
    records = tomllib.loads(SCHEDULE.read_text(encoding="utf-8"))["records"]
    assert records, "the schedule lists record types"
    for name, record in records.items():
        assert set(record) == REQUIRED, name
        assert record["retention_period"] == PENDING, name
        assert record["legal_basis"] == PENDING, name


def test_financial_trading_and_audit_records_are_never_deleted_by_erasure() -> None:
    records = tomllib.loads(SCHEDULE.read_text(encoding="utf-8"))["records"]
    for name in ("audit_log", "capital_ledger", "risk_events", "orders_and_fills"):
        assert "never deleted" in records[name]["erasure"], name
