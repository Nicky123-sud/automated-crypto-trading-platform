"""A signed-in user changes their own password (TD-31 Part A, #254; A66).

``auth_change_password(user_id, old_hash, new_hash)`` replaces the password hash and, in the same
statement block, revokes every session and every remembered device of that user. It answers how many
signed-in sessions were ended, or NULL when nothing was changed:

- only for the user of this transaction (``app.user_id``), so never for someone else;
- only while ``old_hash`` is still the stored hash, so of two changes at once exactly one succeeds;
- never for a disabled or erased user.

``api_app`` still has no right to read or write ``users``; the API checks the current password and
the authenticator code first.

Revision ID: 0031
Revises: 0030 (TD-32)
Create Date: 2026-12-25
"""

from __future__ import annotations

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE FUNCTION auth_change_password(user_id uuid, old_hash text, new_hash text) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    ended INTEGER;
BEGIN
    UPDATE public.users u SET password_hash = auth_change_password.new_hash
     WHERE u.id = auth_change_password.user_id
       AND u.id = public.app_user_id()
       AND u.password_hash = auth_change_password.old_hash
       AND u.disabled_at IS NULL
       AND u.erased_at IS NULL;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    -- app.user_id is this user, so FORCE row-level security shows exactly their rows.
    WITH revoked AS (
        UPDATE public.sessions s SET revoked_at = now()
         WHERE s.user_id = auth_change_password.user_id AND s.revoked_at IS NULL
        RETURNING s.role_context, s.expires_at
    )
    SELECT count(*) INTO ended FROM revoked r
     WHERE r.role_context <> 'pending_totp' AND r.expires_at > now();
    UPDATE public.login_devices d SET revoked_at = now()
     WHERE d.user_id = auth_change_password.user_id AND d.revoked_at IS NULL;
    RETURN ended;
END
$$;
REVOKE ALL ON FUNCTION auth_change_password(uuid, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_change_password(uuid, text, text) TO api_app;
"""

DOWNGRADE = "DROP FUNCTION auth_change_password(uuid, text, text);"


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
