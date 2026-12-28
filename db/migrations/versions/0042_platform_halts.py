"""The platform owner's read of every halt (TD-64).

``platform_halts``: one row for the platform and one for each account, read only, for the admin
view of the emergency stop page. The page where the owner clears a halt could not say what is
halted, and could not name another person's account.

It crosses accounts on purpose, so the database checks the caller itself: the session's user must
be the platform owner (``app_require_platform_owner``). The policies on ``halt_state`` do not
change: the function sets the scope of one row at a time, as the 0013 functions do, and restores
it. An account's name comes back as it is stored (sealed, with its owner's wrapped data key); the
API opens it. An account without a halt row comes back with ``halted`` NULL, never left out.

Revision ID: 0042
Revises: 0038
Create Date: 2026-12-28
"""

from __future__ import annotations

from alembic import op

revision = "0042"
down_revision = "0038"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE FUNCTION platform_halts(actor uuid)
    RETURNS TABLE (scope text, account_id uuid, display_name text, name_ct bytea,
                   name_nonce bytea, name_key_user uuid, wrapped_dek bytea, dek_nonce bytea,
                   kek_version integer, halted boolean, level text, reason text,
                   set_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous_account TEXT := current_setting('app.account_id', true);
    previous_scope TEXT := current_setting('app.scope', true);
    target UUID;
BEGIN
    PERFORM public.app_require_platform_owner(platform_halts.actor);
    PERFORM set_config('app.scope', 'platform', true);
    RETURN QUERY
    SELECT 'platform'::text, NULL::uuid, NULL::text, NULL::bytea, NULL::bytea, NULL::uuid,
           NULL::bytea, NULL::bytea, NULL::integer, h.halted, h.level, h.reason, h.set_at
      FROM (SELECT 1) AS always
      LEFT JOIN public.halt_state h ON h.account_id IS NULL;
    PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
    FOR target IN SELECT a.id FROM public.accounts a ORDER BY a.created_at, a.id
    LOOP
        PERFORM set_config('app.account_id', target::text, true);
        RETURN QUERY
        SELECT 'account'::text, a.id, a.display_name, a.display_name_ct, a.display_name_nonce,
               a.display_name_key_user, k.wrapped_dek, k.nonce, k.kek_version,
               h.halted, h.level, h.reason, h.set_at
          FROM public.accounts a
          LEFT JOIN public.user_data_keys k ON k.user_id = a.display_name_key_user
          LEFT JOIN public.halt_state h ON h.account_id = a.id
         WHERE a.id = target;
    END LOOP;
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
END
$$;
REVOKE ALL ON FUNCTION platform_halts(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_halts(uuid) TO api_app;
"""

DOWNGRADE = """
DROP FUNCTION platform_halts(uuid);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
