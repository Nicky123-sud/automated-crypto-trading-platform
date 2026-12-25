"""A one-time link for a forgotten password, made by the platform owner (TD-54, #381).

Owner decision, 25 Dec 2026: the platform owner creates the link with a security key; the person
sets a new password and still needs their authenticator code.

``password_resets`` holds at most one link per user, as the HMAC of its token. ``api_app`` has no
right on the table; it calls four functions:

- ``platform_create_password_reset(actor, target, token_hash)``: the platform owner only, for a
  user who is not a platform owner, disabled or erased. A new link replaces the earlier one. It
  works for 24 hours.
- ``auth_password_reset_user(token_hash, email_hash)``: whose link this is, or why it is refused.
- ``auth_password_reset_failed(token_hash)``: counts a wrong authenticator code; the fifth ends the
  link, so whoever holds a link cannot try codes for a day.
- ``auth_reset_password(token_hash, email_hash, new_hash)``: replaces the password hash and revokes
  every session and remembered device of that user, in one transaction. It answers how many
  signed-in sessions ended, or NULL when nothing changed.

A trigger on ``users`` ends the open link whenever that user's password changes or the user is
disabled or erased, by whichever path. That is also what makes a link work once.

Rollback: the downgrade drops the table (open links stop working) and the functions.

Revision ID: 0032
Revises: 0031 (TD-31 Part A)
Create Date: 2026-12-25
"""

from __future__ import annotations

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE password_resets (
    user_id      UUID        PRIMARY KEY REFERENCES users (id),
    token_hash   TEXT        NOT NULL UNIQUE CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    created_by   UUID        NOT NULL REFERENCES users (id),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   TIMESTAMPTZ NOT NULL,
    failed_codes INTEGER     NOT NULL DEFAULT 0 CHECK (failed_codes >= 0),
    CHECK (expires_at > created_at)
);
COMMENT ON TABLE password_resets IS
    'TD-54: the one open password-reset link of a user; only the HMAC of its token';

-- Platform rows, like invitations: only the functions below touch them.
ALTER TABLE password_resets ENABLE ROW LEVEL SECURITY;
ALTER TABLE password_resets FORCE ROW LEVEL SECURITY;
CREATE POLICY platform_rows ON password_resets
    USING (app_platform_scope())
    WITH CHECK (app_platform_scope());

-- result: ok | not_found | platform_owner | disabled | erased
CREATE FUNCTION platform_create_password_reset(actor uuid, target uuid, token_hash text)
    RETURNS TABLE (result text, expires_at timestamptz)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    found_user public.users%ROWTYPE;
    refusal TEXT;
    until TIMESTAMPTZ := now() + interval '24 hours';
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM public.app_require_platform_owner(platform_create_password_reset.actor);
    -- Locked, so a link is never created for a user who is being disabled or erased.
    SELECT * INTO found_user FROM public.users u
     WHERE u.id = platform_create_password_reset.target FOR UPDATE;
    refusal := CASE
        WHEN NOT FOUND THEN 'not_found'
        WHEN found_user.platform_role = 'owner' THEN 'platform_owner'
        WHEN found_user.erased_at IS NOT NULL THEN 'erased'
        WHEN found_user.disabled_at IS NOT NULL THEN 'disabled'
    END;
    IF refusal IS NOT NULL THEN
        RETURN QUERY SELECT refusal, NULL::timestamptz;
        RETURN;
    END IF;
    PERFORM set_config('app.scope', 'platform', true);
    INSERT INTO public.password_resets AS r (user_id, token_hash, created_by, expires_at)
    VALUES (platform_create_password_reset.target, platform_create_password_reset.token_hash,
            platform_create_password_reset.actor, until)
    ON CONFLICT ON CONSTRAINT password_resets_pkey DO UPDATE
       SET token_hash = excluded.token_hash, created_by = excluded.created_by,
           created_at = now(), expires_at = excluded.expires_at, failed_codes = 0;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN QUERY SELECT 'ok'::text, until;
END
$$;

