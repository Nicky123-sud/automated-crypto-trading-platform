"""A one-time link for a lost authenticator, made by the platform owner (TD-70, #450, A77).

Owner decisions, 28 Dec 2026: the platform owner makes the link with a security key; the person
needs their password and, if their login has an active security key, that key as well.

``authenticator_resets`` holds at most one link per user, as the HMAC of its token, for one hour.
The row also carries what belongs to this link alone: the challenge for the person's security key
(it is never in ``webauthn_challenges``, so nothing else can use it) and the new authenticator
secret, sealed, until a code from it is typed. ``login_link_uses`` holds when a user last used
each kind of link. ``api_app`` has no right on either table; it calls:

- ``platform_create_authenticator_reset(actor, target, token_hash)``: the platform owner only, for
  a user who is not a platform owner, disabled or erased. A new link replaces the earlier one.
- ``auth_authenticator_reset_user(token_hash, email_hash)``: whose link this is, or why not.
- ``auth_authenticator_reset_failed(token_hash)``: counts a wrong try; the fifth ends the link.
- ``auth_authenticator_reset_set_challenge(...)`` and ``..._take_challenge(...)``: one challenge
  at a time, for two minutes, answered once.
- ``auth_authenticator_reset_prepare(...)`` stores the new secret and with which key it was
  proved; ``..._pending(...)`` reads it back.
- ``auth_replace_authenticator(token_hash, email_hash, used_step)``: the new secret replaces the
  old one and every session and remembered device ends, in one transaction. It answers how many
  signed-in sessions ended, or NULL when nothing changed.

The database checks the key rule itself, when the secret is prepared, read and put in place: a
login with an active key needs one of those keys to have proved it (``authenticator_key_proved``).

A password link and an authenticator link never exist together: making one ends the other, and
neither is made within 24 hours after the other was used. ``platform_create_password_reset`` and
``auth_reset_password`` (0032) are replaced for that and are otherwise unchanged. A trigger on
``users`` ends the open link when the password changes or the user is disabled or erased.

``totp_secrets.replaced_at`` is when an authenticator was last replaced this way, for the notice
the user sees after signing in.

Rollback: the downgrade drops the tables (open links stop working), the functions and the column,
and restores the two functions of 0032.

Revision ID: 0046
Revises: 0043 (TD-68); to be moved behind the last migration on main before it is merged
Create Date: 2026-12-28
"""

from __future__ import annotations

from alembic import op

revision = "0046"
down_revision = "0043"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE authenticator_resets (
    user_id              UUID        PRIMARY KEY REFERENCES users (id),
    token_hash           TEXT        NOT NULL UNIQUE CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    created_by           UUID        NOT NULL REFERENCES users (id),
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at           TIMESTAMPTZ NOT NULL,
    failed_tries         INTEGER     NOT NULL DEFAULT 0 CHECK (failed_tries >= 0),
    challenge            BYTEA       CHECK (octet_length(challenge) = 32),
    challenge_expires_at TIMESTAMPTZ,
    new_ciphertext       BYTEA,
    new_nonce            BYTEA       CHECK (octet_length(new_nonce) = 12),
    new_key_version      INTEGER,
    proved_by            BYTEA,
    CHECK (expires_at > created_at),
    CHECK ((challenge IS NULL) = (challenge_expires_at IS NULL)),
    CHECK (num_nonnulls(new_ciphertext, new_nonce, new_key_version) IN (0, 3)),
    CHECK (proved_by IS NULL OR new_ciphertext IS NOT NULL)
);
COMMENT ON TABLE authenticator_resets IS
    'TD-70: the one open lost-authenticator link of a user; the HMAC of its token, never the token';

CREATE TABLE login_link_uses (
    user_id               UUID        PRIMARY KEY REFERENCES users (id),
    password_used_at      TIMESTAMPTZ,
    authenticator_used_at TIMESTAMPTZ
);
COMMENT ON TABLE login_link_uses IS
    'TD-70: when a user last used each kind of one-time link (24 hours must lie between the two)';

ALTER TABLE totp_secrets ADD COLUMN replaced_at TIMESTAMPTZ;
COMMENT ON COLUMN totp_secrets.replaced_at IS
    'TD-70: when the authenticator was last replaced with a one-time link; NULL: never';

