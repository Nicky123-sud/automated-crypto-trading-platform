"""The account owner's own record of who they gave read-only access to (TD-68, #448).

A grant never says whether an address has a login (owner decision, 8 Dec 2026). A list of the real
memberships would say exactly that, so the list is kept apart from them:

- ``viewer_access``: one row for each address the account owner gave access to and has not ended,
  whether or not anybody has that login. The address is sealed under the account owner's data key
  (TD-07); ``email_hash`` is the blind index. ``viewer_id`` is the login it reached, if any; no
  function that lists returns it. Row-level security, forced, by account; no role may touch the
  table itself.
- Memberships from before this migration get a row with ``earlier`` set and no address, because the
  address cannot be sealed here. A new grant never changes such a row: that would show that the new
  address is the one behind it.
- ``account_viewer_grant`` gives access (through ``account_set_viewer``) and writes the row, in one
  transaction. ``account_viewer_end`` takes a row or an address, and removes the rows and the
  membership behind them, also when that login is disabled. ``account_viewers`` lists. All three:
  the account owner, in their own session's account only. Giving and ending wait for each other,
  one account at a time, so a membership is never left without a row; and an end by address finds
  the membership even without one. A grant also waits for the erasure of the person it names.
- When a user is erased, ``viewer_access_forget`` removes the address from every row about them. The
  row itself stays, without a name, so that the account owner can still end it.

``api_app`` loses ``account_set_viewer``: access could otherwise be given without a row.

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-28
"""

from __future__ import annotations

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE viewer_access (
    id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id  UUID        NOT NULL REFERENCES accounts (id) ON DELETE CASCADE,
    email_hash  TEXT,
    email_ct    BYTEA,
    email_nonce BYTEA       CHECK (octet_length(email_nonce) = 12),
    viewer_id   UUID        REFERENCES users (id),
    earlier     BOOLEAN     NOT NULL DEFAULT false,
    granted_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((email_ct IS NULL) = (email_nonce IS NULL)),
    CHECK (NOT earlier OR email_ct IS NULL)
);
CREATE UNIQUE INDEX viewer_access_one_per_address
    ON viewer_access (account_id, email_hash) WHERE NOT earlier;
CREATE INDEX viewer_access_hash ON viewer_access (email_hash);
CREATE INDEX viewer_access_viewer ON viewer_access (viewer_id);
COMMENT ON COLUMN viewer_access.viewer_id IS
    'never shown: it says whether the address has a login';

-- Memberships from before. account_memberships is under FORCE RLS, also for its owner.
ALTER TABLE account_memberships NO FORCE ROW LEVEL SECURITY;
INSERT INTO viewer_access (account_id, email_hash, viewer_id, earlier, granted_at)
SELECT m.account_id, u.email_hash, m.user_id, true, m.created_at
  FROM account_memberships m JOIN users u ON u.id = m.user_id
 WHERE m.role = 'viewer';
ALTER TABLE account_memberships FORCE ROW LEVEL SECURITY;

ALTER TABLE viewer_access ENABLE ROW LEVEL SECURITY;
ALTER TABLE viewer_access FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON viewer_access
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());
-- Erasure reaches every account's rows, and can only leave a row without its address.
CREATE POLICY erasure_finds ON viewer_access FOR SELECT USING (app_platform_scope());
CREATE POLICY erasure_forgets ON viewer_access FOR UPDATE
    USING (app_platform_scope()) WITH CHECK (email_hash IS NULL AND email_ct IS NULL);
REVOKE ALL ON viewer_access FROM PUBLIC;

-- Never granted: the check that the three functions below share.
CREATE FUNCTION viewer_access_require_owner(actor uuid, account uuid) RETURNS void
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
BEGIN
    IF viewer_access_require_owner.actor IS NULL
       OR viewer_access_require_owner.actor IS DISTINCT FROM public.app_user_id()
       OR viewer_access_require_owner.account IS NULL
       OR viewer_access_require_owner.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'actor and account must be the session user and account';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.account_memberships m
          JOIN public.accounts a ON a.id = m.account_id
          JOIN public.users u ON u.id = m.user_id
         WHERE m.account_id = viewer_access_require_owner.account
           AND m.user_id = viewer_access_require_owner.actor
           AND m.role = 'account_owner'
           AND a.status = 'active'
           AND u.disabled_at IS NULL
           AND u.erased_at IS NULL
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'account owner only';
    END IF;
END
$$;

