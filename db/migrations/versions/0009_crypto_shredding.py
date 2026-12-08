"""Personal data under per-user keys; erasure by crypto-shredding (TD-07, A48, owner 8 Dec 2026).

- ``user_data_keys``: one random 256-bit data key (DEK) per user, stored only wrapped with
  AES-256-GCM under ``PII_KEK`` (AAD: a label, the user id and the key version). RLS enabled with
  no policy and no grant: only the ``SECURITY DEFINER`` functions below reach it.
- ``users.email`` (plain text) is replaced by ``email_hash`` (the existing email HMAC under
  ``AUTH_HMAC_KEY``, the blind index for login; UNIQUE) and ``email_ct``/``email_nonce`` (AES-GCM
  under the user's DEK, AAD: label, column, user id). ``erased_at`` marks an erased user, whose
  three email columns are NULL.
- ``accounts.display_name`` (free text a person chooses) is encrypted under the account owner's
  DEK (``display_name_ct``, ``display_name_nonce``, ``display_name_key_user``; AAD includes the
  account id and the owner id). Only an account with no owner yet (the system-created ``owner``
  account before the owner bootstrap) keeps a plain-text name. After the owner's erasure the name
  cannot be decrypted and reads "Erased account".
- ``invitations.email_hash`` becomes nullable (removed for an erased invitee) and
  ``account_display_name`` is cleared once the invitation is used or expired
  (``purge_invitation_names``, also run by the API every 10 minutes).
- ``erasure_ledger``: ``erasure_ref`` (random UUID), user id, idempotency key, who asked and when;
  no personal data. It survives a restore, and ``reapply_erasures()`` (owner connection only)
  erases again every user in it.
- ``platform_erase_user``: the platform owner erases a user in one transaction: disable, revoke
  sessions and device cookies, delete TOTP secrets, WebAuthn keys and challenges, open invitations
  and login attempts for the email, clear used invitations' email hash, clear the email columns,
  destroy the wrapped DEK, write the ledger. Idempotent by user (a repeat returns the first
  result); refuses the actor themself and the last platform owner. Audit rows, financial and
  trading records keep the user id only and are never deleted.
- ``audit_log`` gets ``audit_details_guard``: a BEFORE INSERT trigger that refuses a ``details``
  key named like email, name, ip, phone or address (personal data never enters the chain).
- Lookups move to the blind index: ``auth_user_by_email`` becomes ``auth_user_by_email_hash``;
  ``auth_user_by_id`` returns ``email_hash`` instead of the email. S2-13a's ``accept_invitation``,
  ``account_set_viewer`` and ``platform_users`` take or return encrypted values.

Existing rows are encrypted in place: the upgrade needs ``PII_KEK`` and ``AUTH_HMAC_KEY`` in its
environment when ``users`` or owned ``accounts`` have rows, and aborts, changing nothing, if a key
is missing or a row cannot be encrypted. The downgrade decrypts back with ``PII_KEK``: every
email and account name is restored exactly, except an erased user's (a placeholder email) and an
erased owner's account name ("Erased account"), which cannot be recovered by design. Migrations
0001 to 0008 are unchanged; the downgrade restores the 0008 function bodies from those files.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-08
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import importlib.util
import os
import re
import secrets
import uuid
from pathlib import Path

from alembic import op
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import text

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

KEK_VERSION = 1
NONCE = 12
ERASED_ACCOUNT = "Erased account"


# Crypto, kept here so this migration never depends on application code that may change ---------


def _kek() -> bytes:
    raw = os.environ.get("PII_KEK", "")
    try:
        key = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        key = b""
    if len(key) != 32:
        raise RuntimeError("PII_KEK must be set to the standard base64 of 32 bytes for 0009")
    return key


def _hmac_key() -> bytes:
    raw = os.environ.get("AUTH_HMAC_KEY", "")
    if len(raw.encode("utf-8")) < 32:
        raise RuntimeError("AUTH_HMAC_KEY must be set (at least 32 bytes) for 0009")
    return raw.encode("utf-8")


def dek_aad(user_id: uuid.UUID, version: int) -> bytes:
    return b"tradeapi.dek.v1:" + user_id.bytes + version.to_bytes(4, "big")


def email_aad(user_id: uuid.UUID) -> bytes:
    return b"tradeapi.pii.v1:users.email:" + user_id.bytes


def name_aad(account_id: uuid.UUID, owner_id: uuid.UUID) -> bytes:
    return b"tradeapi.pii.v1:accounts.display_name:" + account_id.bytes + owner_id.bytes


def email_hash(key: bytes, email: str) -> str:
    message = b"email\x00" + email.strip().lower().encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def seal(key: bytes, plain: bytes, aad: bytes) -> tuple[bytes, bytes]:
    nonce = secrets.token_bytes(NONCE)
    return AESGCM(key).encrypt(nonce, plain, aad), nonce


def open_(key: bytes, ct: bytes, nonce: bytes, aad: bytes) -> bytes:
    return AESGCM(key).decrypt(nonce, ct, aad)


# Schema -----------------------------------------------------------------------------------------

SCHEMA = """
LOCK TABLE users, accounts, invitations IN ACCESS EXCLUSIVE MODE;

