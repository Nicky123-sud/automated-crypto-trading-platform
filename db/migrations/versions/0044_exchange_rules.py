"""The exchange's order rules as it publishes them now, and an alert when they change (TD-69, #449).

``market_rules``: per pair, the price step, quantity step and minimums in the newest answer that
named the pair, and when it was asked. A value the answer did not have is NULL, which never equals
ours. No answer changes nothing: the row grows old, and an old row refuses entries.

Public market data, not per account: no row-level security. ``feed_app`` writes it and ``risk_app``
only reads it. Nothing here changes the rules the platform uses.

``alerts``: one new kind, ``exchange_rules_changed``. The downgrade removes the alerts of that kind.

Revision ID: 0044
Revises: 0040
Create Date: 2026-12-28
"""

from __future__ import annotations

from alembic import op

revision = "0044"
down_revision = "0040"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE TABLE market_rules (
    symbol       TEXT        PRIMARY KEY CHECK (symbol IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    seen_at      TIMESTAMPTZ NOT NULL,
    tick_size    NUMERIC     CHECK (tick_size > 0),
    step_size    NUMERIC     CHECK (step_size > 0),
    min_qty      NUMERIC     CHECK (min_qty > 0),
    min_notional NUMERIC     CHECK (min_notional > 0)
);
COMMENT ON TABLE market_rules IS 'TD-69: the order rules the exchange publishes now (no account)';
COMMENT ON COLUMN market_rules.seen_at IS 'before the request was sent';
REVOKE ALL ON market_rules FROM PUBLIC;
GRANT SELECT, INSERT ON market_rules TO feed_app;
GRANT UPDATE (seen_at, tick_size, step_size, min_qty, min_notional) ON market_rules TO feed_app;
GRANT SELECT ON market_rules TO risk_app;

ALTER TABLE alerts DROP CONSTRAINT alerts_kind_check;
ALTER TABLE alerts ADD CONSTRAINT alerts_kind_check CHECK (kind IN (
    'bot_silent', 'balance_unknown', 'stop_missing', 'halted', 'prices_stale', 'backup_failed',
    'disk_low', 'memory_low', 'exchange_rules_changed'));
"""

DOWNGRADE = """
ALTER TABLE alerts NO FORCE ROW LEVEL SECURITY;
DELETE FROM alerts WHERE kind = 'exchange_rules_changed';
ALTER TABLE alerts FORCE ROW LEVEL SECURITY;
ALTER TABLE alerts DROP CONSTRAINT alerts_kind_check;
ALTER TABLE alerts ADD CONSTRAINT alerts_kind_check CHECK (kind IN (
    'bot_silent', 'balance_unknown', 'stop_missing', 'halted',
    'prices_stale', 'backup_failed', 'disk_low', 'memory_low'));
DROP TABLE market_rules;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
