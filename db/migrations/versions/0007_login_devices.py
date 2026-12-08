"""Login devices and per-device attempts: no unauthenticated lockout (TD-03, owner 8 Dec 2026).

The S2-03 email-wide lockout let anyone who knew an email lock that person out. Throttling now
works per (email HMAC, client-address HMAC) pair, per address across emails, and, for clients
without a device cookie only, per email with a short cap (``tradeapi.auth.throttle``). This
migration adds what that needs:

- ``login_devices``: one row per device cookie, set after a full login (password and TOTP). Only
  the HMAC of the opaque cookie value is stored, with the user id and an expiry of at most 30
  days. Forced row-level security on ``app.user_id``. ``api_app`` may insert (never set
  ``revoked_at``) and has no SELECT: the pre-login check is ``auth_device_valid`` below.
  ``api_app`` already inserts ``login_attempts`` (table grant since 0002), new column included.
- ``login_attempts.device_hash``: the device-cookie HMAC of an attempt made with a valid device
  cookie (NULL otherwise), so a device holder's failures are counted on their own and other
  people's failures from the same address never reach them.
- ``auth_device_valid(token_hash, user_id)``: true only for an unrevoked, unexpired device of
  that user (``SECURITY DEFINER``, fixed ``search_path``, ``EXECUTE`` for ``api_app`` only).

Revocation: the owner bootstrap reset revokes a user's devices with their sessions; disabling a
user (S2-13a) must do the same. Migrations 0001 to 0006 are unchanged; the downgrade drops the
function, the table and the column (device history is lost), the 0006 shape exactly.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-08
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE TABLE login_devices (
    token_hash TEXT        PRIMARY KEY CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    user_id    UUID        NOT NULL REFERENCES users (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    CHECK (expires_at > created_at AND expires_at <= created_at + interval '30 days')
);
CREATE INDEX login_devices_user ON login_devices (user_id);
COMMENT ON TABLE login_devices IS
    'TD-03: device cookies (HMAC only), set after a full login';

ALTER TABLE login_devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE login_devices FORCE ROW LEVEL SECURITY;
CREATE POLICY own_devices ON login_devices
    USING (user_id = app_user_id())
    WITH CHECK (user_id = app_user_id());

ALTER TABLE login_attempts ADD COLUMN device_hash TEXT
    CHECK (device_hash IS NULL OR device_hash ~ '^[0-9a-f]{64}$');
CREATE INDEX login_attempts_device_at ON login_attempts (device_hash, at)
    WHERE device_hash IS NOT NULL;

CREATE FUNCTION auth_device_valid(token_hash text, user_id uuid) RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.login_devices d
         WHERE d.token_hash = auth_device_valid.token_hash
           AND d.user_id = auth_device_valid.user_id
           AND d.revoked_at IS NULL
           AND d.expires_at > now()
    )
$$;

REVOKE ALL ON login_devices FROM PUBLIC;
GRANT INSERT (token_hash, user_id, expires_at) ON login_devices TO api_app;
REVOKE ALL ON FUNCTION auth_device_valid(text, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_device_valid(text, uuid) TO api_app;
"""

DOWNGRADE = """
DROP FUNCTION auth_device_valid(text, uuid);
DROP INDEX login_attempts_device_at;
ALTER TABLE login_attempts DROP COLUMN device_hash;
DROP TABLE login_devices;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
