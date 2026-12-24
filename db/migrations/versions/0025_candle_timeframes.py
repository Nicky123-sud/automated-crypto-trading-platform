"""Candles for 15m and 4h (S3-14, #323; owner's directive, 24 Dec 2026).

The five research timeframes are 5m, 15m, 1h, 4h and 1d; 1m stays for calibration. Only the
``candles.timeframe`` check changes. A downgrade refuses while 15m or 4h rows exist: it never
deletes data. Public market data only, no grant or policy changes.

Revision ID: 0025
Revises: 0023 (S4-13 Part A). 0024 is the practice account's (PR #341): when that merges first,
``down_revision`` here becomes "0024" as this branch is brought up to date.
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0025"
down_revision = "0023"
branch_labels = None
depends_on = None

UPGRADE = """
ALTER TABLE candles DROP CONSTRAINT candles_timeframe_check;
ALTER TABLE candles ADD CONSTRAINT candles_timeframe_check
    CHECK (timeframe IN ('1m', '5m', '15m', '1h', '4h', '1d'));
"""

DOWNGRADE = """
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM candles WHERE timeframe IN ('15m', '4h')) THEN
        RAISE EXCEPTION 'candles holds 15m or 4h rows; delete them deliberately first';
    END IF;
END
$$;
ALTER TABLE candles DROP CONSTRAINT candles_timeframe_check;
ALTER TABLE candles ADD CONSTRAINT candles_timeframe_check
    CHECK (timeframe IN ('1m', '5m', '1h', '1d'));
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