-- Platform rows, like password_resets: only the functions below touch them.
ALTER TABLE authenticator_resets ENABLE ROW LEVEL SECURITY;
ALTER TABLE authenticator_resets FORCE ROW LEVEL SECURITY;
CREATE POLICY platform_rows ON authenticator_resets
    USING (app_platform_scope())
    WITH CHECK (app_platform_scope());
ALTER TABLE login_link_uses ENABLE ROW LEVEL SECURITY;
ALTER TABLE login_link_uses FORCE ROW LEVEL SECURITY;
CREATE POLICY platform_rows ON login_link_uses
    USING (app_platform_scope())
    WITH CHECK (app_platform_scope());

-- Internal: was a link of this kind used in the last 24 hours?
CREATE FUNCTION login_link_too_soon(target uuid, kind text) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    used TIMESTAMPTZ;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    SELECT CASE login_link_too_soon.kind
             WHEN 'password' THEN l.password_used_at
             WHEN 'authenticator' THEN l.authenticator_used_at
           END INTO used
      FROM public.login_link_uses l WHERE l.user_id = login_link_too_soon.target;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN coalesce(used > now() - interval '24 hours', false);
END
$$;

-- Internal: a link of this kind has just been used.
CREATE FUNCTION login_link_used(target uuid, kind text) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    INSERT INTO public.login_link_uses AS l (user_id, password_used_at, authenticator_used_at)
    VALUES (login_link_used.target,
            CASE WHEN login_link_used.kind = 'password' THEN now() END,
            CASE WHEN login_link_used.kind = 'authenticator' THEN now() END)
    ON CONFLICT ON CONSTRAINT login_link_uses_pkey DO UPDATE
       SET password_used_at = coalesce(excluded.password_used_at, l.password_used_at),
           authenticator_used_at =
               coalesce(excluded.authenticator_used_at, l.authenticator_used_at);
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
END
$$;

-- Internal: a login with an active security key needs one of its active keys to have proved this.
CREATE FUNCTION authenticator_key_proved(target uuid, proved_by bytea) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    proved BOOLEAN;
    previous TEXT := current_setting('app.user_id', true);
BEGIN
    PERFORM set_config('app.user_id', authenticator_key_proved.target::text, true);
    SELECT count(*) = 0
           OR coalesce(bool_or(c.credential_id = authenticator_key_proved.proved_by), false)
      INTO proved
      FROM public.webauthn_credentials c
     WHERE c.user_id = authenticator_key_proved.target AND c.revoked_at IS NULL;
    PERFORM set_config('app.user_id', coalesce(previous, ''), true);
    RETURN proved;
END
$$;

-- result: ok | not_found | platform_owner | disabled | erased | too_soon
CREATE FUNCTION platform_create_authenticator_reset(actor uuid, target uuid, token_hash text)
    RETURNS TABLE (result text, expires_at timestamptz)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    found_user public.users%ROWTYPE;
    refusal TEXT;
    until TIMESTAMPTZ := now() + interval '1 hour';
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM public.app_require_platform_owner(platform_create_authenticator_reset.actor);
    -- Locked, so of a password link and this one made at once only the later one is left, and a
    -- link is never made for a user who is being disabled or erased.
    SELECT * INTO found_user FROM public.users u
     WHERE u.id = platform_create_authenticator_reset.target FOR UPDATE;
    refusal := CASE
        WHEN NOT FOUND THEN 'not_found'
        WHEN found_user.platform_role = 'owner' THEN 'platform_owner'
        WHEN found_user.erased_at IS NOT NULL THEN 'erased'
        WHEN found_user.disabled_at IS NOT NULL THEN 'disabled'
        WHEN public.login_link_too_soon(found_user.id, 'password') THEN 'too_soon'
    END;
    IF refusal IS NOT NULL THEN
        RETURN QUERY SELECT refusal, NULL::timestamptz;
        RETURN;
    END IF;
    PERFORM set_config('app.scope', 'platform', true);
    DELETE FROM public.password_resets p WHERE p.user_id = found_user.id;
    DELETE FROM public.authenticator_resets a WHERE a.user_id = found_user.id;
    INSERT INTO public.authenticator_resets (user_id, token_hash, created_by, expires_at)
    VALUES (found_user.id, platform_create_authenticator_reset.token_hash,
            platform_create_authenticator_reset.actor, until);
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN QUERY SELECT 'ok'::text, until;
END
$$;

