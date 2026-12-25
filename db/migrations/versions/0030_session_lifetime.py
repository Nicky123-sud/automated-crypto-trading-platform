"""Session lifetime and session listing (TD-32, #255; A67).

- ``sessions.expires_at`` is at most 12 hours after ``created_at``, for every kind of session. A
  live account-view session with the old 7-day limit is shortened to its first 12 hours, so one
  that is already older ends now.
- ``sessions.last_seen_at``: when the user last did something. ``api_app`` may write it, but a
  trigger always stores the database's own time, on insert too, so no caller can place it in the
  future and outlive the idle limit. A new session's ``created_at`` cannot be in the future either:
  the 12 hours are counted from it. The idle limit itself (at most 30 minutes) is checked at every
  session lookup.
- ``sessions.public_id``: names a session in the user's own list. The token's hash never leaves
  the database.
- ``sessions.agent``: browser and system as two words from a fixed list, never the raw header.

Row-level security is unchanged: a user sees and ends their own sessions only.

Revision ID: 0030
Revises: 0029 (TD-42, TD-45)
Create Date: 2026-12-25
"""

from __future__ import annotations

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

UPGRADE = r"""
-- FORCE would hide every row from this statement when the owner is not a superuser.
ALTER TABLE sessions NO FORCE ROW LEVEL SECURITY;
UPDATE sessions SET expires_at = created_at + interval '12 hours'
    WHERE expires_at > created_at + interval '12 hours';
ALTER TABLE sessions FORCE ROW LEVEL SECURITY;

ALTER TABLE sessions
    ADD COLUMN last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN public_id    UUID        NOT NULL DEFAULT gen_random_uuid(),
    ADD COLUMN agent        TEXT,
    ADD CONSTRAINT sessions_public_id_key UNIQUE (public_id),
    ADD CONSTRAINT sessions_at_most_12_hours
        CHECK (expires_at <= created_at + interval '12 hours'),
    ADD CONSTRAINT sessions_agent_check CHECK (agent ~
        '^(chrome|edge|firefox|safari|other) (windows|macos|linux|android|ios|other)$');

CREATE FUNCTION session_seen_now() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    NEW.last_seen_at := now();
    IF TG_OP = 'INSERT' THEN
        NEW.created_at := least(NEW.created_at, now());
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER session_seen_now BEFORE INSERT OR UPDATE OF last_seen_at ON sessions
    FOR EACH ROW EXECUTE FUNCTION session_seen_now();

GRANT UPDATE (last_seen_at) ON sessions TO api_app;

-- One change of a user's sign-in at a time. Whoever replaces a session or a password takes this
-- lock first, so a session made at the same moment is always seen by whatever ends them all. True
-- while the user may sign in and, if a hash is given, while it is still the stored one.
CREATE FUNCTION auth_lock_user(user_id uuid, password_hash text DEFAULT NULL) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM 1 FROM public.users u
     WHERE u.id = auth_lock_user.user_id
       AND u.disabled_at IS NULL
       AND u.erased_at IS NULL
       AND (auth_lock_user.password_hash IS NULL
            OR u.password_hash = auth_lock_user.password_hash)
       FOR NO KEY UPDATE;
    RETURN FOUND;
END
$$;
REVOKE ALL ON FUNCTION auth_lock_user(uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_lock_user(uuid, text) TO api_app;
"""

# The shortened expiry times are not put back: a session only ever ends earlier.
DOWNGRADE = r"""
DROP FUNCTION auth_lock_user(uuid, text);
REVOKE UPDATE (last_seen_at) ON sessions FROM api_app;
DROP TRIGGER session_seen_now ON sessions;
DROP FUNCTION session_seen_now();
ALTER TABLE sessions
    DROP CONSTRAINT sessions_agent_check,
    DROP CONSTRAINT sessions_at_most_12_hours,
    DROP CONSTRAINT sessions_public_id_key,
    DROP COLUMN agent,
    DROP COLUMN public_id,
    DROP COLUMN last_seen_at;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
