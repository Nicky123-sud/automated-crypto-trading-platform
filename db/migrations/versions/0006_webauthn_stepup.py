"""WebAuthn keys and step-up challenges (S2-05, FR-01, decision A39).

- ``webauthn_credentials`` (0002, empty everywhere: no grant allowed inserts since 0003) gains the
  metadata for several keys per user: ``label``, ``aaguid``, ``transports``, backup flags,
  ``last_used_at`` and revocation (``revoked_at``, ``revoked_reason``). Rows are never deleted.
  A label is unique among a user's active keys. Only the public key is stored: the private key
  never leaves the authenticator.
- ``webauthn_challenges`` (new): one row per registration or step-up challenge, bound to the user,
  the session (token hash), the account (NULL for actions without one), the purpose, the action and
  the server-computed payload hash. 32 random bytes, at most 120 seconds, single use (``used_at``).
- Both tables ENABLE and FORCE row-level security: a transaction sees only the rows of the user in
  ``app.user_id``.
- ``api_app`` may read, insert (never the revocation columns) and update only ``sign_count``,
  ``last_used_at``, ``backup_state`` and the revocation columns of credentials; read, insert and set
  ``used_at`` on challenges. No DELETE; no UPDATE of ``public_key``, ``credential_id`` or
  ``user_id``. ``trading_app`` gets nothing.

The upgrade aborts, changing nothing, if ``webauthn_credentials`` has rows. The downgrade drops the
challenges table, the policies and the new columns (registered-key metadata is lost) and restores
the 0003 grants exactly (``api_app``: SELECT only). Migrations 0001 to 0005 are unchanged.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-07
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

UPGRADE = """
LOCK TABLE webauthn_credentials IN ACCESS EXCLUSIVE MODE;
DO $$
DECLARE
    existing BIGINT;
BEGIN
    SELECT count(*) INTO existing FROM public.webauthn_credentials;
    IF existing > 0 THEN
        RAISE EXCEPTION
            'webauthn_credentials has % row(s); this migration expects none', existing;
    END IF;
END
$$;

ALTER TABLE webauthn_credentials
    ADD COLUMN label           TEXT        NOT NULL CHECK (char_length(label) BETWEEN 1 AND 40),
    ADD COLUMN aaguid          UUID,
    ADD COLUMN transports      TEXT[]      NOT NULL DEFAULT '{}',
    ADD COLUMN backup_eligible BOOLEAN     NOT NULL,
    ADD COLUMN backup_state    BOOLEAN     NOT NULL,
    ADD COLUMN last_used_at    TIMESTAMPTZ,
    ADD COLUMN revoked_at      TIMESTAMPTZ,
    ADD COLUMN revoked_reason  TEXT CHECK (revoked_reason IN ('user', 'recovery')),
    ADD CONSTRAINT webauthn_credentials_revocation_check
        CHECK ((revoked_at IS NULL) = (revoked_reason IS NULL)),
    ADD CONSTRAINT webauthn_credentials_id_length_check
        CHECK (octet_length(credential_id) BETWEEN 16 AND 1023);
CREATE UNIQUE INDEX webauthn_credentials_active_label
    ON webauthn_credentials (user_id, label) WHERE revoked_at IS NULL;

CREATE TABLE webauthn_challenges (
    id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID        NOT NULL REFERENCES users (id),
    session_id_hash TEXT        NOT NULL CHECK (session_id_hash ~ '^[0-9a-f]{64}$'),
    account_id      UUID        REFERENCES accounts (id),
    purpose         TEXT        NOT NULL CHECK (purpose IN ('register', 'assert')),
    action          TEXT        NOT NULL CHECK (char_length(action) BETWEEN 1 AND 64),
    payload_hash    BYTEA       NOT NULL CHECK (octet_length(payload_hash) = 32),
    challenge       BYTEA       NOT NULL CHECK (octet_length(challenge) = 32),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL,
    used_at         TIMESTAMPTZ,
    CHECK (expires_at > created_at AND expires_at <= created_at + interval '120 seconds')
);
CREATE INDEX webauthn_challenges_user_open ON webauthn_challenges (user_id, expires_at)
    WHERE used_at IS NULL;

-- Row-level security: the user in app.user_id only (an unset setting shows nothing) -------------
ALTER TABLE webauthn_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE webauthn_credentials FORCE ROW LEVEL SECURITY;
CREATE POLICY own_credentials ON webauthn_credentials
    USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
ALTER TABLE webauthn_challenges ENABLE ROW LEVEL SECURITY;
ALTER TABLE webauthn_challenges FORCE ROW LEVEL SECURITY;
CREATE POLICY own_challenges ON webauthn_challenges
    USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);

-- Grants: least privilege for api_app; nothing for trading_app ----------------------------------
REVOKE ALL ON webauthn_credentials FROM api_app;
GRANT SELECT ON webauthn_credentials TO api_app;
GRANT INSERT (credential_id, user_id, public_key, sign_count, label, aaguid, transports,
              backup_eligible, backup_state) ON webauthn_credentials TO api_app;
GRANT UPDATE (sign_count, last_used_at, backup_state, revoked_at, revoked_reason)
    ON webauthn_credentials TO api_app;
REVOKE ALL ON webauthn_challenges FROM PUBLIC;
GRANT SELECT, INSERT ON webauthn_challenges TO api_app;
GRANT UPDATE (used_at) ON webauthn_challenges TO api_app;
"""

DOWNGRADE = """
DROP TABLE webauthn_challenges;
DROP POLICY own_credentials ON webauthn_credentials;
ALTER TABLE webauthn_credentials NO FORCE ROW LEVEL SECURITY;
ALTER TABLE webauthn_credentials DISABLE ROW LEVEL SECURITY;
REVOKE ALL ON webauthn_credentials FROM api_app;
GRANT SELECT ON webauthn_credentials TO api_app;
DROP INDEX webauthn_credentials_active_label;
ALTER TABLE webauthn_credentials
    DROP CONSTRAINT webauthn_credentials_id_length_check,
    DROP CONSTRAINT webauthn_credentials_revocation_check,
    DROP COLUMN revoked_reason,
    DROP COLUMN revoked_at,
    DROP COLUMN last_used_at,
    DROP COLUMN backup_state,
    DROP COLUMN backup_eligible,
    DROP COLUMN transports,
    DROP COLUMN aaguid,
    DROP COLUMN label;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
