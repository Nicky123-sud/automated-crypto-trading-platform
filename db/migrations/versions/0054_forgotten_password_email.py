"""A forgotten password: the person asks for a link and gets it by email (S6-18, #499).

``password_resets`` stays the one place for an open password link. A link that was sent by email has
no maker (``created_by`` is NULL) and is good for 30 minutes; one made by the platform owner (0032)
stays good for 24 hours.

- ``auth_email_password_reset(email_hash, token_hash)``: ``api_app``. Makes the link for an active
  user who is not a platform owner, within the limits. It never replaces a link that the platform
  owner made, of either kind, and a second request within 5 minutes leaves the first link as it is.
- ``login_link_uses.emailed_at``: when links were made for this user by email, at most the last 24
  hours. The limits (5 a day for each user, 200 a day in all) are counted from it.
- ``mail_state``: one row, whether the last email could be sent. ``mail_finished(ok)`` (``api_app``)
  writes it, ``monitor_mail()`` (``risk_app``) reads it, and the alert kind ``email_failed`` tells
  the platform owner. No address, user or text is stored.

No address and no token is stored here: the token only as its HMAC, as before.

Rollback: the downgrade ends the open links that were sent by email, removes the alerts of the new
kind, and drops the column, the table and the functions.

Revision ID: 0054
Revises: 0051
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "0054"
down_revision = "0051"
branch_labels = None
depends_on = None

UPGRADE = r"""
ALTER TABLE password_resets ALTER COLUMN created_by DROP NOT NULL;
COMMENT ON COLUMN password_resets.created_by IS
    'The platform owner who made the link; NULL: the person asked for it by email (S6-18)';

ALTER TABLE login_link_uses ADD COLUMN emailed_at TIMESTAMPTZ[] NOT NULL DEFAULT '{}';
COMMENT ON COLUMN login_link_uses.emailed_at IS
    'S6-18: when a password link was made for an email to this user, the last 24 hours only';

CREATE TABLE mail_state (
    id          SMALLINT    PRIMARY KEY CHECK (id = 1),
    finished_at TIMESTAMPTZ NOT NULL,
    ok          BOOLEAN     NOT NULL
);
COMMENT ON TABLE mail_state IS 'S6-18: whether the last email could be sent; no address, no user';

-- result: ok | unknown | platform_owner | erased | disabled | too_soon | owner_link | recent
--         | user_limit | total_limit. user_id is NULL only for unknown.
CREATE FUNCTION auth_email_password_reset(email_hash text, token_hash text)
    RETURNS TABLE (result text, user_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    found_user public.users%ROWTYPE;
    day_ago TIMESTAMPTZ := now() - interval '24 hours';
    mine TIMESTAMPTZ[];
    outcome TEXT;
    previous TEXT := current_setting('app.scope', true);
BEGIN
    -- Locked like the platform owner's link, so of the two only one is made at a time.
    SELECT * INTO found_user FROM public.users u
     WHERE u.email_hash = auth_email_password_reset.email_hash FOR UPDATE;
    outcome := CASE
        WHEN NOT FOUND THEN 'unknown'
        WHEN found_user.platform_role = 'owner' THEN 'platform_owner'
        WHEN found_user.erased_at IS NOT NULL THEN 'erased'
        WHEN found_user.disabled_at IS NOT NULL THEN 'disabled'
        WHEN public.login_link_too_soon(found_user.id, 'authenticator') THEN 'too_soon'
    END;
    IF outcome IS NOT NULL THEN
        RETURN QUERY SELECT outcome, found_user.id;
        RETURN;
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('auth_email_password_reset', 0));
    PERFORM set_config('app.scope', 'platform', true);
    UPDATE public.login_link_uses l
       SET emailed_at = ARRAY(SELECT t FROM unnest(l.emailed_at) t WHERE t > day_ago ORDER BY t)
     WHERE l.emailed_at[1] <= day_ago;
    SELECT l.emailed_at INTO mine FROM public.login_link_uses l WHERE l.user_id = found_user.id;
    mine := coalesce(mine, '{}');
    outcome := CASE
        WHEN EXISTS (SELECT FROM public.password_resets r WHERE r.user_id = found_user.id
                        AND r.created_by IS NOT NULL AND r.expires_at > now())
          OR EXISTS (SELECT FROM public.authenticator_resets a WHERE a.user_id = found_user.id
                        AND a.expires_at > now()) THEN 'owner_link'
        WHEN mine[cardinality(mine)] > now() - interval '5 minutes' THEN 'recent'
        WHEN cardinality(mine) >= 5 THEN 'user_limit'
        WHEN (SELECT coalesce(sum(cardinality(l.emailed_at)), 0)
                FROM public.login_link_uses l) >= 200 THEN 'total_limit'
        ELSE 'ok'
    END;
    IF outcome = 'ok' THEN
        INSERT INTO public.password_resets AS r (user_id, token_hash, created_by, expires_at)
        VALUES (found_user.id, auth_email_password_reset.token_hash, NULL,
                now() + interval '30 minutes')
        ON CONFLICT ON CONSTRAINT password_resets_pkey DO UPDATE
           SET token_hash = excluded.token_hash, created_by = NULL,
               created_at = now(), expires_at = excluded.expires_at, failed_codes = 0;
        INSERT INTO public.login_link_uses AS l (user_id, emailed_at)
        VALUES (found_user.id, ARRAY[now()])
        ON CONFLICT ON CONSTRAINT login_link_uses_pkey DO UPDATE
           SET emailed_at = l.emailed_at || now();
    END IF;
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
    RETURN QUERY SELECT outcome, found_user.id;