-- result: ok | unknown | expired | email_mismatch | not_allowed. user_id only when ok.
CREATE FUNCTION auth_password_reset_user(token_hash text, email_hash text)
    RETURNS TABLE (result text, user_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    link public.password_resets%ROWTYPE;
    owner_row public.users%ROWTYPE;
    outcome TEXT;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    SELECT * INTO link FROM public.password_resets r
     WHERE r.token_hash = auth_password_reset_user.token_hash;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    SELECT * INTO owner_row FROM public.users u WHERE u.id = link.user_id;
    outcome := CASE
        WHEN link.user_id IS NULL THEN 'unknown'
        WHEN link.expires_at <= now() THEN 'expired'
        WHEN owner_row.email_hash IS DISTINCT FROM auth_password_reset_user.email_hash
            THEN 'email_mismatch'
        WHEN owner_row.disabled_at IS NOT NULL OR owner_row.erased_at IS NOT NULL
             OR owner_row.platform_role = 'owner' THEN 'not_allowed'
        ELSE 'ok'
    END;
    RETURN QUERY SELECT outcome, CASE WHEN outcome = 'ok' THEN link.user_id END;
END
$$;

CREATE FUNCTION auth_password_reset_failed(token_hash text) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    failures INTEGER;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    UPDATE public.password_resets r SET failed_codes = r.failed_codes + 1
     WHERE r.token_hash = auth_password_reset_failed.token_hash
    RETURNING r.failed_codes INTO failures;
    IF failures >= 5 THEN
        DELETE FROM public.password_resets r
         WHERE r.token_hash = auth_password_reset_failed.token_hash;
    END IF;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN coalesce(failures >= 5, false);
END
$$;

CREATE FUNCTION auth_reset_password(token_hash text, email_hash text, new_hash text)
    RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target UUID;
    ended INTEGER;
    previous TEXT := current_setting('app.user_id', true);
BEGIN
    -- The user row is locked first and the link read again after it: of two uses at once the
    -- second one waits here, and then finds that the first one ended the link.
    PERFORM 1 FROM public.users u
     WHERE u.email_hash = auth_reset_password.email_hash FOR NO KEY UPDATE;
    SELECT f.user_id INTO target FROM public.auth_password_reset_user(
        auth_reset_password.token_hash, auth_reset_password.email_hash) f;
    IF target IS NULL THEN
        RETURN NULL;
    END IF;
    UPDATE public.users u SET password_hash = auth_reset_password.new_hash WHERE u.id = target;
    -- Sessions and devices are per user under FORCE RLS: act as that user for these statements.
    PERFORM set_config('app.user_id', target::text, true);
    WITH revoked AS (
        UPDATE public.sessions s SET revoked_at = now()
         WHERE s.user_id = target AND s.revoked_at IS NULL
        RETURNING s.role_context, s.expires_at
    )
    SELECT count(*) INTO ended FROM revoked r
     WHERE r.role_context <> 'pending_totp' AND r.expires_at > now();
    UPDATE public.login_devices d SET revoked_at = now()
     WHERE d.user_id = target AND d.revoked_at IS NULL;
    PERFORM set_config('app.user_id', coalesce(previous, ''), true);
    RETURN ended;
END
$$;

CREATE FUNCTION users_end_password_reset() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    DELETE FROM public.password_resets r WHERE r.user_id = NEW.id;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN NULL;
END
$$;
CREATE TRIGGER users_end_password_reset
    AFTER UPDATE OF password_hash, disabled_at, erased_at ON users
    FOR EACH ROW
    WHEN (NEW.password_hash IS DISTINCT FROM OLD.password_hash
          OR NEW.disabled_at IS NOT NULL OR NEW.erased_at IS NOT NULL)
    EXECUTE FUNCTION users_end_password_reset();

REVOKE ALL ON FUNCTION users_end_password_reset() FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_create_password_reset(uuid, uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_password_reset_user(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_password_reset_failed(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_reset_password(text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_create_password_reset(uuid, uuid, text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_password_reset_user(text, text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_password_reset_failed(text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_reset_password(text, text, text) TO api_app;
"""

DOWNGRADE = r"""
DROP TRIGGER users_end_password_reset ON users;
DROP FUNCTION users_end_password_reset();
DROP FUNCTION auth_reset_password(text, text, text);
DROP FUNCTION auth_password_reset_failed(text);
DROP FUNCTION auth_password_reset_user(text, text);
DROP FUNCTION platform_create_password_reset(uuid, uuid, text);
DROP TABLE password_resets;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
