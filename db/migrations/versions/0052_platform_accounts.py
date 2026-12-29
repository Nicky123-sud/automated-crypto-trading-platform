"""The platform owner's read of every trading account (S2-24, #490).

``platform_accounts``: one row for each account, read only, for the admin view's Accounts page: its
stored name, its owner's stored email, its status, whether it is halted and at which level, and when
it was made. No balance, order, position, limit or key, and no reason of a halt.

It crosses accounts on purpose, so the database checks the caller itself: the session's user must
be the platform owner (``app_require_platform_owner``). The policies on ``halt_state`` and
``account_memberships`` do not change: the function sets the scope of one account at a time, as
``platform_halts`` (0042) does, and restores it. Names and emails come back as they are stored
(sealed, with their owner's wrapped data key); the API opens them. An account without a halt row
comes back with ``halted`` NULL, never left out.

Rollback: the downgrade drops the function. No row is lost.

Revision ID: 0052
Revises: 0049
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "0052"
down_revision = "0049"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE FUNCTION platform_accounts(actor uuid)
    RETURNS TABLE (account_id uuid, status text, created_at timestamptz, display_name text,
                   name_ct bytea, name_nonce bytea, name_key_user uuid, owner_id uuid,
                   email_ct bytea, email_nonce bytea, wrapped_dek bytea, dek_nonce bytea,
                   kek_version integer, halted boolean, level text)
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous_account TEXT := current_setting('app.account_id', true);
    target UUID;
BEGIN
    PERFORM public.app_require_platform_owner(platform_accounts.actor);
    FOR target IN SELECT a.id FROM public.accounts a ORDER BY a.created_at, a.id
    LOOP
        PERFORM set_config('app.account_id', target::text, true);
        RETURN QUERY
        SELECT a.id, a.status, a.created_at, a.display_name, a.display_name_ct,
               a.display_name_nonce, a.display_name_key_user, u.id, u.email_ct, u.email_nonce,
               k.wrapped_dek, k.nonce, k.kek_version, h.halted, h.level
          FROM public.accounts a
          LEFT JOIN public.account_memberships m
                 ON m.account_id = a.id AND m.role = 'account_owner'
          LEFT JOIN public.users u ON u.id = m.user_id
          LEFT JOIN public.user_data_keys k ON k.user_id = u.id
          LEFT JOIN public.halt_state h ON h.account_id = a.id
         WHERE a.id = target;
    END LOOP;
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
END
$$;
REVOKE ALL ON FUNCTION platform_accounts(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_accounts(uuid) TO api_app;
"""

DOWNGRADE = """
DROP FUNCTION platform_accounts(uuid);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
