"""Alerts told again until someone has seen them, and four more kinds (S6-16 Part B, #334).

- ``alerts``: ``notices`` (how often it was told: written to the log and, when one is switched on,
  sent through the outside channel) and ``notified_at`` (the last time). Telling an alert again
  changes its row and never adds one. New kinds: ``prices_stale``, ``backup_failed``, ``disk_low``
  and ``memory_low``.
- ``backup_runs``: one row, the last backup and the last good one. The backup tool writes it as the
  tables' owner; no service can. No row means that backups were never set up.
- ``alerts_due(repeat)``, ``alert_notified(account, alert)`` and ``monitor_backup()``: ``risk_app``.
  ``alerts_due`` reads across accounts and returns ids, kinds and severities only. An alert is due
  when it is still true, not acknowledged and was never told; a critical one also when it was last
  told longer ago than ``repeat``.
- ``alert_raise``: an alert that comes back or gets worse is due at once.

Nothing here sets or clears a halt. The downgrade removes the alerts of the new kinds.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

_RAISE = r"""
CREATE OR REPLACE FUNCTION alert_raise(account uuid, kind text, severity text, detail text)
    RETURNS text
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
           resolved_at = NULL,@@
           acknowledged_at = CASE WHEN worse THEN NULL ELSE a.acknowledged_at END,
           acknowledged_by = CASE WHEN worse THEN NULL ELSE a.acknowledged_by END
     WHERE a.id = live.id;
    RETURN CASE WHEN worse OR live.resolved_at IS NOT NULL THEN 'opened' ELSE 'open' END;
END
$$;
"""
_DUE_AT_ONCE = """
           notified_at = CASE WHEN worse OR a.resolved_at IS NOT NULL THEN NULL
                              ELSE a.notified_at END,"""

TABLES = r"""
ALTER TABLE alerts DROP CONSTRAINT alerts_kind_check;
ALTER TABLE alerts ADD CONSTRAINT alerts_kind_check CHECK (kind IN (
    'bot_silent', 'balance_unknown', 'stop_missing', 'halted',
    'prices_stale', 'backup_failed', 'disk_low', 'memory_low'));
ALTER TABLE alerts ADD COLUMN notices INTEGER NOT NULL DEFAULT 0 CHECK (notices >= 0);
ALTER TABLE alerts ADD COLUMN notified_at TIMESTAMPTZ;

CREATE TABLE backup_runs (
    id           SMALLINT    PRIMARY KEY CHECK (id = 1),
    finished_at  TIMESTAMPTZ NOT NULL,
    ok           BOOLEAN     NOT NULL,
    last_good_at TIMESTAMPTZ,
    CHECK (NOT ok OR last_good_at IS NOT NULL)
);
COMMENT ON TABLE backup_runs IS 'S6-16: the last backup and the last good one (backup tool only)';
"""

FUNCTIONS = r"""
CREATE FUNCTION alerts_due(repeat interval)
    RETURNS TABLE (account_id uuid, alert_id uuid, kind text, severity text, notices integer)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT a.account_id, a.id, a.kind, a.severity, a.notices FROM public.alerts a
      JOIN public.accounts o ON o.id = a.account_id AND o.status = 'active'
     WHERE a.resolved_at IS NULL AND a.acknowledged_at IS NULL
       AND (a.notified_at IS NULL
            OR (a.severity = 'critical' AND a.notified_at <= clock_timestamp() - repeat))
     ORDER BY a.severity, a.opened_at, a.id
$$;

CREATE FUNCTION alert_notified(account uuid, alert uuid) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.practice_require(alert_notified.account);
    UPDATE public.alerts a SET notices = a.notices + 1, notified_at = clock_timestamp()
     WHERE a.id = alert_notified.alert AND a.account_id = alert_notified.account;
    RETURN FOUND;
END
$$;

CREATE FUNCTION monitor_backup()
    RETURNS TABLE (finished_at timestamptz, ok boolean, last_good_at timestamptz)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT b.finished_at, b.ok, b.last_good_at FROM public.backup_runs b
$$;

REVOKE ALL ON backup_runs FROM PUBLIC;
REVOKE ALL ON FUNCTION alerts_due(interval), alert_notified(uuid, uuid), monitor_backup()
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION alerts_due(interval), alert_notified(uuid, uuid), monitor_backup()
    TO risk_app;
GRANT SELECT (notices, notified_at) ON alerts TO api_app;
"""

DROP_FUNCTIONS = r"""
DROP FUNCTION monitor_backup();
DROP FUNCTION alert_notified(uuid, uuid);
DROP FUNCTION alerts_due(interval);
"""

DROP_TABLES = r"""
DROP TABLE backup_runs;
ALTER TABLE alerts NO FORCE ROW LEVEL SECURITY;
DELETE FROM alerts
 WHERE kind IN ('prices_stale', 'backup_failed', 'disk_low', 'memory_low');
ALTER TABLE alerts FORCE ROW LEVEL SECURITY;
ALTER TABLE alerts DROP COLUMN notified_at;
ALTER TABLE alerts DROP COLUMN notices;
ALTER TABLE alerts DROP CONSTRAINT alerts_kind_check;
ALTER TABLE alerts ADD CONSTRAINT alerts_kind_check
    CHECK (kind IN ('bot_silent', 'balance_unknown', 'stop_missing', 'halted'));
"""


def upgrade() -> None:
    op.execute(TABLES)
    op.execute(_RAISE.replace("@@", _DUE_AT_ONCE))
    op.execute(FUNCTIONS)


def downgrade() -> None:
    op.execute(DROP_FUNCTIONS)
    op.execute(_RAISE.replace("@@", ""))
    op.execute(DROP_TABLES)
