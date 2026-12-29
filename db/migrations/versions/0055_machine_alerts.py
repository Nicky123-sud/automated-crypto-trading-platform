"""The platform owner reads the alerts about the machine in the admin view (S2-26, #492).

The monitor raises an alert about the machine (``backup_failed``, ``disk_low``, ``memory_low``) once
for **every** account it watches, because an alert belongs to an account (0034, 0035). Three
functions for ``api_app``, all for the platform owner of the session only
(``app_require_platform_owner``):

- ``platform_machine_alerts``: the live ones (still true, or not seen yet) of the watched accounts.
  Only these three kinds, and never whose row it is: an account's own alerts stay with it (ADR-012).
- ``platform_watched_accounts``: how many accounts the monitor watches. With none, nobody looks at
  the machine either, so an empty list would not mean that all is well.
- ``platform_acknowledge_machine_alert``: every row of one kind is marked as seen, so that no copy
  goes on being told. Result: acknowledged | unchanged | not_found. It clears no halt.

A row of an account that was switched off is not listed: nobody watches it, so it would stay
"still true" for ever.

0054 is kept for the mail sender (S6-18, #499), which is built beside this one.

Revision ID: 0055
Revises: 0053
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "0055"
down_revision = "0053"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE FUNCTION platform_machine_alerts(actor uuid)
    RETURNS TABLE (kind text, severity text, opened_at timestamptz, seen_at timestamptz,
                   times integer, resolved_at timestamptz, acknowledged_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous_account TEXT := current_setting('app.account_id', true);
    target UUID;
BEGIN
    PERFORM public.app_require_platform_owner(platform_machine_alerts.actor);
    FOR target IN SELECT a.id FROM public.accounts a WHERE a.status = 'active' ORDER BY a.id
    LOOP
        PERFORM set_config('app.account_id', target::text, true);
        RETURN QUERY
        SELECT l.kind, l.severity, l.opened_at, l.seen_at, l.times, l.resolved_at,
               l.acknowledged_at
          FROM public.alerts l
          JOIN public.bot_heartbeats b ON b.account_id = l.account_id
         WHERE l.account_id = target
           AND l.kind IN ('backup_failed', 'disk_low', 'memory_low')
           AND (l.resolved_at IS NULL OR l.acknowledged_at IS NULL);
    END LOOP;
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
END
$$;

CREATE FUNCTION platform_watched_accounts(actor uuid) RETURNS integer
    LANGUAGE plpgsql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
BEGIN
    PERFORM public.app_require_platform_owner(platform_watched_accounts.actor);
    RETURN (SELECT count(*)::integer FROM public.monitor_accounts());
END
$$;

CREATE FUNCTION platform_acknowledge_machine_alert(actor uuid, alert_kind text) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous_account TEXT := current_setting('app.account_id', true);
    target UUID;
    live INTEGER := 0;
    marked INTEGER := 0;
    n INTEGER;
BEGIN
    PERFORM public.app_require_platform_owner(platform_acknowledge_machine_alert.actor);
    IF platform_acknowledge_machine_alert.alert_kind IS NULL
       OR platform_acknowledge_machine_alert.alert_kind
          NOT IN ('backup_failed', 'disk_low', 'memory_low')
    THEN
        RETURN 'not_found';
    END IF;
    FOR target IN SELECT a.id FROM public.accounts a ORDER BY a.id
    LOOP
        PERFORM set_config('app.account_id', target::text, true);
        SELECT count(*) INTO n FROM public.alerts l
         WHERE l.account_id = target AND l.kind = platform_acknowledge_machine_alert.alert_kind
           AND (l.resolved_at IS NULL OR l.acknowledged_at IS NULL);
        live := live + n;
        UPDATE public.alerts l
           SET acknowledged_at = clock_timestamp(),
               acknowledged_by = platform_acknowledge_machine_alert.actor
         WHERE l.account_id = target AND l.kind = platform_acknowledge_machine_alert.alert_kind
           AND l.acknowledged_at IS NULL;
        GET DIAGNOSTICS n = ROW_COUNT;
        marked := marked + n;
    END LOOP;
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
    RETURN CASE WHEN marked > 0 THEN 'acknowledged' WHEN live > 0 THEN 'unchanged'
                ELSE 'not_found' END;
END
$$;

REVOKE ALL ON FUNCTION platform_machine_alerts(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_watched_accounts(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_acknowledge_machine_alert(uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_machine_alerts(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION platform_watched_accounts(uuid) TO api_app;
GRANT EXECUTE ON FUNCTION platform_acknowledge_machine_alert(uuid, text) TO api_app;
"""

DOWNGRADE = """
DROP FUNCTION platform_acknowledge_machine_alert(uuid, text);
DROP FUNCTION platform_watched_accounts(uuid);
DROP FUNCTION platform_machine_alerts(uuid);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
