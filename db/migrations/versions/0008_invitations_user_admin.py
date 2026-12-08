"""Invitations, acceptance and user administration (S2-13a, ADR-012, decisions 1 to 5).

Every write goes through a narrow ``SECURITY DEFINER`` function with a fixed ``search_path`` (the
``record_auth_event`` pattern, decision 1). ``api_app`` gets ``EXECUTE`` on them and no new table
privilege; it also loses ``SELECT`` on ``invitations`` (no route reads the table directly).

- ``invitations`` gains ``account_display_name`` (the new account's name, decision 2), ``used_by``
  and ``account_id`` (what the acceptance created). New invitations are for new account owners
  only; viewers are existing users granted by an account owner. With an ``account_id`` column the
  table gets forced row-level security like every such table: its rows are platform rows
  (``app.scope = 'platform'``), which the functions set for their own statements and restore.
- ``platform_create_invitation``: the platform owner (``app.user_id``, re-read from ``users``)
  stores an invitation: the HMAC of the email and of the token (never either in clear), and a
  72-hour expiry computed here, not by the caller (decision 3).
- ``accept_invitation``: locks the invitation row (``FOR UPDATE``), so of two acceptances of one
  token exactly one succeeds; checks unused, unexpired and the email's HMAC; creates the user, the
  account (whose halted row comes from the 0002 trigger), the ``account_owner`` membership and the
  sealed TOTP secret; marks the invitation used, all in the caller's transaction. A refusal changes
  nothing and returns a reason for the audit row only (the API answers one generic message).
- ``platform_set_user_disabled``: disables or enables a user; disabling revokes every live session
  and device cookie (TD-03) of that user in the same transaction (decision 5). The platform
  owner cannot disable themself or another platform owner.
- ``platform_set_account_status``: disables or enables an account. Disabling sets the account's
  halt (an L1 pause becomes L2, an L3 stays); enabling never clears a halt (decision 5).
- ``account_set_viewer``: the account owner of the account in ``app.account_id`` grants or revokes
  read-only access for an existing, enabled user (decision 2).
- ``platform_users``: id, email, platform role, disabled flag and creation time of every user, for
  the platform owner only. No balance, membership or hash.
- ``record_admin_event``: the audit path for ``admin.*`` (platform or one account) and
  ``account.*`` (the account in ``app.account_id`` only) actions; the actor must be the session
  user. Login and acceptance events stay on ``record_auth_event``.

Refusals of the caller's authority raise SQLSTATE 42501 (insufficient privilege). Migrations 0001 to
0007 are unchanged; the downgrade drops the functions and the three columns (acceptance links are
lost; invitations, users and accounts are kept) and gives ``api_app`` back ``SELECT`` on
``invitations``, the 0007 shape exactly.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-08
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

UPGRADE = """
ALTER TABLE invitations
    ADD COLUMN account_display_name TEXT
        CHECK (account_display_name IS NULL OR char_length(account_display_name) BETWEEN 1 AND 100),
    ADD COLUMN used_by    UUID REFERENCES users (id),
    ADD COLUMN account_id UUID REFERENCES accounts (id),
    ADD CONSTRAINT invitations_acceptance_check
        CHECK (used_at IS NOT NULL OR (used_by IS NULL AND account_id IS NULL));
COMMENT ON COLUMN invitations.account_display_name IS
    'S2-13a: display name of the account the acceptance creates (account_owner invitations)';

REVOKE SELECT ON invitations FROM api_app;

-- invitations now carries account_id: platform rows under forced row-level security, like every
-- table with an account_id (db/tests/test_isolation.py). Only the functions below touch it.
ALTER TABLE invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE invitations FORCE ROW LEVEL SECURITY;
CREATE POLICY platform_rows ON invitations
    USING (app_platform_scope())
    WITH CHECK (app_platform_scope());

-- Who may act: the signed-in platform owner, re-read on every call ------------------------------
CREATE FUNCTION app_require_platform_owner(actor uuid) RETURNS void
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF app_require_platform_owner.actor IS NULL
       OR app_require_platform_owner.actor IS DISTINCT FROM public.app_user_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'actor must be the session user';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.users u
         WHERE u.id = app_require_platform_owner.actor
           AND u.platform_role = 'owner'
           AND u.disabled_at IS NULL
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'platform owner only';
    END IF;
END
$$;

