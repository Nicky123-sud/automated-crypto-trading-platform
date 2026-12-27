"""Market data status and gaps, and the market-data login's group (S3-15, #324).

``market_data_status``: when each stored series was last complete, for the health page (S2-17).
``market_data_gaps``: every hole that was found. A candle hole that is filled later keeps its row
and gets ``closed_at``; a hole in the order books or the trades cannot be filled and stays open.
A series is a candle timeframe, ``book`` or ``trades``. Public market data, not per account.

``market_app`` (NOLOGIN) has only what the two market-data services use: it adds public market data
and can never change or delete it, and it reads no account, order, session or halt.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-27
"""

from __future__ import annotations

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE TABLE market_data_status (
    exchange        TEXT        NOT NULL,
    symbol          TEXT        NOT NULL,
    series          TEXT        NOT NULL CHECK (series IN
                        ('1m', '5m', '15m', '1h', '4h', '1d', 'book', 'trades')),
    newest_at       TIMESTAMPTZ NOT NULL,
    last_success_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (exchange, symbol, series)
);
COMMENT ON COLUMN market_data_status.newest_at IS
    'exchange time of the newest stored row (a candle: its open time)';
COMMENT ON COLUMN market_data_status.last_success_at IS
    'when the newest closed candle was last known to be stored, or the last recording';

CREATE TABLE market_data_gaps (
    exchange  TEXT        NOT NULL,
    symbol    TEXT        NOT NULL,
    series    TEXT        NOT NULL CHECK (series IN
                  ('1m', '5m', '15m', '1h', '4h', '1d', 'book', 'trades')),
    gap_start TIMESTAMPTZ NOT NULL,
    gap_end   TIMESTAMPTZ NOT NULL,
    missing   BIGINT      NOT NULL CHECK (missing > 0),
    found_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    closed_at TIMESTAMPTZ,
    PRIMARY KEY (exchange, symbol, series, gap_start),
    CHECK (gap_end >= gap_start)
);
COMMENT ON TABLE market_data_gaps IS
    'candles: first and last missing open time; book and trades: last row before, first row after';

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'market_app') THEN
        CREATE ROLE market_app NOLOGIN NOBYPASSRLS;
    END IF;
END
$$;
GRANT USAGE ON SCHEMA public TO market_app;
GRANT SELECT, INSERT ON candles, orderbook_snapshots, public_trades TO market_app;
GRANT SELECT, INSERT ON market_data_status, market_data_gaps TO market_app;
GRANT UPDATE (newest_at, last_success_at) ON market_data_status TO market_app;
GRANT UPDATE (gap_end, missing, closed_at) ON market_data_gaps TO market_app;
GRANT SELECT ON market_data_status, market_data_gaps TO api_app;
"""

DOWNGRADE = """
DROP TABLE market_data_gaps;
DROP TABLE market_data_status;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'market_app') THEN
        REVOKE ALL ON candles, orderbook_snapshots, public_trades FROM market_app;
        REVOKE USAGE ON SCHEMA public FROM market_app;
        DROP ROLE market_app;
    END IF;
END
$$;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
