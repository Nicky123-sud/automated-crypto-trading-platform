"""Practice books: price check, a role for the feed, late order lists (TD-42, #344; TD-45, #351).

**Price check.** ``practice_fill_record`` refuses a fill whose price is far from the latest stored
bid of its pair (``price_far_from_market``, L2 as every refusal). ``practice_price_plausible``:

- bid and fill at most 60 seconds apart: from half to twice the bid. A bot that was off with an
  open stop fills it at the stop's own price, so the band must hold a move over days, not seconds;
- further apart (the feed or the bot was off): from a tenth to ten times the bid. An old bid must
  never lose a real exit, and no booked price can be impossible;
- no bid stored at all: nothing to compare with, so the other checks decide alone.

**Feed role.** ``feed_app`` (NOLOGIN) has only what ``engine.practicefeed`` uses: the capital row,
the bids, new equity snapshots, and the lock, balance, reconciliation and high-water functions. It
cannot read or write an approval, an order or a fill. The login is ``feed_login``
(``python -m db.roles provision-feed-login``).

**Late lists.** ``practice_report_seen(account, reported_at)`` moves the time of the newest order
list to a fill's or a closed order's report. A list made before that report then changes nothing;
before, it could show the order as open again and halt the account.

Revision ID: 0029
Revises: 0028 (TD-48, TD-49)
Create Date: 2026-12-25
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE FUNCTION practice_price_plausible(symbol text, price numeric, filled_at timestamptz)
    RETURNS boolean
    LANGUAGE sql STABLE SET search_path = pg_catalog, public AS $$
    SELECT coalesce((
        SELECT CASE
                 WHEN m.marked_at BETWEEN practice_price_plausible.filled_at - interval '60 seconds'
                                      AND practice_price_plausible.filled_at + interval '60 seconds'
                 THEN practice_price_plausible.price BETWEEN m.bid / 2 AND m.bid * 2
                 ELSE practice_price_plausible.price BETWEEN m.bid / 10 AND m.bid * 10
               END
          FROM public.practice_marks m
         WHERE m.symbol = practice_price_plausible.symbol), TRUE)
$$;
REVOKE ALL ON FUNCTION practice_price_plausible(text, numeric, timestamptz) FROM PUBLIC;

CREATE FUNCTION practice_report_seen(account uuid, reported_at timestamptz) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.practice_require(practice_report_seen.account);
    PERFORM public.practice_lock(practice_report_seen.account);
    -- A bot's clock ahead of ours must not make its next lists look old.
    INSERT INTO public.practice_order_lists AS l (account_id, listed_at)
    VALUES (practice_report_seen.account,
            least(practice_report_seen.reported_at, clock_timestamp()))
    ON CONFLICT (account_id) DO UPDATE SET listed_at = excluded.listed_at
     WHERE l.listed_at < excluded.listed_at;
END
$$;
REVOKE ALL ON FUNCTION practice_report_seen(uuid, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION practice_report_seen(uuid, timestamptz) TO risk_app;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'feed_app') THEN
        CREATE ROLE feed_app NOLOGIN NOBYPASSRLS;
    END IF;
END
$$;
GRANT USAGE ON SCHEMA public TO feed_app;
GRANT SELECT ON capital_floor_state TO feed_app;
GRANT SELECT, INSERT ON practice_marks TO feed_app;
GRANT UPDATE (bid, marked_at) ON practice_marks TO feed_app;
GRANT INSERT ON equity_snapshots TO feed_app;
GRANT SELECT (id, account_id, kind, trading_day) ON equity_snapshots TO feed_app;
GRANT EXECUTE ON FUNCTION practice_lock(uuid) TO feed_app;
GRANT EXECUTE ON FUNCTION practice_balances(uuid, bigint) TO feed_app;
GRANT EXECUTE ON FUNCTION practice_reconcile(uuid, text) TO feed_app;
GRANT EXECUTE ON FUNCTION capital_observe(uuid, numeric) TO feed_app;
-- The bids are now the feed's alone to write.
REVOKE INSERT, UPDATE ON practice_marks FROM risk_app;
"""

DOWNGRADE = r"""
GRANT INSERT, UPDATE ON practice_marks TO risk_app;
DROP FUNCTION practice_report_seen(uuid, timestamptz);
DROP FUNCTION practice_price_plausible(text, numeric, timestamptz);
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'feed_app') THEN
        REVOKE EXECUTE ON FUNCTION capital_observe(uuid, numeric) FROM feed_app;
        REVOKE EXECUTE ON FUNCTION practice_reconcile(uuid, text) FROM feed_app;
        REVOKE EXECUTE ON FUNCTION practice_balances(uuid, bigint) FROM feed_app;
        REVOKE EXECUTE ON FUNCTION practice_lock(uuid) FROM feed_app;
        REVOKE ALL ON equity_snapshots, practice_marks, capital_floor_state FROM feed_app;
        -- Column grants are not covered by a table-level REVOKE ALL.
        REVOKE SELECT (id, account_id, kind, trading_day) ON equity_snapshots FROM feed_app;
        REVOKE UPDATE (bid, marked_at) ON practice_marks FROM feed_app;
        REVOKE USAGE ON SCHEMA public FROM feed_app;
        DROP ROLE feed_app;
    END IF;
END
$$;
"""

# practice_fill_record as in 0024, with one more check after all the others.
BEFORE = """
    IF problem IS NOT NULL THEN
        INSERT INTO public.risk_events"""
PRICE_CHECK = """
    IF problem IS NULL AND NOT public.practice_price_plausible(practice_fill_record.symbol,
        practice_fill_record.price, practice_fill_record.filled_at)
    THEN
        problem := 'price_far_from_market';
    END IF;
"""


def _fill_record_0024() -> str:
    path = Path(__file__).with_name("0024_practice_account.py")
    spec = importlib.util.spec_from_file_location("migration_0024", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("migration 0024 is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    start = module.UPGRADE.index("CREATE FUNCTION practice_fill_record(")
    end = module.UPGRADE.index("$$;", start) + len("$$;")
    return str(module.UPGRADE[start:end]).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")


def _with_price_check(function: str) -> str:
    if function.count(BEFORE) != 1:
        raise RuntimeError("practice_fill_record of 0024 is not as expected")
    return function.replace(BEFORE, PRICE_CHECK + BEFORE)


def upgrade() -> None:
    op.execute(UPGRADE)
    op.execute(_with_price_check(_fill_record_0024()))


def downgrade() -> None:
    op.execute(_fill_record_0024())
    op.execute(DOWNGRADE)
