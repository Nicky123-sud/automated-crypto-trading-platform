"""The market-data services keep the silence the exchange asked for (TD-65, #445; ADR-019).

Every service on this computer reaches Binance from one address, so a request to slow down (429) or
to stop (418) is for all of them. ``market_rounds.quiet_until`` (0039) holds its end; until now only
the practice feed read and wrote it.

``market_app`` may read that one column. It cannot change the table: ``market_silence`` moves the
end later, never earlier and at most three days from now, the longest ban Binance documents.

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-28
"""

from __future__ import annotations

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE FUNCTION market_silence(wait_seconds INTEGER) RETURNS void
    LANGUAGE sql STRICT SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp
    AS $$
    UPDATE public.market_rounds SET quiet_until = greatest(
        quiet_until,
        clock_timestamp() + make_interval(secs => least(wait_seconds, 259200)));
$$;
COMMENT ON FUNCTION market_silence IS 'TD-65: nobody asks the exchange for this many seconds';
REVOKE ALL ON FUNCTION market_silence FROM PUBLIC;
GRANT EXECUTE ON FUNCTION market_silence TO market_app;
GRANT SELECT (quiet_until) ON market_rounds TO market_app;
"""

DOWNGRADE = """
REVOKE SELECT (quiet_until) ON market_rounds FROM market_app;
DROP FUNCTION market_silence;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
