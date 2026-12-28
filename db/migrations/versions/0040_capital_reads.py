"""What the capital page reads (S4-13 Part C, #71; ADR-002, ADR-011).

The reads write, decide and move nothing. ``api_app`` still has no SELECT on ``capital_ledger``.
Both functions answer for the session's own account only (SQLSTATE 42501 otherwise) and return
named columns only:

- ``capital_postings``: the account's ledger rows, newest first, 1 to 100 a call, from below a time
  and id (two rows of one moment are never skipped or repeated). Any other detail stays in the
  database. A ``sweep_instruction`` is advice that moved nothing, so it is not a posting;
  ``sweep_instructions`` (0023) serves those.
- ``practice_cash``: the USDT in the books of a practice account, from ``practice_balances``; null
  for an account without such books, never zero.

Both filter by account explicitly, because a definer may bypass row-level security.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-27
"""

from __future__ import annotations

from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE FUNCTION capital_postings(account uuid, before_at timestamptz, before_id bigint,
                                 rows integer)
    RETURNS TABLE (id bigint, occurred_at timestamptz, entry_type text, amount numeric,
                   currency text, pair text, reverses text, in_result boolean)
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
#variable_conflict use_column
BEGIN
    IF capital_postings.account IS NULL
       OR capital_postings.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    RETURN QUERY
    SELECT l.id, l.occurred_at, l.entry_type, l.amount, l.currency,
           CASE WHEN l.details->>'pair' IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')
                THEN l.details->>'pair' END,
           CASE WHEN l.entry_type = 'reversal' AND l.details->>'reverses_type'
                     IN ('realised_pnl', 'fee', 'reconciliation_adjustment')
                THEN l.details->>'reverses_type' END,
           l.details->'included_in_pnl' IS NOT DISTINCT FROM 'true'::jsonb
      FROM public.capital_ledger l
     WHERE l.account_id = capital_postings.account AND l.entry_type <> 'sweep_instruction'
       AND (capital_postings.before_at IS NULL
            OR (l.occurred_at, l.id) < (capital_postings.before_at, capital_postings.before_id))
     ORDER BY l.occurred_at DESC, l.id DESC
     LIMIT least(greatest(coalesce(capital_postings.rows, 0), 1), 100);
END
$$;

CREATE FUNCTION practice_cash(account uuid) RETURNS numeric
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
BEGIN
    IF practice_cash.account IS NULL
       OR practice_cash.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.capital_floor_state c
                    WHERE c.account_id = practice_cash.account AND c.label = 'simulated')
    THEN
        RETURN NULL;
    END IF;
    RETURN (SELECT b.total FROM public.practice_balances(practice_cash.account) b
             WHERE b.asset = 'USDT');
END
$$;

REVOKE ALL ON FUNCTION capital_postings(uuid, timestamptz, bigint, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_cash(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION capital_postings(uuid, timestamptz, bigint, integer) TO api_app;
GRANT EXECUTE ON FUNCTION practice_cash(uuid) TO api_app;
"""

DOWNGRADE = r"""
DROP FUNCTION practice_cash(uuid);
DROP FUNCTION capital_postings(uuid, timestamptz, bigint, integer);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