-- result: ok | unknown | expired | email_mismatch | not_allowed. user_id only when ok.
CREATE FUNCTION auth_authenticator_reset_user(token_hash text, email_hash text)
    RETURNS TABLE (result text, user_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    link public.authenticator_resets%ROWTYPE;
    owner_row public.users%ROWTYPE;
    outcome TEXT;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    SELECT * INTO link FROM public.authenticator_resets r
     WHERE r.token_hash = auth_authenticator_reset_user.token_hash;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    SELECT * INTO owner_row FROM public.users u WHERE u.id = link.user_id;
    outcome := CASE
        WHEN link.user_id IS NULL THEN 'unknown'
        WHEN link.expires_at <= now() THEN 'expired'
        WHEN owner_row.email_hash IS DISTINCT FROM auth_authenticator_reset_user.email_hash
            THEN 'email_mismatch'
        WHEN owner_row.disabled_at IS NOT NULL OR owner_row.erased_at IS NOT NULL
             OR owner_row.platform_role = 'owner' THEN 'not_allowed'
        ELSE 'ok'
    END;
    RETURN QUERY SELECT outcome, CASE WHEN outcome = 'ok' THEN link.user_id END;
END
$$;

CREATE FUNCTION auth_authenticator_reset_failed(token_hash text) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    failures INTEGER;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    UPDATE public.authenticator_resets r SET failed_tries = r.failed_tries + 1
     WHERE r.token_hash = auth_authenticator_reset_failed.token_hash
    RETURNING r.failed_tries INTO failures;
    IF failures >= 5 THEN
        DELETE FROM public.authenticator_resets r
         WHERE r.token_hash = auth_authenticator_reset_failed.token_hash;
    END IF;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN coalesce(failures >= 5, false);
END
$$;

-- A new challenge replaces the one before, and any secret that was prepared but not confirmed.
CREATE FUNCTION auth_authenticator_reset_set_challenge(
    token_hash text, email_hash text, challenge bytea
) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target UUID;
    stored BOOLEAN;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    SELECT f.user_id INTO target FROM public.auth_authenticator_reset_user(
        auth_authenticator_reset_set_challenge.token_hash,
        auth_authenticator_reset_set_challenge.email_hash) f;
    PERFORM set_config('app.scope', 'platform', true);
    UPDATE public.authenticator_resets r
       SET challenge = auth_authenticator_reset_set_challenge.challenge,
           challenge_expires_at = now() + interval '2 minutes',
           new_ciphertext = NULL, new_nonce = NULL, new_key_version = NULL, proved_by = NULL
     WHERE r.user_id = target
       AND r.token_hash = auth_authenticator_reset_set_challenge.token_hash;
    stored := FOUND;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN stored;
END
$$;

-- The open challenge, once: whoever asks second, or after two minutes, gets NULL.
CREATE FUNCTION auth_authenticator_reset_take_challenge(token_hash text, email_hash text)
    RETURNS bytea
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target UUID;
    link public.authenticator_resets%ROWTYPE;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    SELECT f.user_id INTO target FROM public.auth_authenticator_reset_user(
        auth_authenticator_reset_take_challenge.token_hash,
        auth_authenticator_reset_take_challenge.email_hash) f;
    PERFORM set_config('app.scope', 'platform', true);
    SELECT * INTO link FROM public.authenticator_resets r
     WHERE r.user_id = target
       AND r.token_hash = auth_authenticator_reset_take_challenge.token_hash FOR UPDATE;
    UPDATE public.authenticator_resets r SET challenge = NULL, challenge_expires_at = NULL
     WHERE r.user_id = link.user_id AND r.challenge IS NOT NULL;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN CASE WHEN link.challenge_expires_at > now() THEN link.challenge END;
END
$$;

-- False when the link is not good, or the login has an active key and proved_by is not one.
CREATE FUNCTION auth_authenticator_reset_prepare(
    token_hash text, email_hash text,
    ciphertext bytea, nonce bytea, key_version integer, proved_by bytea
) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target UUID;
    stored BOOLEAN;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    SELECT f.user_id INTO target FROM public.auth_authenticator_reset_user(
        auth_authenticator_reset_prepare.token_hash,
        auth_authenticator_reset_prepare.email_hash) f;
    IF target IS NULL OR NOT public.authenticator_key_proved(
        target, auth_authenticator_reset_prepare.proved_by) THEN
        RETURN false;
    END IF;
    PERFORM set_config('app.scope', 'platform', true);
    UPDATE public.authenticator_resets r
       SET new_ciphertext = auth_authenticator_reset_prepare.ciphertext,
           new_nonce = auth_authenticator_reset_prepare.nonce,
           new_key_version = auth_authenticator_reset_prepare.key_version,
           proved_by = auth_authenticator_reset_prepare.proved_by
     WHERE r.user_id = target
       AND r.token_hash = auth_authenticator_reset_prepare.token_hash;
    stored := FOUND;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN stored;
END
$$;

-- The prepared secret, still sealed; no row when there is none or the key rule no longer holds.
CREATE FUNCTION auth_authenticator_reset_pending(token_hash text, email_hash text)
    RETURNS TABLE (ciphertext bytea, nonce bytea, key_version integer)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target UUID;
    link public.authenticator_resets%ROWTYPE;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    SELECT f.user_id INTO target FROM public.auth_authenticator_reset_user(
        auth_authenticator_reset_pending.token_hash,
        auth_authenticator_reset_pending.email_hash) f;
    PERFORM set_config('app.scope', 'platform', true);
    SELECT * INTO link FROM public.authenticator_resets r
     WHERE r.user_id = target
       AND r.token_hash = auth_authenticator_reset_pending.token_hash;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    IF link.new_ciphertext IS NOT NULL
       AND public.authenticator_key_proved(target, link.proved_by) THEN
        RETURN QUERY SELECT link.new_ciphertext, link.new_nonce, link.new_key_version;
    END IF;
END
$$;

-- used_step is the time step of the code that confirmed the new app, so it is not good twice.
CREATE FUNCTION auth_replace_authenticator(token_hash text, email_hash text, used_step bigint)
    RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target UUID;
    fresh RECORD;
    ended INTEGER;
    previous_user TEXT := current_setting('app.user_id', true);
    previous_scope TEXT := current_setting('app.scope', true);
BEGIN
    -- As in auth_reset_password: the user row first, then the link again. Of two uses at once the
    -- second one waits here and then finds no link.
    PERFORM 1 FROM public.users u
     WHERE u.email_hash = auth_replace_authenticator.email_hash FOR NO KEY UPDATE;
    SELECT f.user_id INTO target FROM public.auth_authenticator_reset_user(
        auth_replace_authenticator.token_hash, auth_replace_authenticator.email_hash) f;
    SELECT * INTO fresh FROM public.auth_authenticator_reset_pending(
        auth_replace_authenticator.token_hash, auth_replace_authenticator.email_hash) p;
    IF target IS NULL OR fresh.ciphertext IS NULL THEN
        RETURN NULL;
    END IF;
    -- Secrets, sessions and devices are per user under FORCE RLS: act as that user.
    PERFORM set_config('app.user_id', target::text, true);
    INSERT INTO public.totp_secrets AS s
           (user_id, ciphertext, nonce, key_version, last_used_step, replaced_at)
    VALUES (target, fresh.ciphertext, fresh.nonce, fresh.key_version,
            auth_replace_authenticator.used_step, now())
    ON CONFLICT ON CONSTRAINT totp_secrets_pkey DO UPDATE
       SET ciphertext = excluded.ciphertext, nonce = excluded.nonce,
           key_version = excluded.key_version, last_used_step = excluded.last_used_step,
           replaced_at = excluded.replaced_at;
    WITH revoked AS (
        UPDATE public.sessions s SET revoked_at = now()
         WHERE s.user_id = target AND s.revoked_at IS NULL
        RETURNING s.role_context, s.expires_at
    )
    SELECT count(*) INTO ended FROM revoked r
     WHERE r.role_context <> 'pending_totp' AND r.expires_at > now();
    UPDATE public.login_devices d SET revoked_at = now()
     WHERE d.user_id = target AND d.revoked_at IS NULL;
    PERFORM set_config('app.user_id', coalesce(previous_user, ''), true);
    PERFORM public.login_link_used(target, 'authenticator');
    PERFORM set_config('app.scope', 'platform', true);
    DELETE FROM public.authenticator_resets r WHERE r.user_id = target;
    PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
    RETURN ended;
END
$$;

CREATE FUNCTION users_end_authenticator_reset() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    DELETE FROM public.authenticator_resets r WHERE r.user_id = NEW.id;
    IF NEW.erased_at IS NOT NULL THEN
        DELETE FROM public.login_link_uses l WHERE l.user_id = NEW.id;
    END IF;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN NULL;
END
$$;
CREATE TRIGGER users_end_authenticator_reset
    AFTER UPDATE OF password_hash, disabled_at, erased_at ON users
    FOR EACH ROW
    WHEN (NEW.password_hash IS DISTINCT FROM OLD.password_hash
          OR NEW.disabled_at IS NOT NULL OR NEW.erased_at IS NOT NULL)
    EXECUTE FUNCTION users_end_authenticator_reset();

-- 0032, with two additions: 'too_soon', and making this link ends an open authenticator link.
CREATE OR REPLACE FUNCTION platform_create_password_reset(actor uuid, target uuid, token_hash text)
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
        WHEN public.login_link_too_soon(found_user.id, 'authenticator') THEN 'too_soon'
    END;
    IF refusal IS NOT NULL THEN
        RETURN QUERY SELECT refusal, NULL::timestamptz;
        RETURN;
    END IF;
    PERFORM set_config('app.scope', 'platform', true);
    DELETE FROM public.authenticator_resets a WHERE a.user_id = found_user.id;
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

-- 0032, with one addition: the use is remembered.
CREATE OR REPLACE FUNCTION auth_reset_password(token_hash text, email_hash text, new_hash text)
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
    PERFORM public.login_link_used(target, 'password');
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

REVOKE ALL ON FUNCTION login_link_too_soon(uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION login_link_used(uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION authenticator_key_proved(uuid, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION users_end_authenticator_reset() FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_create_authenticator_reset(uuid, uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_authenticator_reset_user(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_authenticator_reset_failed(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_authenticator_reset_set_challenge(text, text, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_authenticator_reset_take_challenge(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_authenticator_reset_prepare(text, text, bytea, bytea, integer, bytea)
    FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_authenticator_reset_pending(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_replace_authenticator(text, text, bigint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_create_authenticator_reset(uuid, uuid, text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_authenticator_reset_user(text, text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_authenticator_reset_failed(text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_authenticator_reset_set_challenge(text, text, bytea) TO api_app;
GRANT EXECUTE ON FUNCTION auth_authenticator_reset_take_challenge(text, text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_authenticator_reset_prepare(text, text, bytea, bytea, integer, bytea)
    TO api_app;
GRANT EXECUTE ON FUNCTION auth_authenticator_reset_pending(text, text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_replace_authenticator(text, text, bigint) TO api_app;
"""

DOWNGRADE = r"""
DROP TRIGGER users_end_authenticator_reset ON users;
DROP FUNCTION users_end_authenticator_reset();
-- The two functions exactly as 0032 made them.
CREATE OR REPLACE FUNCTION platform_create_password_reset(actor uuid, target uuid, token_hash text)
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

CREATE OR REPLACE FUNCTION auth_reset_password(token_hash text, email_hash text, new_hash text)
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

DROP FUNCTION auth_replace_authenticator(text, text, bigint);
DROP FUNCTION auth_authenticator_reset_pending(text, text);
DROP FUNCTION auth_authenticator_reset_prepare(text, text, bytea, bytea, integer, bytea);
DROP FUNCTION auth_authenticator_reset_take_challenge(text, text);
DROP FUNCTION auth_authenticator_reset_set_challenge(text, text, bytea);
DROP FUNCTION auth_authenticator_reset_failed(text);
DROP FUNCTION auth_authenticator_reset_user(text, text);
DROP FUNCTION platform_create_authenticator_reset(uuid, uuid, text);
DROP FUNCTION authenticator_key_proved(uuid, bytea);
DROP FUNCTION login_link_used(uuid, text);
DROP FUNCTION login_link_too_soon(uuid, text);
ALTER TABLE totp_secrets DROP COLUMN replaced_at;
DROP TABLE login_link_uses;
DROP TABLE authenticator_resets;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
