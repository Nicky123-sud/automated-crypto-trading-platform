"""The risk service can ask whether its caller's account is active (TD-33, #261, finding L-1).

TD-33 requirement 5: a caller key mapped to a **disabled** account is refused. Disabling an
account (0008) raises its L2 halt, which already refuses entries; but the owner may clear that
halt while the account is still disabled (0013's ``platform_clear_halt`` does not look at the
status), so the halt alone is not enough.

``risk_app`` has no SELECT on ``accounts`` and gets none: ``risk_account_active(account)``
(``SECURITY DEFINER``) answers one boolean, for the session's own account only
(``app_account_id()``; SQLSTATE 42501 otherwise). An account that does not exist is not active.
It reads only; no status is added or changed.

Revision ID: 0022
Revises: 0021 (S4-06 Part A)
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE FUNCTION risk_account_active(account uuid) RETURNS boolean
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF risk_account_active.account IS NULL
       OR risk_account_active.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    RETURN EXISTS (
        SELECT 1 FROM public.accounts a
         WHERE a.id = risk_account_active.account AND a.status = 'active'
    );
END
$$;
REVOKE ALL ON FUNCTION risk_account_active(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION risk_account_active(uuid) TO risk_app;
"""

DOWNGRADE = "DROP FUNCTION risk_account_active(uuid);"


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
