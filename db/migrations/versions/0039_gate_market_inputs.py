"""The permission gate's market data: order books, and read rights on candles (S4-28, #426).

ADR-019. ``market_books``: per pair, what the practice feed learned in its newest round: whether
every request was answered, whether the exchange says the pair is trading, and the order book. A
round without a usable book stores none; the one before it is not kept, so nothing old can stand in.

``market_rounds``: one row for all feeds of this installation. A feed takes a round only by claiming
it, so the market is asked once for everybody and not once per account. ``quiet_until`` is when the
exchange may be asked again after it said to slow down (429) or to stop (418), and survives a
restart. ``peak_weight`` is the most request units the exchange counted for this address in one
minute of ``peak_day``.

Public market data, not per account: no row-level security. ``feed_app`` writes both, ``risk_app``
only reads ``market_books`` and ``candles``.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-27
"""

from __future__ import annotations

from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE TABLE market_books (
    symbol   TEXT        PRIMARY KEY CHECK (symbol IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    asked_at TIMESTAMPTZ NOT NULL,
    answered BOOLEAN     NOT NULL,
    trading  BOOLEAN     NOT NULL,
    bids     JSONB       CHECK (jsonb_typeof(bids) = 'array'),
    asks     JSONB       CHECK (jsonb_typeof(asks) = 'array'),
    CHECK ((bids IS NULL) = (asks IS NULL))
);
COMMENT ON TABLE market_books IS 'ADR-019: the newest public order book per pair (no account)';
COMMENT ON COLUMN market_books.asked_at IS 'before the first request of the round was sent';

CREATE TABLE market_rounds (
    only_row    BOOLEAN     PRIMARY KEY DEFAULT TRUE CHECK (only_row),
    claimed_at  TIMESTAMPTZ NOT NULL DEFAULT '-infinity',
    quiet_until TIMESTAMPTZ NOT NULL DEFAULT '-infinity',
    peak_day    DATE        NOT NULL DEFAULT '-infinity',
    peak_weight INTEGER     NOT NULL DEFAULT 0 CHECK (peak_weight >= 0)
);
INSERT INTO market_rounds DEFAULT VALUES;
COMMENT ON TABLE market_rounds IS 'ADR-019: whose turn it is to ask the exchange, and when not to';

REVOKE ALL ON market_books, market_rounds FROM PUBLIC;
GRANT SELECT, INSERT ON market_books TO feed_app;
GRANT UPDATE (asked_at, answered, trading, bids, asks) ON market_books TO feed_app;
GRANT SELECT ON market_rounds TO feed_app;
GRANT UPDATE (claimed_at, quiet_until, peak_day, peak_weight) ON market_rounds TO feed_app;
GRANT SELECT ON market_books, candles TO risk_app;
"""

DOWNGRADE = """
REVOKE SELECT ON candles FROM risk_app;
DROP TABLE market_rounds;
DROP TABLE market_books;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
