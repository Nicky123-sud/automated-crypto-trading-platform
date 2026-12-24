"""Why the bot is not trading: the API reads the permission gate's latest reasons (S4-06 Part A).

The risk service records each permission-gate refusal in ``risk_events``
(``event_type = 'permission_gate_refusal'``, details: strategy, pair, reasons). ``api_app`` has
no SELECT on ``risk_events`` and gets none: ``not_trading_because()`` (``SECURITY DEFINER``)
returns only the latest such refusal per strategy and pair, for the session's own account
(``app_account_id()``, filtered explicitly because the definer bypasses row-level security), and
no other column or event. ``api_app`` may only execute it.

Revision ID: 0021
Revises: 0020 (TD-35; stacked on its PR, which is stacked on #309's 0019, until they merge)
Create Date: 2026-12-15
"""

from __future__ import annotations

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE FUNCTION not_trading_because()
    RETURNS TABLE (strategy text, pair text, reasons text[], as_of timestamptz)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT DISTINCT ON (e.details->>'strategy', e.details->>'pair')
           e.details->>'strategy',
           e.details->>'pair',
           ARRAY(SELECT jsonb_array_elements_text(e.details->'reasons')),
           e.occurred_at
      FROM public.risk_events e
     WHERE e.account_id = public.app_account_id()
       AND e.event_type = 'permission_gate_refusal'
       AND jsonb_typeof(e.details->'reasons') = 'array'
     ORDER BY e.details->>'strategy', e.details->>'pair', e.occurred_at DESC, e.id DESC
$$;
REVOKE ALL ON FUNCTION not_trading_because() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION not_trading_because() TO api_app;
"""

DOWNGRADE = "DROP FUNCTION not_trading_because();"


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
