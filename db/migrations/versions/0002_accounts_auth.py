"""Accounts, auth schema, row-level security and the ``api_app`` role (S2-02, ADR-012).

Tenancy unit: the trading account. Every per-account row carries ``account_id`` and is protected by
FORCE ROW LEVEL SECURITY, so one account never sees or affects another even if application code
forgets a filter. Session settings read by the policies (all transaction-local, all fail closed
when missing):

- ``app.account_id``: the account the transaction acts for;
- ``app.user_id``: the signed-in user (``sessions`` and the user's own memberships);
- ``app.scope = 'platform'``: platform rows (``account_id IS NULL``) in ``audit_log`` and
  ``halt_state``. Who may set it is decided by the API (S2-04); the database only enforces it.

``halt_state`` becomes one row per account plus one platform row. Everything still starts halted,
and clearing a halt is now an allow-list: only the table owner may do it.

No password, email or personal data appears here. The ``api_login`` login role is created outside
migrations by ``db/roles.py provision-api-login``.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UPGRADE = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'api_app') THEN
        CREATE ROLE api_app NOLOGIN NOBYPASSRLS;
    END IF;
END
$$;
ALTER ROLE api_app NOLOGIN NOBYPASSRLS;
ALTER ROLE trading_app NOBYPASSRLS;

-- Accounts and authentication ------------------------------------------------------------------

CREATE TABLE accounts (
    id           UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    display_name TEXT        NOT NULL CHECK (length(display_name) BETWEEN 1 AND 100),
    status       TEXT        NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    email         TEXT        NOT NULL UNIQUE CHECK (email = lower(email) AND email LIKE '%_@_%'),
    password_hash TEXT        NOT NULL CHECK (length(password_hash) > 0),
    platform_role TEXT        NOT NULL DEFAULT 'none'
                              CHECK (platform_role IN ('owner', 'admin', 'none')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    disabled_at   TIMESTAMPTZ
);

CREATE TABLE account_memberships (
    account_id UUID        NOT NULL REFERENCES accounts (id),
    user_id    UUID        NOT NULL REFERENCES users (id),
    role       TEXT        NOT NULL CHECK (role IN ('account_owner', 'viewer')),
    granted_by UUID        REFERENCES users (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, user_id)
);
CREATE UNIQUE INDEX account_memberships_one_owner
    ON account_memberships (account_id) WHERE role = 'account_owner';
CREATE INDEX account_memberships_user ON account_memberships (user_id);

CREATE TABLE invitations (
    id           UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    email_hash   TEXT        NOT NULL,
    token_hash   TEXT        NOT NULL UNIQUE,
    invited_by   UUID        NOT NULL REFERENCES users (id),
    account_role TEXT        NOT NULL CHECK (account_role IN ('account_owner', 'viewer')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   TIMESTAMPTZ NOT NULL,
    used_at      TIMESTAMPTZ
);

-- Encrypted in the application; this table never holds a plaintext TOTP secret.
CREATE TABLE totp_secrets (
    user_id     UUID        PRIMARY KEY REFERENCES users (id),
    ciphertext  BYTEA       NOT NULL,
    nonce       BYTEA       NOT NULL,
    key_version INTEGER     NOT NULL CHECK (key_version > 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE webauthn_credentials (
    credential_id BYTEA       PRIMARY KEY,
    user_id       UUID        NOT NULL REFERENCES users (id),
    public_key    BYTEA       NOT NULL,
    sign_count    BIGINT      NOT NULL DEFAULT 0 CHECK (sign_count >= 0),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX webauthn_credentials_user ON webauthn_credentials (user_id);

-- The session token is never stored, only its hash.
CREATE TABLE sessions (
    id_hash           TEXT        PRIMARY KEY,
    user_id           UUID        NOT NULL REFERENCES users (id),
    active_account_id UUID        REFERENCES accounts (id),
    role_context      TEXT        NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at        TIMESTAMPTZ NOT NULL,
    revoked_at        TIMESTAMPTZ
);
CREATE INDEX sessions_user ON sessions (user_id);

-- No raw email or IP address: both are hashed by the application.
CREATE TABLE login_attempts (
    id         BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email_hash TEXT        NOT NULL,
    ip_hash    TEXT        NOT NULL,
    at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    success    BOOLEAN     NOT NULL
);
CREATE INDEX login_attempts_email_at ON login_attempts (email_hash, at);
CREATE INDEX login_attempts_ip_at ON login_attempts (ip_hash, at);

-- Per-account columns on the existing tables --------------------------------------------------

ALTER TABLE capital_ledger ADD COLUMN account_id UUID REFERENCES accounts (id);
ALTER TABLE risk_events ADD COLUMN account_id UUID REFERENCES accounts (id);
ALTER TABLE audit_log
    ADD COLUMN account_id UUID REFERENCES accounts (id),
    ADD COLUMN actor_user_id UUID;
COMMENT ON COLUMN audit_log.account_id IS 'NULL means a platform event';

-- One halt row per account plus the platform row (account_id IS NULL).
ALTER TABLE halt_state DROP CONSTRAINT halt_state_pkey;
ALTER TABLE halt_state DROP COLUMN id;
ALTER TABLE halt_state ADD COLUMN account_id UUID REFERENCES accounts (id);
CREATE UNIQUE INDEX halt_state_one_row_per_account
    ON halt_state (account_id) NULLS NOT DISTINCT;
COMMENT ON TABLE halt_state IS
    'One row per account plus the platform row (account_id IS NULL); every row starts halted';

-- Backfill: the existing halt row is now the platform row. The owner account gets its own halted
-- row from the trigger below, and the pre-existing account rows (none expected) belong to it.
-- SECURITY DEFINER so the row is created whoever inserts the account. FORCE RLS binds the table
-- owner too (unless it is a superuser), so the insert runs with app.account_id set to the new
-- account, and the caller's setting is restored afterwards.
CREATE FUNCTION account_halt_row() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.account_id', true);
BEGIN
    PERFORM set_config('app.account_id', NEW.id::text, true);
    INSERT INTO public.halt_state (account_id, halted, level, reason, set_by)
    VALUES (NEW.id, TRUE, 'L2', 'new account: halted until the owner clears it', 'account created');
    PERFORM set_config('app.account_id', coalesce(previous, ''), true);
    RETURN NEW;
END
$$;
REVOKE ALL ON FUNCTION account_halt_row() FROM PUBLIC;
CREATE TRIGGER account_halt_row AFTER INSERT ON accounts
    FOR EACH ROW EXECUTE FUNCTION account_halt_row();

DO $$
DECLARE
    owner_account UUID;
BEGIN
    INSERT INTO accounts (display_name) VALUES ('owner') RETURNING id INTO owner_account;
    UPDATE capital_ledger SET account_id = owner_account WHERE account_id IS NULL;
    UPDATE risk_events SET account_id = owner_account WHERE account_id IS NULL;
END
$$;
ALTER TABLE capital_ledger ALTER COLUMN account_id SET NOT NULL;
ALTER TABLE risk_events ALTER COLUMN account_id SET NOT NULL;

-- Clearing a halt is an allow-list: only the role that owns halt_state may do it. This refuses
-- trading_app, api_app, api_login and any role added later.
CREATE OR REPLACE FUNCTION halt_state_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.halted AND NOT NEW.halted
       AND current_user <> (SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid = TG_RELID)
    THEN
        RAISE EXCEPTION 'only the owner role may clear the halt';
    END IF;
    RETURN NEW;
END
$$;

-- Row-level security ----------------------------------------------------------------------------
-- The policies read transaction settings through these helpers. NULLIF turns an unset or empty
-- setting into NULL, and a comparison with NULL is never true, so a missing setting shows no rows
-- and permits no writes (fail closed). A malformed UUID raises an error, which also fails closed.
CREATE FUNCTION app_account_id() RETURNS uuid LANGUAGE sql STABLE
    AS $$ SELECT NULLIF(current_setting('app.account_id', true), '')::uuid $$;
CREATE FUNCTION app_user_id() RETURNS uuid LANGUAGE sql STABLE
    AS $$ SELECT NULLIF(current_setting('app.user_id', true), '')::uuid $$;
CREATE FUNCTION app_platform_scope() RETURNS boolean LANGUAGE sql STABLE
    AS $$ SELECT coalesce(current_setting('app.scope', true) = 'platform', false) $$;

ALTER TABLE capital_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE capital_ledger FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON capital_ledger
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());

ALTER TABLE risk_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_events FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON risk_events
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());

-- Account rows need app.account_id; platform rows (account_id IS NULL) need app.scope = platform.
-- A transaction may set both, for example to read its account's halt and the platform halt.
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log FORCE ROW LEVEL SECURITY;
CREATE POLICY account_or_platform ON audit_log
    USING (account_id = app_account_id() OR (account_id IS NULL AND app_platform_scope()))
    WITH CHECK (account_id = app_account_id() OR (account_id IS NULL AND app_platform_scope()));

ALTER TABLE halt_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE halt_state FORCE ROW LEVEL SECURITY;
CREATE POLICY account_or_platform ON halt_state
    USING (account_id = app_account_id() OR (account_id IS NULL AND app_platform_scope()))
    WITH CHECK (account_id = app_account_id() OR (account_id IS NULL AND app_platform_scope()));

-- A user lists their own memberships (before choosing an account); an account sees its members.
-- Writes are confined to the account in app.account_id (owner decision, 4 Dec 2026).
ALTER TABLE account_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE account_memberships FORCE ROW LEVEL SECURITY;
CREATE POLICY member_read ON account_memberships FOR SELECT
    USING (user_id = app_user_id() OR account_id = app_account_id());
CREATE POLICY account_insert ON account_memberships FOR INSERT
    WITH CHECK (account_id = app_account_id());
CREATE POLICY account_update ON account_memberships FOR UPDATE
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());
CREATE POLICY account_delete ON account_memberships FOR DELETE
    USING (account_id = app_account_id());

-- Sessions belong to a user, not an account (owner decision, 4 Dec 2026: app.user_id scope).
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions FORCE ROW LEVEL SECURITY;
CREATE POLICY own_sessions ON sessions
    USING (user_id = app_user_id())
    WITH CHECK (user_id = app_user_id());

-- Grants ----------------------------------------------------------------------------------------

GRANT USAGE ON SCHEMA public TO api_app;
GRANT SELECT, INSERT, UPDATE ON users, account_memberships, invitations, totp_secrets,
    webauthn_credentials, sessions, login_attempts TO api_app;
GRANT SELECT, INSERT ON audit_log TO api_app;
GRANT SELECT ON accounts, halt_state, alembic_version, candles TO api_app;
"""