-- Invitations ------------------------------------------------------------------------------------
CREATE FUNCTION platform_create_invitation(
    actor uuid, email_hash text, token_hash text, display_name text
) RETURNS TABLE (invitation_id uuid, expires_at timestamptz)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM public.app_require_platform_owner(platform_create_invitation.actor);
    IF platform_create_invitation.email_hash IS NULL
       OR platform_create_invitation.email_hash !~ '^[0-9a-f]{64}$'
       OR platform_create_invitation.token_hash IS NULL
       OR platform_create_invitation.token_hash !~ '^[0-9a-f]{64}$'
    THEN
        RAISE EXCEPTION 'platform_create_invitation: hashes must be 64 lower-case hex characters';
    END IF;
    PERFORM set_config('app.scope', 'platform', true);  -- invitations are platform rows
    RETURN QUERY
    INSERT INTO public.invitations AS i
        (email_hash, token_hash, invited_by, account_role, expires_at, account_display_name)
    VALUES (
        platform_create_invitation.email_hash,
        platform_create_invitation.token_hash,
        platform_create_invitation.actor,
        'account_owner',
        now() + interval '72 hours',
        platform_create_invitation.display_name
    )
    RETURNING i.id, i.expires_at;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
END
$$;

-- result: ok | unknown | used | expired | not_owner_invitation | email_mismatch | email_taken.
-- Anything but ok changes nothing; the caller audits the reason and answers one generic refusal.
CREATE FUNCTION accept_invitation(
    token_hash text, email_hash text, email text, password_hash text, new_user_id uuid,
    totp_ciphertext bytea, totp_nonce bytea, totp_key_version integer
) RETURNS TABLE (result text, user_id uuid, account_id uuid, invitation_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    inv public.invitations%ROWTYPE;
    created UUID;
    outcome TEXT;
    previous_account TEXT := current_setting('app.account_id', true);
    previous_scope TEXT := current_setting('app.scope', true);
BEGIN
    -- invitations are platform rows under FORCE RLS: read and mark them in the platform scope.
    PERFORM set_config('app.scope', 'platform', true);
    SELECT * INTO inv FROM public.invitations i
     WHERE i.token_hash = accept_invitation.token_hash
       FOR UPDATE;
    IF NOT FOUND THEN
        outcome := 'unknown';
    ELSIF inv.used_at IS NOT NULL THEN
        outcome := 'used';
    ELSIF inv.expires_at <= now() THEN
        outcome := 'expired';
    ELSIF inv.account_role <> 'account_owner' OR inv.account_display_name IS NULL THEN
        outcome := 'not_owner_invitation';
    ELSIF inv.email_hash IS DISTINCT FROM accept_invitation.email_hash THEN
        outcome := 'email_mismatch';
    ELSIF EXISTS (SELECT 1 FROM public.users u WHERE u.email = accept_invitation.email) THEN
        outcome := 'email_taken';
    ELSE
        outcome := 'ok';
    END IF;

    IF outcome = 'ok' THEN
        INSERT INTO public.users (id, email, password_hash, platform_role)
        VALUES (accept_invitation.new_user_id, accept_invitation.email,
                accept_invitation.password_hash, 'none');
        INSERT INTO public.accounts (display_name) VALUES (inv.account_display_name)
        RETURNING id INTO created;
        -- FORCE RLS binds the table owner too: the membership insert needs app.account_id.
        PERFORM set_config('app.account_id', created::text, true);
        INSERT INTO public.account_memberships (account_id, user_id, role, granted_by)
        VALUES (created, accept_invitation.new_user_id, 'account_owner', inv.invited_by);
        PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
        INSERT INTO public.totp_secrets (user_id, ciphertext, nonce, key_version)
        VALUES (accept_invitation.new_user_id, accept_invitation.totp_ciphertext,
                accept_invitation.totp_nonce, accept_invitation.totp_key_version);
        UPDATE public.invitations
           SET used_at = now(), used_by = accept_invitation.new_user_id, account_id = created
         WHERE id = inv.id;
    END IF;
    PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
    RETURN QUERY SELECT
        outcome,
        CASE WHEN outcome = 'ok' THEN accept_invitation.new_user_id END,
        created,
        inv.id;
END
$$;

-- Users and accounts -----------------------------------------------------------------------------
-- result: ok | unchanged | not_found | self | platform_owner
CREATE FUNCTION platform_set_user_disabled(actor uuid, target uuid, disable boolean)
    RETURNS TABLE (result text, sessions_revoked integer)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    found_role TEXT;
    was_disabled BOOLEAN;
    revoked INTEGER := 0;
    previous TEXT := current_setting('app.user_id', true);
BEGIN
    PERFORM public.app_require_platform_owner(platform_set_user_disabled.actor);
    SELECT u.platform_role, u.disabled_at IS NOT NULL INTO found_role, was_disabled
      FROM public.users u WHERE u.id = platform_set_user_disabled.target FOR UPDATE;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::text, 0;
        RETURN;
    END IF;
    IF platform_set_user_disabled.target = platform_set_user_disabled.actor THEN
        RETURN QUERY SELECT 'self'::text, 0;
        RETURN;
    END IF;
    IF found_role = 'owner' THEN
        RETURN QUERY SELECT 'platform_owner'::text, 0;
        RETURN;
    END IF;
    IF platform_set_user_disabled.disable THEN
        UPDATE public.users SET disabled_at = coalesce(disabled_at, now())
         WHERE id = platform_set_user_disabled.target;
        -- Sessions are per user under FORCE RLS: act as the target for this one statement.
        PERFORM set_config('app.user_id', platform_set_user_disabled.target::text, true);
        UPDATE public.sessions SET revoked_at = now()
         WHERE user_id = platform_set_user_disabled.target AND revoked_at IS NULL;
        GET DIAGNOSTICS revoked = ROW_COUNT;
        -- TD-03: device cookies go with the sessions (login_devices is per user too).
        UPDATE public.login_devices SET revoked_at = now()
         WHERE user_id = platform_set_user_disabled.target AND revoked_at IS NULL;
        PERFORM set_config('app.user_id', coalesce(previous, ''), true);
    ELSE
        UPDATE public.users SET disabled_at = NULL WHERE id = platform_set_user_disabled.target;
    END IF;
    RETURN QUERY SELECT
        CASE WHEN was_disabled = platform_set_user_disabled.disable AND revoked = 0
             THEN 'unchanged' ELSE 'ok' END,
        revoked;
END
$$;

-- result: ok | unchanged | not_found
CREATE FUNCTION platform_set_account_status(actor uuid, target uuid, new_status text)
    RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    old_status TEXT;
    previous TEXT := current_setting('app.account_id', true);
BEGIN
    PERFORM public.app_require_platform_owner(platform_set_account_status.actor);
    IF platform_set_account_status.new_status IS NULL
       OR platform_set_account_status.new_status NOT IN ('active', 'disabled')
    THEN
        RAISE EXCEPTION 'platform_set_account_status: status must be active or disabled';
    END IF;
    SELECT a.status INTO old_status FROM public.accounts a
     WHERE a.id = platform_set_account_status.target FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'not_found';
    END IF;
    UPDATE public.accounts SET status = platform_set_account_status.new_status
     WHERE id = platform_set_account_status.target;
    IF platform_set_account_status.new_status = 'disabled' THEN
        -- Set the account's halt (never clear it). halt_state is under FORCE RLS.
        PERFORM set_config('app.account_id', platform_set_account_status.target::text, true);
        INSERT INTO public.halt_state (account_id, halted, level, reason, set_by)
        VALUES (platform_set_account_status.target, TRUE, 'L2',
                'account disabled by the platform owner', 'platform owner')
        ON CONFLICT (account_id) DO NOTHING;
        UPDATE public.halt_state
           SET halted = TRUE, level = 'L2', reason = 'account disabled by the platform owner',
               set_by = 'platform owner', set_at = now()
         WHERE account_id = platform_set_account_status.target
           AND (NOT halted OR level IS NULL OR level = 'L1');
        PERFORM set_config('app.account_id', coalesce(previous, ''), true);
    END IF;
    RETURN CASE WHEN old_status = platform_set_account_status.new_status
                THEN 'unchanged' ELSE 'ok' END;
END
$$;

-- result: ok | unchanged | not_found | self | account_owner
CREATE FUNCTION account_set_viewer(
    actor uuid, account uuid, viewer_email text, grant_access boolean
) RETURNS TABLE (result text, viewer_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    viewer UUID;
    existing TEXT;
    changed INTEGER;
BEGIN
    IF account_set_viewer.actor IS NULL
       OR account_set_viewer.actor IS DISTINCT FROM public.app_user_id()
       OR account_set_viewer.account IS NULL
       OR account_set_viewer.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'actor and account must be the session user and account';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.account_memberships m
          JOIN public.accounts a ON a.id = m.account_id
          JOIN public.users u ON u.id = m.user_id
         WHERE m.account_id = account_set_viewer.account
           AND m.user_id = account_set_viewer.actor
           AND m.role = 'account_owner'
           AND a.status = 'active'
           AND u.disabled_at IS NULL
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'account owner only';
    END IF;
    SELECT u.id INTO viewer FROM public.users u
     WHERE u.email = lower(btrim(account_set_viewer.viewer_email)) AND u.disabled_at IS NULL;
    IF viewer IS NULL THEN
        RETURN QUERY SELECT 'not_found'::text, NULL::uuid;
        RETURN;
    END IF;
    IF viewer = account_set_viewer.actor THEN
        RETURN QUERY SELECT 'self'::text, viewer;
        RETURN;
    END IF;
    SELECT m.role INTO existing FROM public.account_memberships m
     WHERE m.account_id = account_set_viewer.account AND m.user_id = viewer FOR UPDATE;
    IF existing = 'account_owner' THEN
        RETURN QUERY SELECT 'account_owner'::text, viewer;
        RETURN;
    END IF;
    IF account_set_viewer.grant_access THEN
        INSERT INTO public.account_memberships (account_id, user_id, role, granted_by)
        VALUES (account_set_viewer.account, viewer, 'viewer', account_set_viewer.actor)
        ON CONFLICT (account_id, user_id) DO NOTHING;
    ELSE
        DELETE FROM public.account_memberships
         WHERE account_id = account_set_viewer.account AND user_id = viewer AND role = 'viewer';
    END IF;
    GET DIAGNOSTICS changed = ROW_COUNT;
    RETURN QUERY SELECT CASE WHEN changed = 0 THEN 'unchanged' ELSE 'ok' END, viewer;
END
$$;

CREATE FUNCTION platform_users(actor uuid)
    RETURNS TABLE (id uuid, email text, platform_role text, disabled boolean,
                   created_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.app_require_platform_owner(platform_users.actor);
    RETURN QUERY
    SELECT u.id, u.email, u.platform_role, u.disabled_at IS NOT NULL, u.created_at
      FROM public.users u ORDER BY u.created_at, u.id;
END
$$;

-- Audit ------------------------------------------------------------------------------------------
CREATE FUNCTION record_admin_event(actor_user_id uuid, account uuid, action text, details jsonb)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous_scope TEXT := current_setting('app.scope', true);
    previous_account TEXT := current_setting('app.account_id', true);
BEGIN
    IF record_admin_event.action IS NULL
       OR length(record_admin_event.action) > 64
       OR NOT (left(record_admin_event.action, 6) = 'admin.'
               OR left(record_admin_event.action, 8) = 'account.')
    THEN
        RAISE EXCEPTION 'record_admin_event: only admin.* and account.* actions are allowed';
    END IF;
    IF record_admin_event.actor_user_id IS NULL
       OR record_admin_event.actor_user_id IS DISTINCT FROM public.app_user_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'record_admin_event: actor_user_id must be the session user';
    END IF;
    IF left(record_admin_event.action, 8) = 'account.'
       AND (record_admin_event.account IS NULL
            OR record_admin_event.account IS DISTINCT FROM public.app_account_id())
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'record_admin_event: account.* events are for the session account only';
    END IF;
    IF record_admin_event.account IS NULL THEN
        PERFORM set_config('app.scope', 'platform', true);
    ELSE
        PERFORM set_config('app.account_id', record_admin_event.account::text, true);
    END IF;
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (
        record_admin_event.account,
        'api',
        record_admin_event.action,
        record_admin_event.actor_user_id,
        coalesce(record_admin_event.details, '{}'::jsonb)
    );
    PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
END
$$;

-- Grants: EXECUTE for api_app only ---------------------------------------------------------------
REVOKE ALL ON FUNCTION app_require_platform_owner(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_create_invitation(uuid, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION accept_invitation(text, text, text, text, uuid, bytea, bytea, integer)
    FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_set_user_disabled(uuid, uuid, boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_set_account_status(uuid, uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_set_viewer(uuid, uuid, text, boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_users(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION record_admin_event(uuid, uuid, text, jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_create_invitation(uuid, text, text, text) TO api_app;
GRANT EXECUTE ON FUNCTION accept_invitation(text, text, text, text, uuid, bytea, bytea, integer)
    TO api_app;
GRANT EXECUTE ON FUNCTION platform_set_user_disabled(uuid, uuid, boolean) TO api_app;
GRANT EXECUTE ON FUNCTION platform_set_account_status(uuid, uuid, text) TO api_app;
GRANT EXECUTE ON FUNCTION account_set_viewer(uuid, uuid, text, boolean) TO api_app;
GRANT EXECUTE ON FUNCTION platform_users(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION record_admin_event(uuid, uuid, text, jsonb) TO api_app;
"""

DOWNGRADE = """
DROP FUNCTION record_admin_event(uuid, uuid, text, jsonb);
DROP FUNCTION platform_users(uuid);
DROP FUNCTION account_set_viewer(uuid, uuid, text, boolean);
DROP FUNCTION platform_set_account_status(uuid, uuid, text);
DROP FUNCTION platform_set_user_disabled(uuid, uuid, boolean);
DROP FUNCTION accept_invitation(text, text, text, text, uuid, bytea, bytea, integer);
DROP FUNCTION platform_create_invitation(uuid, text, text, text);
DROP FUNCTION app_require_platform_owner(uuid);
GRANT SELECT ON invitations TO api_app;
DROP POLICY platform_rows ON invitations;
ALTER TABLE invitations NO FORCE ROW LEVEL SECURITY;
ALTER TABLE invitations DISABLE ROW LEVEL SECURITY;
COMMENT ON COLUMN invitations.account_display_name IS NULL;
ALTER TABLE invitations
    DROP CONSTRAINT invitations_acceptance_check,
    DROP COLUMN account_id,
    DROP COLUMN used_by,
    DROP COLUMN account_display_name;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
