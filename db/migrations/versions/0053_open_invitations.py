"""The platform owner sees the open invitations and withdraws one (S2-25, #491).

``invitations`` gets ``withdrawn_at``. Two functions for ``api_app``, both for the platform owner of
the session only (``app_require_platform_owner``):

- ``platform_invitations``: the open invitations (not used, not withdrawn, not run out): id, the
  pending account name, when it was made and when it runs out. No token, link or address.
- ``platform_withdraw_invitation``: under a lock on the invitation's row, marks it withdrawn, clears
  the pending name and the hash of the address, and **replaces the token's hash** by a random value
  that belongs to no token. ``accept_invitation`` (0009) looks the row up by that hash and locks it,
  so it is unchanged: a withdrawn link is an unknown link, also for an acceptance that was already
  waiting for the row. If the acceptance came first, the withdrawal answers ``used``.

Result of a withdrawal: ok | unchanged (withdrawn before, or run out) | used | not_found.

Rollback: the downgrade drops the functions and the column. A withdrawn invitation stays useless,
because its token's hash is gone.

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None

UPGRADE = """
ALTER TABLE invitations
    ADD COLUMN withdrawn_at TIMESTAMPTZ,
    ADD CONSTRAINT invitations_used_or_withdrawn CHECK (used_at IS NULL OR withdrawn_at IS NULL);
COMMENT ON COLUMN invitations.withdrawn_at IS
    'S2-25: withdrawn by the platform owner; its token hash was replaced by a random value';

CREATE FUNCTION platform_invitations(actor uuid)
    RETURNS TABLE (id uuid, account_name text, created_at timestamptz, expires_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM public.app_require_platform_owner(platform_invitations.actor);
    PERFORM set_config('app.scope', 'platform', true);  -- invitations are platform rows
    RETURN QUERY
    SELECT i.id, i.account_display_name, i.created_at, i.expires_at
      FROM public.invitations i
     WHERE i.used_at IS NULL AND i.withdrawn_at IS NULL AND i.expires_at > now()
     ORDER BY i.created_at DESC, i.id;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
END
$$;

CREATE FUNCTION platform_withdraw_invitation(actor uuid, invitation uuid) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
    inv public.invitations%ROWTYPE;
    outcome TEXT;
BEGIN
    PERFORM public.app_require_platform_owner(platform_withdraw_invitation.actor);
    PERFORM set_config('app.scope', 'platform', true);
    SELECT * INTO inv FROM public.invitations i
     WHERE i.id = platform_withdraw_invitation.invitation
       FOR UPDATE;
    IF NOT FOUND THEN
        outcome := 'not_found';
    ELSIF inv.used_at IS NOT NULL THEN
        outcome := 'used';
    ELSIF inv.withdrawn_at IS NOT NULL OR inv.expires_at <= now() THEN
        outcome := 'unchanged';
    ELSE
        UPDATE public.invitations i
           SET withdrawn_at = now(), account_display_name = NULL, email_hash = NULL,
               token_hash = encode(
                   sha256(convert_to(gen_random_uuid()::text || gen_random_uuid()::text, 'UTF8')),
                   'hex')
         WHERE i.id = inv.id;
        outcome := 'ok';
    END IF;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN outcome;
END
$$;

REVOKE ALL ON FUNCTION platform_invitations(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_withdraw_invitation(uuid, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_invitations(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION platform_withdraw_invitation(uuid, uuid) TO api_app;
"""

DOWNGRADE = """
DROP FUNCTION platform_withdraw_invitation(uuid, uuid);
DROP FUNCTION platform_invitations(uuid);
ALTER TABLE invitations
    DROP CONSTRAINT invitations_used_or_withdrawn,
    DROP COLUMN withdrawn_at;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