# Restores the 0001 shape exactly. halt_state is rebuilt (not altered) so its column order,
# constraint names, trigger and grants are those of 0001; only the platform row is kept.
DOWNGRADE = """
DROP POLICY IF EXISTS own_sessions ON sessions;
DROP POLICY IF EXISTS member_read ON account_memberships;
DROP POLICY IF EXISTS account_insert ON account_memberships;
DROP POLICY IF EXISTS account_update ON account_memberships;
DROP POLICY IF EXISTS account_delete ON account_memberships;

DROP POLICY IF EXISTS account_isolation ON capital_ledger;
ALTER TABLE capital_ledger NO FORCE ROW LEVEL SECURITY;
ALTER TABLE capital_ledger DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS account_isolation ON risk_events;
ALTER TABLE risk_events NO FORCE ROW LEVEL SECURITY;
ALTER TABLE risk_events DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS account_or_platform ON audit_log;
ALTER TABLE audit_log NO FORCE ROW LEVEL SECURITY;
ALTER TABLE audit_log DISABLE ROW LEVEL SECURITY;

ALTER TABLE capital_ledger DROP COLUMN account_id;
ALTER TABLE risk_events DROP COLUMN account_id;
ALTER TABLE audit_log DROP COLUMN account_id, DROP COLUMN actor_user_id;

ALTER TABLE halt_state RENAME TO halt_state_0002;
-- Free the 0001 constraint name so the rebuilt table gets it back unchanged.
ALTER TABLE halt_state_0002 DROP CONSTRAINT halt_state_level_check;
CREATE TABLE halt_state (
    id       SMALLINT    PRIMARY KEY CHECK (id = 1),
    halted   BOOLEAN     NOT NULL,
    level    TEXT        CHECK (level IN ('L1', 'L2', 'L3')),
    reason   TEXT,
    set_by   TEXT        NOT NULL,
    set_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO halt_state (id, halted, level, reason, set_by, set_at)
    SELECT 1, halted, level, reason, set_by, set_at FROM halt_state_0002 WHERE account_id IS NULL;
DROP TABLE halt_state_0002;

CREATE OR REPLACE FUNCTION halt_state_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.halted AND NOT NEW.halted AND current_user = 'trading_app' THEN
        RAISE EXCEPTION 'only the owner role may clear the halt';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER halt_state_guard BEFORE UPDATE ON halt_state
    FOR EACH ROW EXECUTE FUNCTION halt_state_guard();
GRANT SELECT ON halt_state TO trading_app;
GRANT UPDATE (halted, level, reason, set_by, set_at) ON halt_state TO trading_app;

DROP TABLE login_attempts;
DROP TABLE sessions;
DROP TABLE webauthn_credentials;
DROP TABLE totp_secrets;
DROP TABLE invitations;
DROP TABLE account_memberships;
DROP TABLE users;
DROP TRIGGER account_halt_row ON accounts;
DROP FUNCTION account_halt_row();
DROP TABLE accounts;
DROP FUNCTION app_account_id();
DROP FUNCTION app_user_id();
DROP FUNCTION app_platform_scope();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'api_app') THEN
        REVOKE ALL ON ALL TABLES IN SCHEMA public FROM api_app;
        REVOKE USAGE ON SCHEMA public FROM api_app;
        DROP ROLE api_app;
    END IF;
END
$$;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
