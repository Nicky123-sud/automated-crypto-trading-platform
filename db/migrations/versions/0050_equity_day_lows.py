"""The lowest equity of each UTC day, kept as it is recorded (S4-28, #426; ADR-019 question 5).

A strategy's pause compares the lowest equity since the owner's approval with the equity at its
start. The feed records equity every ten seconds, so reading every value would take longer each
month until the answer came too late for the bot. ``equity_day_lows`` holds one row per account
and day: the read then takes the days since the approval, and the single values of the first day
only.

A trigger on ``equity_snapshots`` keeps it, for ``periodic`` values. No service may write it;
``risk_app`` reads it, its session account only. The values from before are filled in here. The
downgrade drops it: everything in it can be computed again.

Revision ID: 0050
Revises: 0046 (0045 and 0047 to 0049 belong to open changes)
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "0050"
down_revision = "0046"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE equity_day_lows (
    account_id  UUID    NOT NULL REFERENCES accounts (id),
    trading_day DATE    NOT NULL,
    lowest      NUMERIC NOT NULL CHECK (lowest >= 0),
    PRIMARY KEY (account_id, trading_day)
);
COMMENT ON TABLE equity_day_lows IS
    'S4-28: the lowest periodic equity of each UTC day; written only by a trigger';

ALTER TABLE equity_snapshots NO FORCE ROW LEVEL SECURITY;
INSERT INTO equity_day_lows (account_id, trading_day, lowest)
    SELECT account_id, trading_day, min(equity) FROM equity_snapshots
     WHERE kind = 'periodic' GROUP BY account_id, trading_day;
ALTER TABLE equity_snapshots FORCE ROW LEVEL SECURITY;

ALTER TABLE equity_day_lows ENABLE ROW LEVEL SECURITY;
ALTER TABLE equity_day_lows FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON equity_day_lows
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

CREATE FUNCTION equity_day_low() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    INSERT INTO public.equity_day_lows AS d (account_id, trading_day, lowest)
    VALUES (NEW.account_id, NEW.trading_day, NEW.equity)
    ON CONFLICT (account_id, trading_day) DO UPDATE SET lowest = excluded.lowest
     WHERE excluded.lowest < d.lowest;
    RETURN NULL;
END
$$;
CREATE TRIGGER equity_day_low AFTER INSERT ON equity_snapshots
    FOR EACH ROW WHEN (NEW.kind = 'periodic') EXECUTE FUNCTION equity_day_low();

REVOKE ALL ON equity_day_lows FROM PUBLIC;
REVOKE ALL ON FUNCTION equity_day_low() FROM PUBLIC;
GRANT SELECT ON equity_day_lows TO risk_app;
"""

DOWNGRADE = """
DROP TRIGGER equity_day_low ON equity_snapshots;
DROP FUNCTION equity_day_low();
DROP TABLE equity_day_lows;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
