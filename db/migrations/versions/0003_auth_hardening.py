"""Auth hardening: session lookup by hash, auth audit function, least-privilege grants (S2-03).

- ``sessions`` gains two permissive policies keyed on ``app.session_hash`` (the SHA-256 hex of the
  cookie token, set with ``SET LOCAL``): a request holding only a cookie can read and revoke exactly
  that session row and nothing else (issue #115). A missing or wrong hash shows no row.
- ``record_auth_event`` is the only way ``api_app`` writes ``audit_log``. It writes platform rows
  (``account_id IS NULL``) for ``auth.*`` actions only, so the API never needs ``app.scope =
  'platform'`` before S2-04 decides who may set it.
- ``api_app`` keeps only the grants S2-03 uses (the S2-02 review's MEDIUM finding). Later tickets
  add what they need in their own migrations.
- ``totp_secrets.last_used_step`` records the last accepted TOTP time step, so a code is never
  accepted twice.

Migrations 0001 and 0002 are unchanged. The downgrade restores the 0002 shape exactly.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

UPGRADE = """
-- Session lookup by token hash (#115) ------------------------------------------------------------
-- Permissive, so they add to own_sessions. NULLIF makes an unset or empty setting NULL, and
-- id_hash = NULL is never true: no hash, no row (fail closed).
CREATE POLICY session_by_hash ON sessions FOR SELECT
    USING (id_hash = NULLIF(current_setting('app.session_hash', true), ''));
CREATE POLICY revoke_by_hash ON sessions FOR UPDATE
    USING (id_hash = NULLIF(current_setting('app.session_hash', true), ''))
    WITH CHECK (id_hash = NULLIF(current_setting('app.session_hash', true), ''));

-- 'owner' is added by S2-05 (WebAuthn).
ALTER TABLE sessions ADD CONSTRAINT sessions_role_context_check
    CHECK (role_context IN ('pending_totp', 'viewer', 'admin'));

ALTER TABLE totp_secrets ADD COLUMN last_used_step BIGINT;
COMMENT ON COLUMN totp_secrets.last_used_step IS
    'Last accepted TOTP time step; a code is accepted only for a later step (no replay)';

-- Auth audit events ------------------------------------------------------------------------------
-- Login events happen before an account is chosen, so they are platform rows. This function is
-- the narrow path for them: auth.* actions only, account_id always NULL, actor always 'api'.
-- SECURITY DEFINER runs as the table owner, which FORCE RLS still binds (unless a superuser), so
-- it sets app.scope for its own insert and restores the caller's value afterwards.
CREATE FUNCTION record_auth_event(actor_user_id uuid, action text, details jsonb)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    IF record_auth_event.action IS NULL
       OR left(record_auth_event.action, 5) <> 'auth.'
       OR length(record_auth_event.action) > 64
    THEN
        RAISE EXCEPTION 'record_auth_event: only auth.* actions are allowed';
    END IF;
    PERFORM set_config('app.scope', 'platform', true);
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (
        NULL,
        'api',
        record_auth_event.action,
        record_auth_event.actor_user_id,
        coalesce(record_auth_event.details, '{}'::jsonb)
    );
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
END
$$;
REVOKE ALL ON FUNCTION record_auth_event(uuid, text, jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION record_auth_event(uuid, text, jsonb) TO api_app;

-- Least-privilege grants for api_app -------------------------------------------------------------
-- Revoking a table privilege also revokes it on every column, so each GRANT (column) below is the
-- only write left on that table.
REVOKE INSERT, UPDATE ON users FROM api_app;
REVOKE UPDATE ON login_attempts FROM api_app;
REVOKE INSERT, UPDATE ON totp_secrets FROM api_app;
GRANT UPDATE (last_used_step) ON totp_secrets TO api_app;
REVOKE UPDATE ON sessions FROM api_app;
GRANT UPDATE (revoked_at) ON sessions TO api_app;
REVOKE INSERT, UPDATE ON webauthn_credentials FROM api_app;
REVOKE INSERT, UPDATE ON account_memberships, invitations FROM api_app;
REVOKE INSERT ON audit_log FROM api_app;
"""

# Restores the 0002 shape exactly: the 0002 grant statements are re-issued after clearing the
# narrowed ones (including the column grants).
DOWNGRADE = """
REVOKE ALL ON users, account_memberships, invitations, totp_secrets, webauthn_credentials,
    sessions, login_attempts, audit_log FROM api_app;
GRANT SELECT, INSERT, UPDATE ON users, account_memberships, invitations, totp_secrets,
    webauthn_credentials, sessions, login_attempts TO api_app;
GRANT SELECT, INSERT ON audit_log TO api_app;

DROP FUNCTION record_auth_event(uuid, text, jsonb);
ALTER TABLE totp_secrets DROP COLUMN last_used_step;
ALTER TABLE sessions DROP CONSTRAINT sessions_role_context_check;
DROP POLICY revoke_by_hash ON sessions;
DROP POLICY session_by_hash ON sessions;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
