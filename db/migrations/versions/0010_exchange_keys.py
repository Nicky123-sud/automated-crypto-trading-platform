"""Per-account exchange keys, testnet only (S2-14a, #111; A46, A48).

- ``exchange_keys``: one row per account. The API key and secret are sealed together (AES-256-GCM)
  under the account owner's TD-07 data key (``user_data_keys``, wrapped by ``PII_KEK``), with
  additional authenticated data made of the account id, the owner's user id and the purpose
  ``exchange-key``: a ciphertext moved to another account or owner, or used for another purpose,
  does not decrypt. No second master key. Stored beside it: the venue (only
  ``binance-spot-testnet``), the last 4 characters of the API key, the permissions as checked and
  when. FORCE RLS on the session account; **no table grant to anyone**: only the functions below.
- ``exchange_key_submissions``: one row per submission attempt (accepted or not), for the limit of
  5 per account per hour. No key material. FORCE RLS, no grant.
- Functions (``SECURITY DEFINER``, fixed ``search_path``, EXECUTE for ``api_app`` only):
  ``account_note_key_submission`` (count, after recording this attempt),
  ``account_put_exchange_key``, ``account_exchange_key_status``,
  ``account_delete_exchange_key`` (deletes and halts the account, L2, persistently),
  ``account_sealed_exchange_key`` (the sealed row and the owner's wrapped key, for the execution
  client only; no route calls it) and ``exchange_key_integrity_halt`` (a key that fails to decrypt
  halts its account and is audited). Every function refuses an account other than the session's.
- ``erase_user_data`` (TD-07) also deletes the exchange keys of every account the erased user owns
  and halts those accounts. Destroying the owner's data key already makes every copy unreadable.

The downgrade drops both tables and the functions and restores ``erase_user_data`` from 0009.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-08
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

UPGRADE = r"""
-- Tables -----------------------------------------------------------------------------------------
CREATE TABLE exchange_keys (
    account_id     UUID        PRIMARY KEY REFERENCES accounts (id) ON DELETE CASCADE,
    owner_user_id  UUID        NOT NULL REFERENCES users (id),
    venue          TEXT        NOT NULL CHECK (venue = 'binance-spot-testnet'),
    key_hint       TEXT        NOT NULL CHECK (key_hint ~ '^[A-Za-z0-9]{4}$'),
    sealed         BYTEA       NOT NULL CHECK (octet_length(sealed) BETWEEN 17 AND 4096),
    nonce          BYTEA       NOT NULL CHECK (octet_length(nonce) = 12),
    permissions    JSONB       NOT NULL CHECK (jsonb_typeof(permissions) = 'object'),
    checked_at     TIMESTAMPTZ NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE exchange_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE exchange_keys FORCE ROW LEVEL SECURITY;
CREATE POLICY exchange_keys_account ON exchange_keys
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());
REVOKE ALL ON exchange_keys FROM PUBLIC;

CREATE TABLE exchange_key_submissions (
    id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id  UUID        NOT NULL REFERENCES accounts (id) ON DELETE CASCADE,
    at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX exchange_key_submissions_account_at ON exchange_key_submissions (account_id, at);
ALTER TABLE exchange_key_submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE exchange_key_submissions FORCE ROW LEVEL SECURITY;
CREATE POLICY exchange_key_submissions_account ON exchange_key_submissions
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());
REVOKE ALL ON exchange_key_submissions FROM PUBLIC;

-- Checks shared by the account-owner functions. Never granted. ----------------------------------
CREATE FUNCTION exchange_key_require_owner(actor uuid, account uuid) RETURNS void
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF exchange_key_require_owner.actor IS NULL
       OR exchange_key_require_owner.actor IS DISTINCT FROM public.app_user_id()
       OR exchange_key_require_owner.account IS NULL
       OR exchange_key_require_owner.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'actor and account must be the session user and account';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.account_memberships m
          JOIN public.accounts a ON a.id = m.account_id
          JOIN public.users u ON u.id = m.user_id
         WHERE m.account_id = exchange_key_require_owner.account
           AND m.user_id = exchange_key_require_owner.actor
           AND m.role = 'account_owner'
           AND a.status = 'active'
           AND u.disabled_at IS NULL
           AND u.erased_at IS NULL
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'account owner only';
    END IF;
END
$$;
REVOKE ALL ON FUNCTION exchange_key_require_owner(uuid, uuid) FROM PUBLIC;

-- Set the account's halt (never clear it); halt_state is under FORCE RLS. Never granted.
CREATE FUNCTION exchange_key_halt(account uuid, why text, who text) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.account_id', true);
BEGIN
    PERFORM set_config('app.account_id', exchange_key_halt.account::text, true);
    INSERT INTO public.halt_state (account_id, halted, level, reason, set_by)
    VALUES (exchange_key_halt.account, TRUE, 'L2', exchange_key_halt.why, exchange_key_halt.who)
    ON CONFLICT (account_id) DO NOTHING;
    UPDATE public.halt_state
       SET halted = TRUE, level = 'L2', reason = exchange_key_halt.why,
           set_by = exchange_key_halt.who, set_at = now()
     WHERE account_id = exchange_key_halt.account
       AND (NOT halted OR level IS NULL OR level = 'L1');
    PERFORM set_config('app.account_id', coalesce(previous, ''), true);
