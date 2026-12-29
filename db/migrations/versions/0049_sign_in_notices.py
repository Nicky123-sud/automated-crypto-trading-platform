"""A person sees when their own sign-in details changed (TD-31 Part C, #254, A82).

The events are in ``audit_log`` already, as platform rows with the person's id, where only the
platform owner can read them. ``api_app`` gets two functions, both for the signed-in user of the
request (``app_user_id()``) and nobody else:

- ``auth_own_notices()``: a fixed list of kinds and their time, of the last 90 days, the newest 50
  first. No address, key name, code, reason or other person. At most 10 of them say that a used
  code was presented, so that many of those cannot push the others out of the list. An erased or
  disabled user gets none.
- ``auth_own_notices_seen(newest)``: remembers that the person has seen everything up to the notice
  with that time. It only moves forward. It removes nothing: whoever takes over a login cannot make
  a notice disappear.

``sign_in_notices_seen`` holds one row per user: the place in the audit chain up to which the
notices were seen. ``chain_seq`` is given out under a lock that is held until the commit, so a
notice that was written while the person looked at the list always comes later and stays unseen; a
time could not tell that. Forced row-level security, and no right for any service: only the second
function writes it.

Rollback: the downgrade drops the functions, the table and the index. No event is lost.

Revision ID: 0049
Revises: 0048 (TD-31 Part B)
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE sign_in_notices_seen (
    user_id   UUID        PRIMARY KEY REFERENCES users (id),
    chain_seq BIGINT      NOT NULL,
    seen_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE sign_in_notices_seen ENABLE ROW LEVEL SECURITY;
ALTER TABLE sign_in_notices_seen FORCE ROW LEVEL SECURITY;
CREATE POLICY own_notices_seen ON sign_in_notices_seen
    USING (user_id = app_user_id())
    WITH CHECK (user_id = app_user_id());

CREATE INDEX audit_log_sign_in_notices ON audit_log (actor_user_id, chain_seq DESC)
    WHERE account_id IS NULL AND action IN (
        'auth.password.changed', 'auth.password.reset', 'auth.webauthn.registered',
        'auth.webauthn.revoked', 'auth.webauthn.recovery_reset',
        'auth.webauthn.sign_count_regression', 'auth.totp.failure',
        'auth.password.change_failed', 'auth.password.reset_refused');

-- Internal: the notices with their place in the chain, for the two functions below.
CREATE FUNCTION sign_in_notices()
    RETURNS TABLE (chain_seq bigint, kind text, occurred_at timestamptz)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM set_config('app.scope', 'platform', true);
    RETURN QUERY
    WITH found AS (
        SELECT a.chain_seq, a.occurred_at,
               CASE a.action
                   WHEN 'auth.password.changed' THEN 'password_changed'
                   WHEN 'auth.password.reset' THEN 'password_reset'
                   WHEN 'auth.webauthn.registered' THEN 'key_added'
                   WHEN 'auth.webauthn.revoked' THEN 'key_removed'
                   WHEN 'auth.webauthn.recovery_reset' THEN 'keys_reset'
                   WHEN 'auth.webauthn.sign_count_regression' THEN 'key_copied'
                   ELSE 'code_reused'
               END AS kind
          FROM public.audit_log a
          JOIN public.users u ON u.id = a.actor_user_id
         WHERE a.actor_user_id = public.app_user_id()
           AND u.erased_at IS NULL AND u.disabled_at IS NULL
           AND a.account_id IS NULL
           AND a.occurred_at > now() - interval '90 days'
           AND (a.action IN (
                    'auth.password.changed', 'auth.password.reset', 'auth.webauthn.registered',
                    'auth.webauthn.revoked', 'auth.webauthn.recovery_reset',
                    'auth.webauthn.sign_count_regression')
                OR (a.action IN ('auth.totp.failure', 'auth.password.change_failed',
                                 'auth.password.reset_refused')
                    AND a.details -> 'code_reused' = 'true'::jsonb))
    ), numbered AS (
        SELECT f.*, row_number() OVER (PARTITION BY f.kind ORDER BY f.chain_seq DESC) AS nth
          FROM found f
    )
    SELECT n.chain_seq, n.kind, n.occurred_at
      FROM numbered n
     WHERE n.kind <> 'code_reused' OR n.nth <= 10
     ORDER BY n.chain_seq DESC
     LIMIT 50;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
END
$$;

CREATE FUNCTION auth_own_notices()
    RETURNS TABLE (kind text, occurred_at timestamptz, seen boolean)
    LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT n.kind, n.occurred_at,
           n.chain_seq <= coalesce((SELECT s.chain_seq FROM public.sign_in_notices_seen s
                                     WHERE s.user_id = public.app_user_id()), 0)
      FROM public.sign_in_notices() n
     ORDER BY n.chain_seq DESC
$$;

-- False when the person has no notice with that time: then nothing changed.
CREATE FUNCTION auth_own_notices_seen(newest timestamptz)
    RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    place BIGINT;
BEGIN
    SELECT max(n.chain_seq) INTO place
      FROM public.sign_in_notices() n
     WHERE n.occurred_at = auth_own_notices_seen.newest;
    IF place IS NULL THEN
        RETURN false;
    END IF;
    INSERT INTO public.sign_in_notices_seen AS s (user_id, chain_seq)
    VALUES (public.app_user_id(), place)
    ON CONFLICT (user_id) DO UPDATE
        SET chain_seq = EXCLUDED.chain_seq, seen_at = now()
        WHERE s.chain_seq < EXCLUDED.chain_seq;
    RETURN true;
END
$$;

REVOKE ALL ON FUNCTION sign_in_notices() FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_own_notices() FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_own_notices_seen(timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_own_notices() TO api_app;
GRANT EXECUTE ON FUNCTION auth_own_notices_seen(timestamptz) TO api_app;
"""

DOWNGRADE = r"""
DROP FUNCTION auth_own_notices_seen(timestamptz);
DROP FUNCTION auth_own_notices();
DROP FUNCTION sign_in_notices();
DROP INDEX audit_log_sign_in_notices;
DROP TABLE sign_in_notices_seen;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