-- result: as account_set_viewer, for the audit row only.
CREATE FUNCTION account_viewer_grant(
    actor uuid, account uuid, address_hash text, address_ct bytea, address_nonce bytea
) RETURNS TABLE (result text, viewer_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
#variable_conflict use_column
DECLARE
    outcome TEXT;
    viewer UUID;
BEGIN
    PERFORM public.viewer_access_require_owner(
        account_viewer_grant.actor, account_viewer_grant.account);
    IF account_viewer_grant.address_hash IS NULL OR account_viewer_grant.address_ct IS NULL
       OR account_viewer_grant.address_nonce IS NULL
    THEN
        RAISE EXCEPTION USING ERRCODE = '22004', MESSAGE = 'an address is needed';
    END IF;
    PERFORM 1 FROM public.accounts WHERE id = account_viewer_grant.account FOR NO KEY UPDATE;
    PERFORM 1 FROM public.users WHERE email_hash = account_viewer_grant.address_hash FOR KEY SHARE;
    SELECT s.result, s.viewer_id INTO outcome, viewer
      FROM public.account_set_viewer(account_viewer_grant.actor, account_viewer_grant.account,
                                     account_viewer_grant.address_hash, true) s;
    IF outcome <> 'self' THEN
        INSERT INTO public.viewer_access AS v
               (account_id, email_hash, email_ct, email_nonce, viewer_id)
        VALUES (account_viewer_grant.account, account_viewer_grant.address_hash,
                account_viewer_grant.address_ct, account_viewer_grant.address_nonce, viewer)
        ON CONFLICT (account_id, email_hash) WHERE NOT earlier DO UPDATE
           SET email_ct = excluded.email_ct, email_nonce = excluded.email_nonce,
               viewer_id = coalesce(excluded.viewer_id, v.viewer_id), granted_at = now();
    END IF;
    RETURN QUERY SELECT outcome, viewer;
END
$$;

-- By row (entry) or by address. result, for the audit row only: ok (a membership ended) or
-- unchanged (there was none).
CREATE FUNCTION account_viewer_end(actor uuid, account uuid, entry uuid, address_hash text)
    RETURNS TABLE (result text, viewer_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
#variable_conflict use_column
DECLARE
    address TEXT := account_viewer_end.address_hash;
    viewer UUID;
    changed INTEGER;
BEGIN
    PERFORM public.viewer_access_require_owner(
        account_viewer_end.actor, account_viewer_end.account);
    PERFORM 1 FROM public.accounts WHERE id = account_viewer_end.account FOR NO KEY UPDATE;
    SELECT v.viewer_id, coalesce(v.email_hash, address) INTO viewer, address
      FROM public.viewer_access v
     WHERE v.account_id = account_viewer_end.account
       AND (v.id = account_viewer_end.entry OR v.email_hash = account_viewer_end.address_hash)
     ORDER BY v.viewer_id NULLS LAST LIMIT 1;
    IF NOT FOUND THEN
        address := account_viewer_end.address_hash;  -- SELECT INTO emptied it
    END IF;
    IF viewer IS NULL THEN
        SELECT u.id INTO viewer FROM public.users u WHERE u.email_hash = address;
    END IF;
    DELETE FROM public.account_memberships m
     WHERE m.account_id = account_viewer_end.account AND m.user_id = viewer
       AND m.role = 'viewer';
    GET DIAGNOSTICS changed = ROW_COUNT;
    DELETE FROM public.viewer_access v
     WHERE v.account_id = account_viewer_end.account
       AND (v.id = account_viewer_end.entry OR v.email_hash = account_viewer_end.address_hash
            OR v.viewer_id = viewer);
    RETURN QUERY SELECT CASE WHEN changed = 0 THEN 'unchanged' ELSE 'ok' END, viewer;
END
$$;

CREATE FUNCTION account_viewers(actor uuid, account uuid)
    RETURNS TABLE (id uuid, email_ct bytea, email_nonce bytea, earlier boolean,
                   granted_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
#variable_conflict use_column
BEGIN
    PERFORM public.viewer_access_require_owner(account_viewers.actor, account_viewers.account);
    RETURN QUERY
    SELECT v.id, v.email_ct, v.email_nonce, v.earlier, v.granted_at
      FROM public.viewer_access v
     WHERE v.account_id = account_viewers.account
     ORDER BY v.granted_at DESC, v.id;
END
$$;

CREATE FUNCTION viewer_access_forget() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    UPDATE public.viewer_access
       SET email_hash = NULL, email_ct = NULL, email_nonce = NULL
     WHERE email_hash = OLD.email_hash OR viewer_id = OLD.id;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN NULL;
END
$$;
CREATE TRIGGER viewer_access_forget AFTER UPDATE OF email_hash ON users
    FOR EACH ROW WHEN (OLD.email_hash IS NOT NULL AND NEW.email_hash IS NULL)
    EXECUTE FUNCTION viewer_access_forget();

REVOKE ALL ON FUNCTION viewer_access_require_owner(uuid, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION viewer_access_forget() FROM PUBLIC;
REVOKE ALL ON FUNCTION account_viewer_grant(uuid, uuid, text, bytea, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_viewer_end(uuid, uuid, uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_viewers(uuid, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION account_viewer_grant(uuid, uuid, text, bytea, bytea) TO api_app;
GRANT EXECUTE ON FUNCTION account_viewer_end(uuid, uuid, uuid, text) TO api_app;
GRANT EXECUTE ON FUNCTION account_viewers(uuid, uuid) TO api_app;
REVOKE EXECUTE ON FUNCTION account_set_viewer(uuid, uuid, text, boolean) FROM api_app;
"""

# The memberships stay: only the record of the addresses is lost.
DOWNGRADE = r"""
GRANT EXECUTE ON FUNCTION account_set_viewer(uuid, uuid, text, boolean) TO api_app;
DROP TRIGGER viewer_access_forget ON users;
DROP FUNCTION viewer_access_forget();
DROP FUNCTION account_viewers(uuid, uuid);
DROP FUNCTION account_viewer_end(uuid, uuid, uuid, text);
DROP FUNCTION account_viewer_grant(uuid, uuid, text, bytea, bytea);
DROP FUNCTION viewer_access_require_owner(uuid, uuid);
DROP TABLE viewer_access;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