END
$$;
REVOKE ALL ON FUNCTION exchange_key_halt(uuid, text, text) FROM PUBLIC;

-- Account owner ----------------------------------------------------------------------------------
-- Record one submission attempt and return how many the account made in the last hour.
CREATE FUNCTION account_note_key_submission(actor uuid, account uuid) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    total INTEGER;
BEGIN
    PERFORM public.exchange_key_require_owner(actor, account);
    -- One attempt at a time per account, so two parallel requests cannot both see "5".
    PERFORM pg_advisory_xact_lock(hashtextextended('exchange_key:' || account::text, 0));
    INSERT INTO public.exchange_key_submissions (account_id)
    VALUES (account_note_key_submission.account);
    SELECT count(*) INTO total FROM public.exchange_key_submissions s
     WHERE s.account_id = account_note_key_submission.account AND s.at > now() - interval '1 hour';
    DELETE FROM public.exchange_key_submissions s
     WHERE s.account_id = account_note_key_submission.account AND s.at <= now() - interval '1 day';
    RETURN total;
END
$$;

-- result: created | replaced
CREATE FUNCTION account_put_exchange_key(
    actor uuid, account uuid, key_hint text, sealed bytea, nonce bytea, permissions jsonb,
    checked_at timestamptz
) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    existed BOOLEAN;
BEGIN
    PERFORM public.exchange_key_require_owner(account_put_exchange_key.actor,
                                              account_put_exchange_key.account);
    SELECT EXISTS (SELECT 1 FROM public.exchange_keys k
                    WHERE k.account_id = account_put_exchange_key.account) INTO existed;
    INSERT INTO public.exchange_keys
        (account_id, owner_user_id, venue, key_hint, sealed, nonce, permissions, checked_at)
    VALUES (account_put_exchange_key.account, account_put_exchange_key.actor,
            'binance-spot-testnet', account_put_exchange_key.key_hint,
            account_put_exchange_key.sealed, account_put_exchange_key.nonce,
            account_put_exchange_key.permissions, account_put_exchange_key.checked_at)
    ON CONFLICT (account_id) DO UPDATE
       SET owner_user_id = EXCLUDED.owner_user_id, venue = EXCLUDED.venue,
           key_hint = EXCLUDED.key_hint, sealed = EXCLUDED.sealed, nonce = EXCLUDED.nonce,
           permissions = EXCLUDED.permissions, checked_at = EXCLUDED.checked_at,
           updated_at = now();
    RETURN CASE WHEN existed THEN 'replaced' ELSE 'created' END;
END
$$;

-- Status only: never the sealed value.
CREATE FUNCTION account_exchange_key_status(actor uuid, account uuid)
    RETURNS TABLE (venue text, key_hint text, permissions jsonb, checked_at timestamptz,
                   readable boolean)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.exchange_key_require_owner(actor, account);
    RETURN QUERY
    SELECT k.venue, k.key_hint, k.permissions, k.checked_at,
           (d.wrapped_dek IS NOT NULL AND d.destroyed_at IS NULL)
      FROM public.exchange_keys k
      LEFT JOIN public.user_data_keys d ON d.user_id = k.owner_user_id
     WHERE k.account_id = account_exchange_key_status.account;
END
$$;

-- result: deleted | absent. The account is halted either way.
CREATE FUNCTION account_delete_exchange_key(actor uuid, account uuid) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    removed INTEGER;
BEGIN
    PERFORM public.exchange_key_require_owner(actor, account);
    DELETE FROM public.exchange_keys k WHERE k.account_id = account_delete_exchange_key.account;
    GET DIAGNOSTICS removed = ROW_COUNT;
    PERFORM public.exchange_key_halt(account_delete_exchange_key.account,
                                     'exchange key removed by the account owner',
                                     'account owner');
    RETURN CASE WHEN removed = 0 THEN 'absent' ELSE 'deleted' END;
END
$$;

-- Execution client (Phase 4) ---------------------------------------------------------------------
-- The sealed key of the session account and its owner's wrapped data key. No route calls it.
CREATE FUNCTION account_sealed_exchange_key(account uuid)
    RETURNS TABLE (owner_user_id uuid, sealed bytea, nonce bytea, wrapped_dek bytea,
                   dek_nonce bytea, kek_version integer)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF account_sealed_exchange_key.account IS NULL
       OR account_sealed_exchange_key.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    RETURN QUERY
    SELECT k.owner_user_id, k.sealed, k.nonce, d.wrapped_dek, d.nonce, d.kek_version
      FROM public.exchange_keys k
      LEFT JOIN public.user_data_keys d ON d.user_id = k.owner_user_id
     WHERE k.account_id = account_sealed_exchange_key.account;
END
$$;