END
$$;

CREATE FUNCTION mail_finished(ok boolean) RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    INSERT INTO public.mail_state AS m (id, finished_at, ok)
    VALUES (1, clock_timestamp(), mail_finished.ok)
    ON CONFLICT (id) DO UPDATE SET finished_at = excluded.finished_at, ok = excluded.ok
$$;

CREATE FUNCTION monitor_mail() RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT m.ok FROM public.mail_state m
$$;

REVOKE ALL ON mail_state FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_email_password_reset(text, text), mail_finished(boolean),
    monitor_mail() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_email_password_reset(text, text), mail_finished(boolean) TO api_app;
GRANT EXECUTE ON FUNCTION monitor_mail() TO risk_app;

ALTER TABLE alerts DROP CONSTRAINT alerts_kind_check;
ALTER TABLE alerts ADD CONSTRAINT alerts_kind_check CHECK (kind IN (
    'bot_silent', 'balance_unknown', 'stop_missing', 'halted', 'prices_stale', 'backup_failed',
    'disk_low', 'memory_low', 'exchange_rules_changed', 'email_failed'));
"""

DOWNGRADE = r"""
ALTER TABLE alerts NO FORCE ROW LEVEL SECURITY;
DELETE FROM alerts WHERE kind = 'email_failed';
ALTER TABLE alerts FORCE ROW LEVEL SECURITY;
ALTER TABLE alerts DROP CONSTRAINT alerts_kind_check;
ALTER TABLE alerts ADD CONSTRAINT alerts_kind_check CHECK (kind IN (
    'bot_silent', 'balance_unknown', 'stop_missing', 'halted', 'prices_stale', 'backup_failed',
    'disk_low', 'memory_low', 'exchange_rules_changed'));

DROP FUNCTION monitor_mail();
DROP FUNCTION mail_finished(boolean);
DROP FUNCTION auth_email_password_reset(text, text);
DROP TABLE mail_state;
ALTER TABLE login_link_uses DROP COLUMN emailed_at;

ALTER TABLE password_resets NO FORCE ROW LEVEL SECURITY;
DELETE FROM password_resets WHERE created_by IS NULL;
ALTER TABLE password_resets FORCE ROW LEVEL SECURITY;
COMMENT ON COLUMN password_resets.created_by IS NULL;
ALTER TABLE password_resets ALTER COLUMN created_by SET NOT NULL;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
