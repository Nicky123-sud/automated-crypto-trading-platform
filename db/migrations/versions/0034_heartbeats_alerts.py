"""The practice bot's sign of life, and alerts that stay until someone has seen them (S6-16, #334).

- ``bot_heartbeats``: when each practice account's bot was last heard. Its trading loop says so
  every 15 seconds; an account whose bot was never heard has no row and is not watched.
- ``monitor_rounds``: when the risk service last finished checking **every** watched account. An old
  value means nobody is watching, which is never shown as "no alerts".
- ``alerts``: what is wrong with one account, as fixed words. At most one alert of a kind is live
  (still true, or not acknowledged yet). When it comes back it is the same row, open again; when it
  gets worse, an earlier acknowledgement no longer counts. No text, amount or address is stored.

Functions (SQLSTATE 42501 for another account than the session's):

- ``bot_heartbeat_record(account)``, ``monitor_accounts()``, ``monitor_round_done()``,
  ``alert_raise(account, kind, severity, detail)`` and ``alert_resolve(account, kind)``:
  ``risk_app``. ``monitor_accounts`` is the one read across accounts: it returns ids and times of
  practice bots to the risk service only;
- ``alert_acknowledge(actor, account, alert)``: ``api_app``, for the session's own user and account,
  with an ``audit_log`` row. It changes nothing but who has seen the alert;
- ``monitor_last_round()``: ``api_app``.

Nothing here sets or clears a halt.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE bot_heartbeats (
    account_id UUID        PRIMARY KEY REFERENCES accounts (id),
    heard_at   TIMESTAMPTZ NOT NULL
);
ALTER TABLE bot_heartbeats ENABLE ROW LEVEL SECURITY;
ALTER TABLE bot_heartbeats FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON bot_heartbeats
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

CREATE TABLE monitor_rounds (
    id          SMALLINT    PRIMARY KEY CHECK (id = 1),
    finished_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE alerts (
    id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id      UUID        NOT NULL REFERENCES accounts (id),
    kind            TEXT        NOT NULL
                    CHECK (kind IN ('bot_silent', 'balance_unknown', 'stop_missing', 'halted')),
    severity        TEXT        NOT NULL CHECK (severity IN ('warning', 'critical')),
    detail          TEXT        CHECK (detail ~ '^[a-z][a-z0-9_]{0,63}$'),
    opened_at       TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    seen_at         TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    times           INTEGER     NOT NULL DEFAULT 1 CHECK (times > 0),
    resolved_at     TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by UUID        REFERENCES users (id),
    CHECK (acknowledged_by IS NULL OR acknowledged_at IS NOT NULL)
);
CREATE UNIQUE INDEX alerts_one_live ON alerts (account_id, kind)
    WHERE resolved_at IS NULL OR acknowledged_at IS NULL;
CREATE INDEX alerts_newest ON alerts (account_id, opened_at DESC, id DESC);
COMMENT ON TABLE alerts IS 'S6-16: what is wrong with an account, in fixed words, until seen';
ALTER TABLE alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE alerts FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON alerts
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

CREATE FUNCTION bot_heartbeat_record(account uuid) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.practice_require(bot_heartbeat_record.account);
    INSERT INTO public.bot_heartbeats AS b (account_id, heard_at)
    VALUES (bot_heartbeat_record.account, clock_timestamp())
    ON CONFLICT (account_id) DO UPDATE SET heard_at = excluded.heard_at;
END
$$;

CREATE FUNCTION monitor_accounts() RETURNS TABLE (account_id uuid, heard_at timestamptz)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT b.account_id, b.heard_at FROM public.bot_heartbeats b
      JOIN public.accounts a ON a.id = b.account_id AND a.status = 'active'
     ORDER BY b.account_id
$$;

CREATE FUNCTION monitor_round_done() RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    INSERT INTO public.monitor_rounds (id, finished_at) VALUES (1, clock_timestamp())
    ON CONFLICT (id) DO UPDATE SET finished_at = excluded.finished_at
$$;

CREATE FUNCTION monitor_last_round() RETURNS timestamptz
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT max(finished_at) FROM public.monitor_rounds
$$;

CREATE FUNCTION alert_raise(account uuid, kind text, severity text, detail text) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    live public.alerts%ROWTYPE;
    worse BOOLEAN;
BEGIN
    PERFORM public.practice_require(alert_raise.account);
    SELECT * INTO live FROM public.alerts a
     WHERE a.account_id = alert_raise.account AND a.kind = alert_raise.kind
       AND (a.resolved_at IS NULL OR a.acknowledged_at IS NULL) FOR UPDATE;
    IF NOT FOUND THEN
        INSERT INTO public.alerts (account_id, kind, severity, detail)
        VALUES (alert_raise.account, alert_raise.kind, alert_raise.severity, alert_raise.detail);
        RETURN 'opened';
    END IF;
    worse := live.severity = 'warning' AND alert_raise.severity = 'critical';
    UPDATE public.alerts a
       SET severity = CASE WHEN worse THEN 'critical' ELSE a.severity END,
           detail = alert_raise.detail,
           seen_at = clock_timestamp(),
           times = a.times + (a.resolved_at IS NOT NULL)::integer,
           resolved_at = NULL,
           acknowledged_at = CASE WHEN worse THEN NULL ELSE a.acknowledged_at END,
           acknowledged_by = CASE WHEN worse THEN NULL ELSE a.acknowledged_by END
     WHERE a.id = live.id;
    RETURN CASE WHEN worse OR live.resolved_at IS NOT NULL THEN 'opened' ELSE 'open' END;
END
$$;

CREATE FUNCTION alert_resolve(account uuid, kind text) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.practice_require(alert_resolve.account);
    UPDATE public.alerts a SET resolved_at = clock_timestamp()
     WHERE a.account_id = alert_resolve.account AND a.kind = alert_resolve.kind
       AND a.resolved_at IS NULL;
    RETURN FOUND;
END
$$;

CREATE FUNCTION alert_acknowledge(actor uuid, account uuid, alert uuid) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    found_kind TEXT;
    seen TIMESTAMPTZ;
BEGIN
    IF alert_acknowledge.actor IS NULL
       OR alert_acknowledge.actor IS DISTINCT FROM public.app_user_id()
       OR alert_acknowledge.account IS NULL
       OR alert_acknowledge.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'actor and account must be the session user and account';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.account_memberships m JOIN public.users u ON u.id = m.user_id
         WHERE m.account_id = alert_acknowledge.account AND m.user_id = alert_acknowledge.actor
           AND m.role = 'account_owner' AND u.disabled_at IS NULL
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'account owner only';
    END IF;
    SELECT a.kind, a.acknowledged_at INTO found_kind, seen FROM public.alerts a
     WHERE a.id = alert_acknowledge.alert AND a.account_id = alert_acknowledge.account FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'not_found';
    END IF;
    IF seen IS NOT NULL THEN
        RETURN 'unchanged';
    END IF;
    UPDATE public.alerts a
       SET acknowledged_at = clock_timestamp(), acknowledged_by = alert_acknowledge.actor
     WHERE a.id = alert_acknowledge.alert;
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (alert_acknowledge.account, 'account owner', 'alert.acknowledge',
            alert_acknowledge.actor, jsonb_build_object('kind', found_kind));
    RETURN 'acknowledged';
END
$$;

REVOKE ALL ON bot_heartbeats, monitor_rounds, alerts FROM PUBLIC;
REVOKE ALL ON FUNCTION bot_heartbeat_record(uuid), monitor_accounts(), monitor_round_done(),
    monitor_last_round(), alert_raise(uuid, text, text, text), alert_resolve(uuid, text),
    alert_acknowledge(uuid, uuid, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION bot_heartbeat_record(uuid), monitor_accounts(), monitor_round_done(),
    alert_raise(uuid, text, text, text), alert_resolve(uuid, text) TO risk_app;
GRANT EXECUTE ON FUNCTION monitor_last_round(), alert_acknowledge(uuid, uuid, uuid) TO api_app;
GRANT SELECT (id, account_id, kind, severity, detail, opened_at, seen_at, times, resolved_at,
              acknowledged_at) ON alerts TO api_app;
"""

DOWNGRADE = r"""
DROP FUNCTION alert_acknowledge(uuid, uuid, uuid);
DROP FUNCTION alert_resolve(uuid, text);
DROP FUNCTION alert_raise(uuid, text, text, text);
DROP FUNCTION monitor_last_round();
DROP FUNCTION monitor_round_done();
DROP FUNCTION monitor_accounts();
DROP FUNCTION bot_heartbeat_record(uuid);
DROP TABLE alerts;
DROP TABLE monitor_rounds;
DROP TABLE bot_heartbeats;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