CREATE TABLE user_data_keys (
    user_id     UUID        PRIMARY KEY REFERENCES users (id),
    wrapped_dek BYTEA,
    nonce       BYTEA,
    kek_version INTEGER     NOT NULL CHECK (kek_version > 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    destroyed_at TIMESTAMPTZ,
    CHECK ((wrapped_dek IS NULL) = (destroyed_at IS NOT NULL)),
    CHECK ((wrapped_dek IS NULL) = (nonce IS NULL))
);
COMMENT ON TABLE user_data_keys IS
    'TD-07: per-user data keys, wrapped under PII_KEK; destroyed (NULL) on erasure';
ALTER TABLE user_data_keys ENABLE ROW LEVEL SECURITY;  -- no policy, no grant: functions only
REVOKE ALL ON user_data_keys FROM PUBLIC;

CREATE TABLE erasure_ledger (
    erasure_ref     UUID        PRIMARY KEY,
    user_id         UUID        NOT NULL UNIQUE REFERENCES users (id),
    idempotency_key UUID        NOT NULL UNIQUE,
    requested_by    UUID        REFERENCES users (id),
    erased_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE erasure_ledger IS
    'TD-07: every erasure, without personal data; re-applied after a restore';
ALTER TABLE erasure_ledger ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON erasure_ledger FROM PUBLIC;

ALTER TABLE users
    ADD COLUMN email_hash  TEXT,
    ADD COLUMN email_ct    BYTEA,
    ADD COLUMN email_nonce BYTEA,
    ADD COLUMN erased_at   TIMESTAMPTZ;

ALTER TABLE accounts
    ALTER COLUMN display_name DROP NOT NULL,
    ADD COLUMN display_name_ct       BYTEA,
    ADD COLUMN display_name_nonce    BYTEA,
    ADD COLUMN display_name_key_user UUID REFERENCES users (id);

ALTER TABLE invitations ALTER COLUMN email_hash DROP NOT NULL;
"""

CONSTRAINTS = """
ALTER TABLE users DROP COLUMN email;
CREATE UNIQUE INDEX users_email_hash ON users (email_hash) WHERE email_hash IS NOT NULL;
ALTER TABLE users ADD CONSTRAINT users_email_or_erased CHECK (
    (erased_at IS NULL AND email_hash ~ '^[0-9a-f]{64}$'
        AND email_ct IS NOT NULL AND octet_length(email_nonce) = 12)
    OR (erased_at IS NOT NULL AND email_hash IS NULL AND email_ct IS NULL AND email_nonce IS NULL)
);
ALTER TABLE accounts ADD CONSTRAINT accounts_name_plain_or_sealed CHECK (
    (display_name IS NOT NULL AND display_name_ct IS NULL AND display_name_nonce IS NULL
        AND display_name_key_user IS NULL)
    OR (display_name IS NULL AND display_name_ct IS NOT NULL
        AND octet_length(display_name_nonce) = 12 AND display_name_key_user IS NOT NULL)
);
"""

FUNCTIONS = r"""
-- Login lookups by blind index (replace the 0004 functions) --------------------------------------
DROP FUNCTION auth_user_by_email(text);
DROP FUNCTION auth_user_by_id(uuid);

CREATE FUNCTION auth_user_by_email_hash(email_hash text)
    RETURNS TABLE (id uuid, password_hash text, platform_role text, disabled boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT u.id, u.password_hash, u.platform_role, u.disabled_at IS NOT NULL
      FROM public.users u
     WHERE u.email_hash = auth_user_by_email_hash.email_hash
       AND u.erased_at IS NULL
$$;

CREATE FUNCTION auth_user_by_id(user_id uuid)
    RETURNS TABLE (id uuid, email_hash text, platform_role text, disabled boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT u.id, u.email_hash, u.platform_role, u.disabled_at IS NOT NULL OR u.erased_at IS NOT NULL
      FROM public.users u
     WHERE u.id = auth_user_by_id.user_id
       AND auth_user_by_id.user_id = public.app_user_id()
$$;

-- The signed-in user's own data key and email (to show it back to them) --------------------------
CREATE FUNCTION auth_user_pii(user_id uuid)
    RETURNS TABLE (email_ct bytea, email_nonce bytea, wrapped_dek bytea, dek_nonce bytea,
                   kek_version integer)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT u.email_ct, u.email_nonce, k.wrapped_dek, k.nonce, k.kek_version
      FROM public.users u JOIN public.user_data_keys k ON k.user_id = u.id
     WHERE u.id = auth_user_pii.user_id
       AND auth_user_pii.user_id = public.app_user_id()
$$;

-- The signed-in user's memberships in active accounts, with each account's sealed name and the
-- owner's wrapped data key (the API decrypts; an erased owner's key is NULL) ---------------------
CREATE FUNCTION auth_member_accounts(user_id uuid)
    RETURNS TABLE (account_id uuid, role text, display_name text, name_ct bytea,
                   name_nonce bytea, name_key_user uuid, wrapped_dek bytea, dek_nonce bytea,
                   kek_version integer)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT m.account_id, m.role, a.display_name, a.display_name_ct, a.display_name_nonce,
           a.display_name_key_user, k.wrapped_dek, k.nonce, k.kek_version
      FROM public.account_memberships m
      JOIN public.accounts a ON a.id = m.account_id
      LEFT JOIN public.user_data_keys k ON k.user_id = a.display_name_key_user
     WHERE m.user_id = auth_member_accounts.user_id
       AND auth_member_accounts.user_id = public.app_user_id()
       AND a.status = 'active'
     ORDER BY m.account_id
$$;

-- Invitations ------------------------------------------------------------------------------------
-- The pending account name for an open invitation (the caller holds the token), so the API can
-- seal it under the new user's key before acceptance. NULL for anything not open.
CREATE FUNCTION invitation_account_name(token_hash text) RETURNS text
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
    found_name TEXT;
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    SELECT i.account_display_name INTO found_name FROM public.invitations i
     WHERE i.token_hash = invitation_account_name.token_hash
       AND i.used_at IS NULL AND i.expires_at > now();
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN found_name;
END
$$;

CREATE FUNCTION purge_invitation_names() RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
    cleared INTEGER;
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    UPDATE public.invitations SET account_display_name = NULL
     WHERE account_display_name IS NOT NULL AND (used_at IS NOT NULL OR expires_at <= now());
    GET DIAGNOSTICS cleared = ROW_COUNT;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN cleared;
END
$$;

DROP FUNCTION accept_invitation(text, text, text, text, uuid, bytea, bytea, integer);
-- result: ok | unknown | used | expired | not_owner_invitation | email_mismatch | email_taken.
CREATE FUNCTION accept_invitation(
    token_hash text, email_hash text, email_ct bytea, email_nonce bytea, password_hash text,
    new_user_id uuid, new_account_id uuid, totp_ciphertext bytea, totp_nonce bytea,
    totp_key_version integer, wrapped_dek bytea, dek_nonce bytea, kek_version integer,
    name_ct bytea, name_nonce bytea
) RETURNS TABLE (result text, user_id uuid, account_id uuid, invitation_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    inv public.invitations%ROWTYPE;
    outcome TEXT;
    previous_account TEXT := current_setting('app.account_id', true);
    previous_scope TEXT := current_setting('app.scope', true);
BEGIN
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
    ELSIF inv.account_role <> 'account_owner' THEN
        outcome := 'not_owner_invitation';
    ELSIF inv.email_hash IS DISTINCT FROM accept_invitation.email_hash THEN
        outcome := 'email_mismatch';
    ELSIF EXISTS (SELECT 1 FROM public.users u
                   WHERE u.email_hash = accept_invitation.email_hash) THEN
        outcome := 'email_taken';
    ELSE
        outcome := 'ok';
    END IF;

    IF outcome = 'ok' THEN
        INSERT INTO public.users
            (id, email_hash, email_ct, email_nonce, password_hash, platform_role)
        VALUES (accept_invitation.new_user_id, accept_invitation.email_hash,
                accept_invitation.email_ct, accept_invitation.email_nonce,
                accept_invitation.password_hash, 'none');
        INSERT INTO public.user_data_keys (user_id, wrapped_dek, nonce, kek_version)
        VALUES (accept_invitation.new_user_id, accept_invitation.wrapped_dek,
                accept_invitation.dek_nonce, accept_invitation.kek_version);
        INSERT INTO public.accounts
            (id, display_name, display_name_ct, display_name_nonce, display_name_key_user)
        VALUES (accept_invitation.new_account_id, NULL, accept_invitation.name_ct,
                accept_invitation.name_nonce, accept_invitation.new_user_id);
        PERFORM set_config('app.account_id', accept_invitation.new_account_id::text, true);
        INSERT INTO public.account_memberships (account_id, user_id, role, granted_by)
        VALUES (accept_invitation.new_account_id, accept_invitation.new_user_id,
                'account_owner', inv.invited_by);
        PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
        INSERT INTO public.totp_secrets (user_id, ciphertext, nonce, key_version)
        VALUES (accept_invitation.new_user_id, accept_invitation.totp_ciphertext,
                accept_invitation.totp_nonce, accept_invitation.totp_key_version);
        UPDATE public.invitations
           SET used_at = now(), used_by = accept_invitation.new_user_id,
               account_id = accept_invitation.new_account_id,
               account_display_name = NULL  -- the name now lives (sealed) on the account
         WHERE id = inv.id;
    END IF;
    PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
    RETURN QUERY SELECT
        outcome,
        CASE WHEN outcome = 'ok' THEN accept_invitation.new_user_id END,
        CASE WHEN outcome = 'ok' THEN accept_invitation.new_account_id END,
        inv.id;
END
$$;

DROP FUNCTION account_set_viewer(uuid, uuid, text, boolean);
-- result: ok | unchanged | not_found | self | account_owner
CREATE FUNCTION account_set_viewer(
    actor uuid, account uuid, viewer_email_hash text, grant_access boolean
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
     WHERE u.email_hash = account_set_viewer.viewer_email_hash
       AND u.disabled_at IS NULL AND u.erased_at IS NULL;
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

DROP FUNCTION platform_users(uuid);
CREATE FUNCTION platform_users(actor uuid)
    RETURNS TABLE (id uuid, email_ct bytea, email_nonce bytea, wrapped_dek bytea,
                   dek_nonce bytea, kek_version integer, platform_role text, disabled boolean,
                   erased boolean, created_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.app_require_platform_owner(platform_users.actor);
    RETURN QUERY
    SELECT u.id, u.email_ct, u.email_nonce, k.wrapped_dek, k.nonce, k.kek_version,
           u.platform_role, u.disabled_at IS NOT NULL, u.erased_at IS NOT NULL, u.created_at
      FROM public.users u LEFT JOIN public.user_data_keys k ON k.user_id = u.id
     ORDER BY u.created_at, u.id;
END
$$;

-- Erasure ----------------------------------------------------------------------------------------
-- The erasure steps, shared by platform_erase_user and reapply_erasures. Never granted to anyone.
CREATE FUNCTION erase_user_data(target uuid) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    hashed TEXT;
    previous_user TEXT := current_setting('app.user_id', true);
    previous_scope TEXT := current_setting('app.scope', true);
BEGIN
    SELECT u.email_hash INTO hashed FROM public.users u WHERE u.id = erase_user_data.target
       FOR UPDATE;
    UPDATE public.users SET disabled_at = coalesce(disabled_at, now())
     WHERE id = erase_user_data.target;
    -- Per-user tables under FORCE RLS: act as the target for these statements.
    PERFORM set_config('app.user_id', erase_user_data.target::text, true);
    UPDATE public.sessions SET revoked_at = now()
     WHERE user_id = erase_user_data.target AND revoked_at IS NULL;
    DELETE FROM public.login_devices WHERE user_id = erase_user_data.target;
    DELETE FROM public.webauthn_challenges WHERE user_id = erase_user_data.target;
    DELETE FROM public.webauthn_credentials WHERE user_id = erase_user_data.target;
    PERFORM set_config('app.user_id', coalesce(previous_user, ''), true);
    DELETE FROM public.totp_secrets WHERE user_id = erase_user_data.target;
    IF hashed IS NOT NULL THEN
        DELETE FROM public.login_attempts WHERE email_hash = hashed;
    END IF;
    PERFORM set_config('app.scope', 'platform', true);
    IF hashed IS NOT NULL THEN
        DELETE FROM public.invitations WHERE email_hash = hashed AND used_at IS NULL;
    END IF;
    UPDATE public.invitations SET email_hash = NULL, account_display_name = NULL
     WHERE used_by = erase_user_data.target;
    PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
    UPDATE public.users
       SET email_hash = NULL, email_ct = NULL, email_nonce = NULL,
           erased_at = coalesce(erased_at, now())
     WHERE id = erase_user_data.target;
    UPDATE public.user_data_keys
       SET wrapped_dek = NULL, nonce = NULL, destroyed_at = coalesce(destroyed_at, now())
     WHERE user_id = erase_user_data.target;
END
$$;
REVOKE ALL ON FUNCTION erase_user_data(uuid) FROM PUBLIC;

-- result: ok | repeated | not_found | self | last_owner | key_reused
CREATE FUNCTION platform_erase_user(actor uuid, target uuid, idempotency_key uuid)
    RETURNS TABLE (result text, erasure_ref uuid, erased_at timestamptz)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    ledger public.erasure_ledger%ROWTYPE;
    target_role TEXT;
    ref UUID;
    erased_when TIMESTAMPTZ;
BEGIN
    PERFORM public.app_require_platform_owner(platform_erase_user.actor);
    SELECT * INTO ledger FROM public.erasure_ledger l WHERE l.user_id = platform_erase_user.target;
    IF FOUND THEN  -- idempotent: the first result, whatever key this request carries
        RETURN QUERY SELECT 'repeated'::text, ledger.erasure_ref, ledger.erased_at;
        RETURN;
    END IF;
    IF EXISTS (SELECT 1 FROM public.erasure_ledger l
                WHERE l.idempotency_key = platform_erase_user.idempotency_key) THEN
        RETURN QUERY SELECT 'key_reused'::text, NULL::uuid, NULL::timestamptz;
        RETURN;
    END IF;
    SELECT u.platform_role INTO target_role FROM public.users u
     WHERE u.id = platform_erase_user.target FOR UPDATE;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::text, NULL::uuid, NULL::timestamptz;
        RETURN;
    END IF;
    IF platform_erase_user.target = platform_erase_user.actor THEN
        RETURN QUERY SELECT 'self'::text, NULL::uuid, NULL::timestamptz;
        RETURN;
    END IF;
    IF target_role = 'owner' AND (
        SELECT count(*) FROM public.users u
         WHERE u.platform_role = 'owner' AND u.erased_at IS NULL AND u.disabled_at IS NULL
           AND u.id <> platform_erase_user.target) = 0
    THEN
        RETURN QUERY SELECT 'last_owner'::text, NULL::uuid, NULL::timestamptz;
        RETURN;
    END IF;
    PERFORM public.erase_user_data(platform_erase_user.target);
    ref := gen_random_uuid();
    erased_when := now();
    INSERT INTO public.erasure_ledger
        (erasure_ref, user_id, idempotency_key, requested_by, erased_at)
    VALUES (ref, platform_erase_user.target, platform_erase_user.idempotency_key,
            platform_erase_user.actor, erased_when);
    RETURN QUERY SELECT 'ok'::text, ref, erased_when;
END
$$;

-- After a restore, before the service starts: erase again every user in the ledger (owner only).
CREATE FUNCTION reapply_erasures() RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    row_ public.erasure_ledger%ROWTYPE;
    applied INTEGER := 0;
BEGIN
    FOR row_ IN SELECT * FROM public.erasure_ledger ORDER BY erased_at LOOP
        PERFORM public.erase_user_data(row_.user_id);
        applied := applied + 1;
    END LOOP;
    RETURN applied;
END
$$;
REVOKE ALL ON FUNCTION reapply_erasures() FROM PUBLIC;

-- Audit details hold no personal data (condition 4) ----------------------------------------------
CREATE FUNCTION audit_details_guard() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog AS $$
DECLARE
    k TEXT;
BEGIN
    IF NEW.details IS NOT NULL AND jsonb_typeof(NEW.details) = 'object' THEN
        FOR k IN SELECT jsonb_object_keys(NEW.details) LOOP
            IF lower(k) ~ '(e_?mail|name|phone|address)$' OR lower(k) ~ '(^|_)ip$' THEN
                RAISE EXCEPTION 'audit_log.details must not hold personal data (key %)', k;
            END IF;
        END LOOP;
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER audit_details_guard BEFORE INSERT ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_details_guard();

-- Grants -----------------------------------------------------------------------------------------
REVOKE ALL ON FUNCTION auth_user_by_email_hash(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_user_by_id(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_user_pii(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_member_accounts(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION invitation_account_name(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION purge_invitation_names() FROM PUBLIC;
REVOKE ALL ON FUNCTION accept_invitation(text, text, bytea, bytea, text, uuid, uuid, bytea, bytea,
    integer, bytea, bytea, integer, bytea, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_set_viewer(uuid, uuid, text, boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_users(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_erase_user(uuid, uuid, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_user_by_email_hash(text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_user_by_id(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION auth_user_pii(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION auth_member_accounts(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION invitation_account_name(text) TO api_app;
GRANT EXECUTE ON FUNCTION purge_invitation_names() TO api_app;
GRANT EXECUTE ON FUNCTION accept_invitation(text, text, bytea, bytea, text, uuid, uuid, bytea,
    bytea, integer, bytea, bytea, integer, bytea, bytea) TO api_app;
GRANT EXECUTE ON FUNCTION account_set_viewer(uuid, uuid, text, boolean) TO api_app;
GRANT EXECUTE ON FUNCTION platform_users(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION platform_erase_user(uuid, uuid, uuid) TO api_app;
"""


def _encrypt_existing() -> None:
    """Give every user a DEK, seal emails and owned account names. Aborts on any failure."""
    bind = op.get_bind()
    bind.execute(text("SELECT set_config('row_security', 'off', true)"))
    users = bind.execute(text("SELECT id, email FROM users ORDER BY id")).all()
    owned = bind.execute(
        text(
            "SELECT a.id, a.display_name, m.user_id FROM accounts a"
            " JOIN account_memberships m ON m.account_id = a.id AND m.role = 'account_owner'"
            " ORDER BY a.id"
        )
    ).all()
    if not users and not owned:
        return
    kek, hkey = _kek(), _hmac_key()
    deks: dict[uuid.UUID, bytes] = {}
    for user_id, email in users:
        dek = secrets.token_bytes(32)
        deks[user_id] = dek
        wrapped, wnonce = seal(kek, dek, dek_aad(user_id, KEK_VERSION))
        ct, nonce = seal(dek, str(email).encode("utf-8"), email_aad(user_id))
        bind.execute(
            text(
                "INSERT INTO user_data_keys (user_id, wrapped_dek, nonce, kek_version)"
                " VALUES (:u, :w, :n, :v)"
            ),
            {"u": user_id, "w": wrapped, "n": wnonce, "v": KEK_VERSION},
        )
        bind.execute(
            text("UPDATE users SET email_hash = :h, email_ct = :c, email_nonce = :n WHERE id = :u"),
            {"h": email_hash(hkey, str(email)), "c": ct, "n": nonce, "u": user_id},
        )
    for account_id, name, owner_id in owned:
        ct, nonce = seal(deks[owner_id], str(name).encode("utf-8"), name_aad(account_id, owner_id))
        bind.execute(
            text(
                "UPDATE accounts SET display_name = NULL, display_name_ct = :c,"
                " display_name_nonce = :n, display_name_key_user = :o WHERE id = :a"
            ),
            {"c": ct, "n": nonce, "o": owner_id, "a": account_id},
        )


def upgrade() -> None:
    op.execute(SCHEMA)
    _encrypt_existing()
    op.execute(CONSTRAINTS)
    op.execute(FUNCTIONS)


# Downgrade --------------------------------------------------------------------------------------

_HERE = Path(__file__).resolve().parent


def _upgrade_sql(filename: str) -> str:
    spec = importlib.util.spec_from_file_location(f"_m_{filename[:4]}", _HERE / filename)
    assert spec is not None and spec.loader is not None  # noqa: S101
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return str(module.UPGRADE)


def _function(sql: str, name: str) -> str:
    """The exact ``CREATE FUNCTION name(...) ... $$;`` block from an earlier migration."""
    match = re.search(rf"CREATE FUNCTION {name}\(.*?\n\$\$;\n", sql, re.S)
    if match is None:
        raise RuntimeError(f"0009 downgrade: {name} not found")
    return match.group(0)


def _decrypt_back() -> None:
    bind = op.get_bind()
    bind.execute(text("SELECT set_config('row_security', 'off', true)"))
    rows = bind.execute(
        text(
            "SELECT u.id, u.email_ct, u.email_nonce, u.erased_at IS NOT NULL,"
            " k.wrapped_dek, k.nonce, k.kek_version"
            " FROM users u LEFT JOIN user_data_keys k ON k.user_id = u.id ORDER BY u.id"
        )
    ).all()
    accounts = bind.execute(
        text(
            "SELECT id, display_name_ct, display_name_nonce, display_name_key_user FROM accounts"
            " WHERE display_name IS NULL"
        )
    ).all()
    if not rows and not accounts:
        return
    kek = _kek() if any(r[4] is not None for r in rows) else b""
    deks: dict[uuid.UUID, bytes] = {}
    for user_id, ct, nonce, erased, wrapped, wnonce, version in rows:
        if erased or wrapped is None:
            email = f"erased-{user_id.hex}@erased.invalid"
        else:
            try:
                dek = open_(kek, bytes(wrapped), bytes(wnonce), dek_aad(user_id, int(version)))
                email = open_(dek, bytes(ct), bytes(nonce), email_aad(user_id)).decode("utf-8")
            except InvalidTag:
                raise RuntimeError("0009 downgrade: a data key or email does not decrypt") from None
            deks[user_id] = dek
        bind.execute(text("UPDATE users SET email = :e WHERE id = :u"), {"e": email, "u": user_id})
    for account_id, ct, nonce, owner_id in accounts:
        dek_ = deks.get(owner_id)
        if dek_ is None:
            name = ERASED_ACCOUNT
        else:
            try:
                name = open_(dek_, bytes(ct), bytes(nonce), name_aad(account_id, owner_id)).decode()
            except InvalidTag:
                raise RuntimeError("0009 downgrade: an account name does not decrypt") from None
        bind.execute(
            text("UPDATE accounts SET display_name = :n WHERE id = :a"),
            {"n": name, "a": account_id},
        )


DOWNGRADE_DROP = """
DROP TRIGGER audit_details_guard ON audit_log;
DROP FUNCTION audit_details_guard();
DROP FUNCTION reapply_erasures();
DROP FUNCTION platform_erase_user(uuid, uuid, uuid);
DROP FUNCTION erase_user_data(uuid);
DROP FUNCTION platform_users(uuid);
DROP FUNCTION account_set_viewer(uuid, uuid, text, boolean);
DROP FUNCTION accept_invitation(text, text, bytea, bytea, text, uuid, uuid, bytea, bytea, integer,
    bytea, bytea, integer, bytea, bytea);
DROP FUNCTION purge_invitation_names();
DROP FUNCTION invitation_account_name(text);
DROP FUNCTION auth_member_accounts(uuid);
DROP FUNCTION auth_user_pii(uuid);
DROP FUNCTION auth_user_by_id(uuid);
DROP FUNCTION auth_user_by_email_hash(text);
ALTER TABLE users ADD COLUMN email TEXT;
ALTER TABLE accounts DROP CONSTRAINT accounts_name_plain_or_sealed;
"""

DOWNGRADE_SCHEMA = """
SELECT set_config('app.scope', 'platform', true);
UPDATE invitations SET email_hash = repeat('0', 64) WHERE email_hash IS NULL;
ALTER TABLE invitations ALTER COLUMN email_hash SET NOT NULL;
ALTER TABLE accounts
    DROP COLUMN display_name_key_user,
    DROP COLUMN display_name_nonce,
    DROP COLUMN display_name_ct,
    ALTER COLUMN display_name SET NOT NULL;
DROP TABLE erasure_ledger;
DROP TABLE user_data_keys;
"""

USERS_REBUILD = """
CREATE TEMP TABLE fk_0009 ON COMMIT DROP AS
    SELECT conrelid::regclass::text AS tbl, conname, pg_get_constraintdef(oid) AS def
      FROM pg_constraint WHERE contype = 'f' AND confrelid = 'public.users'::regclass;
DO $$
DECLARE r RECORD;
BEGIN
    FOR r IN SELECT * FROM fk_0009 LOOP
        EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', r.tbl, r.conname);
    END LOOP;
END
$$;
ALTER TABLE users RENAME TO users_0009;
ALTER TABLE users_0009 RENAME CONSTRAINT users_pkey TO users_pkey_0009;
ALTER TABLE users_0009
    RENAME CONSTRAINT users_password_hash_check TO users_password_hash_check_0009;
ALTER TABLE users_0009
    RENAME CONSTRAINT users_platform_role_check TO users_platform_role_check_0009;
DROP INDEX users_email_hash;
CREATE TABLE users (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    email         TEXT        NOT NULL UNIQUE CHECK (email = lower(email) AND email LIKE '%_@_%'),
    password_hash TEXT        NOT NULL CHECK (length(password_hash) > 0),
    platform_role TEXT        NOT NULL DEFAULT 'none'
                              CHECK (platform_role IN ('owner', 'admin', 'none')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    disabled_at   TIMESTAMPTZ
);
INSERT INTO users (id, email, password_hash, platform_role, created_at, disabled_at)
    SELECT id, email, password_hash, platform_role, created_at, disabled_at FROM users_0009;
DROP TABLE users_0009;
DO $$
DECLARE r RECORD;
BEGIN
    FOR r IN SELECT * FROM fk_0009 LOOP
        EXECUTE format('ALTER TABLE %s ADD CONSTRAINT %I %s', r.tbl, r.conname, r.def);
    END LOOP;
END
$$;
DROP TABLE fk_0009;
"""
"""users is rebuilt so that its columns come back in the 0002 order (the shape tests compare
ordinal positions). Every foreign key that references users is dropped and recreated with its
exact name and definition, read from the catalog; identifiers are quoted by format(%I)."""


def downgrade() -> None:
    op.execute(DOWNGRADE_DROP)
    _decrypt_back()
    op.execute(DOWNGRADE_SCHEMA)
    op.execute(USERS_REBUILD)
    m0004 = _upgrade_sql("0004_users_lookup.py")
    m0008 = _upgrade_sql("0008_invitations_user_admin.py")
    restore = [
        _function(m0004, "auth_user_by_email"),
        _function(m0004, "auth_user_by_id"),
        _function(m0008, "accept_invitation"),
        _function(m0008, "account_set_viewer"),
        _function(m0008, "platform_users"),
    ]
    op.execute(
        "\n".join(restore)
        + """
REVOKE ALL ON FUNCTION auth_user_by_email(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_user_by_id(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_user_by_email(text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_user_by_id(uuid) TO api_app;
REVOKE ALL ON FUNCTION accept_invitation(text, text, text, text, uuid, bytea, bytea, integer)
    FROM PUBLIC;
REVOKE ALL ON FUNCTION account_set_viewer(uuid, uuid, text, boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_users(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION accept_invitation(text, text, text, text, uuid, bytea, bytea, integer)
    TO api_app;
GRANT EXECUTE ON FUNCTION account_set_viewer(uuid, uuid, text, boolean) TO api_app;
GRANT EXECUTE ON FUNCTION platform_users(uuid) TO api_app;
"""
    )