-- A key that fails to decrypt halts its account and is audited (no key material).
CREATE FUNCTION exchange_key_integrity_halt(account uuid) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.account_id', true);
BEGIN
    IF exchange_key_integrity_halt.account IS NULL
       OR exchange_key_integrity_halt.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    PERFORM public.exchange_key_halt(exchange_key_integrity_halt.account,
                                     'exchange key failed its integrity check', 'system');
    PERFORM set_config('app.account_id', exchange_key_integrity_halt.account::text, true);
    INSERT INTO public.audit_log (account_id, actor, action, details)
    VALUES (exchange_key_integrity_halt.account, 'api', 'account.exchange_key.integrity_failed',
            '{}'::jsonb);
    PERFORM set_config('app.account_id', coalesce(previous, ''), true);
END
$$;

-- Erasure (TD-07): remove the erased owner's accounts' exchange keys and halt them. Never granted.
CREATE FUNCTION erase_exchange_keys(target uuid) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    owned UUID;
    previous TEXT := current_setting('app.account_id', true);
BEGIN
    FOR owned IN
        SELECT m.account_id FROM public.account_memberships m
         WHERE m.user_id = erase_exchange_keys.target AND m.role = 'account_owner'
        UNION
        SELECT k.account_id FROM public.exchange_keys k
         WHERE k.owner_user_id = erase_exchange_keys.target
    LOOP
        PERFORM set_config('app.account_id', owned::text, true);
        DELETE FROM public.exchange_keys WHERE account_id = owned;
        DELETE FROM public.exchange_key_submissions WHERE account_id = owned;
        PERFORM public.exchange_key_halt(owned, 'account owner erased', 'platform owner');
    END LOOP;
    PERFORM set_config('app.account_id', coalesce(previous, ''), true);
END
$$;
REVOKE ALL ON FUNCTION erase_exchange_keys(uuid) FROM PUBLIC;

-- Grants -----------------------------------------------------------------------------------------
REVOKE ALL ON FUNCTION account_note_key_submission(uuid, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_put_exchange_key(uuid, uuid, text, bytea, bytea, jsonb, timestamptz)
    FROM PUBLIC;
REVOKE ALL ON FUNCTION account_exchange_key_status(uuid, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_delete_exchange_key(uuid, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_sealed_exchange_key(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION exchange_key_integrity_halt(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION account_note_key_submission(uuid, uuid) TO api_app;
GRANT EXECUTE ON FUNCTION account_put_exchange_key(uuid, uuid, text, bytea, bytea, jsonb,
    timestamptz) TO api_app;
GRANT EXECUTE ON FUNCTION account_exchange_key_status(uuid, uuid) TO api_app;
GRANT EXECUTE ON FUNCTION account_delete_exchange_key(uuid, uuid) TO api_app;
GRANT EXECUTE ON FUNCTION account_sealed_exchange_key(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION exchange_key_integrity_halt(uuid) TO api_app;
"""

_HERE = Path(__file__).resolve().parent


def _erase_0009() -> str:
    """``erase_user_data`` exactly as 0009 created it (0009 is frozen by a hash test)."""
    spec = importlib.util.spec_from_file_location("_m_0009", _HERE / "0009_crypto_shredding.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("0010: cannot load 0009")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    match = re.search(r"CREATE FUNCTION erase_user_data\(.*?\n\$\$;\n", str(module.FUNCTIONS), re.S)
    if match is None:
        raise RuntimeError("0010: erase_user_data not found in 0009")
    return match.group(0)


def _erase_0010() -> str:
    """0009's ``erase_user_data`` plus the exchange keys, as one replacement."""
    body = _erase_0009().replace(
        "CREATE FUNCTION erase_user_data(", "CREATE OR REPLACE FUNCTION erase_user_data(", 1
    )
    marker = "    UPDATE public.user_data_keys\n"
    if body.count(marker) != 1:
        raise RuntimeError("0010: unexpected erase_user_data body in 0009")
    return body.replace(
        marker, "    PERFORM public.erase_exchange_keys(erase_user_data.target);\n" + marker, 1
    )


DOWNGRADE_DROP = """
DROP FUNCTION exchange_key_integrity_halt(uuid);
DROP FUNCTION account_sealed_exchange_key(uuid);
DROP FUNCTION account_delete_exchange_key(uuid, uuid);
DROP FUNCTION account_exchange_key_status(uuid, uuid);
DROP FUNCTION account_put_exchange_key(uuid, uuid, text, bytea, bytea, jsonb, timestamptz);
DROP FUNCTION account_note_key_submission(uuid, uuid);
DROP FUNCTION erase_exchange_keys(uuid);
DROP FUNCTION exchange_key_halt(uuid, text, text);
DROP FUNCTION exchange_key_require_owner(uuid, uuid);
DROP TABLE exchange_key_submissions;
DROP TABLE exchange_keys;
"""


def upgrade() -> None:
    op.execute(UPGRADE)
    op.execute(_erase_0010())


def downgrade() -> None:
    op.execute(_erase_0009().replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    op.execute(DOWNGRADE_DROP)
