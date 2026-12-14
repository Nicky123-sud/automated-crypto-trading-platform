"""Risk service skeleton: ``risk_app`` and ``risk_approvals`` (S4-02, #60; ADR-003, ADR-012).

- Role ``risk_app`` (NOLOGIN, NOBYPASSRLS): INSERT and SELECT on ``risk_approvals`` and
  ``risk_events``; SELECT and set-only UPDATE on ``halt_state`` (the 0002 guard lets only the table
  owner clear a halt). No grant on ``capital_ledger``, users, sessions, keys or exchange keys.
  The service logs in as ``risk_login`` (``python -m db.roles provision-risk-login``).
- ``risk_approvals``: one row per approval request and its decision, per account. FORCE RLS on
  ``app.account_id`` (the per-account rule of ADR-012) and append-only for the application roles
  (no UPDATE or DELETE grant to anyone but the owner, as for ``capital_ledger``).
  ``(account_id, request_id)`` is unique, so a repeated request finds its first decision.
  Quantities and amounts are NUMERIC (Decimal end to end).
- A refusal carries no quantity, order id or risk amount (a CHECK). In this ticket every decision
  is a refusal (``not_implemented``); approvals arrive with S4-03 to S4-06.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-09
"""

from __future__ import annotations

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

UPGRADE = r"""
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'risk_app') THEN
        CREATE ROLE risk_app NOLOGIN NOBYPASSRLS;
    END IF;
END
$$;
GRANT USAGE ON SCHEMA public TO risk_app;

CREATE TABLE risk_approvals (
    id                UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id        UUID        NOT NULL REFERENCES accounts (id),
    request_id        UUID        NOT NULL,
    contract_version  TEXT        NOT NULL CHECK (contract_version = 'v1'),
    strategy          TEXT        CHECK (length(strategy) <= 64),
    config_version    TEXT        CHECK (length(config_version) <= 64),
    symbol            TEXT        CHECK (symbol IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    side              TEXT        CHECK (side IN ('buy', 'sell')),
    entry_price       NUMERIC,
    stop_price        NUMERIC,
    signal_ts         TIMESTAMPTZ,
    decision          TEXT        NOT NULL CHECK (decision IN ('approve', 'refuse')),
    reasons           TEXT[]      NOT NULL CHECK (cardinality(reasons) >= 1),
    quantity          NUMERIC     CHECK (quantity > 0),
    client_order_id   TEXT        CHECK (length(client_order_id) BETWEEN 1 AND 36),
    risk_amount       NUMERIC     CHECK (risk_amount >= 0),
    decided_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (account_id, request_id),
    CHECK (decision = 'approve'
           OR (quantity IS NULL AND client_order_id IS NULL AND risk_amount IS NULL))
);
CREATE INDEX risk_approvals_account_decided ON risk_approvals (account_id, decided_at);
ALTER TABLE risk_approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_approvals FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON risk_approvals
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

REVOKE ALL ON risk_approvals FROM PUBLIC;
GRANT INSERT, SELECT ON risk_approvals, risk_events TO risk_app;
GRANT SELECT ON halt_state TO risk_app;
GRANT UPDATE (halted, level, reason, set_by, set_at) ON halt_state TO risk_app;
"""

DOWNGRADE = r"""
DROP TABLE risk_approvals;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'risk_app') THEN
        REVOKE ALL ON risk_events, halt_state FROM risk_app;
        -- Column grants are not covered by a table-level REVOKE ALL.
        REVOKE UPDATE (halted, level, reason, set_by, set_at) ON halt_state FROM risk_app;
        REVOKE USAGE ON SCHEMA public FROM risk_app;
        DROP ROLE risk_app;
    END IF;
END
$$;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
