"""The daily loss limit and the L1 pause (S4-05, #63; FR-22, A5, A44, ADR-007 L1).

- ``daily_loss_pauses``: at most one row per account and UTC day (A44). A row pauses new entries
  for that day only, so the pause ends by itself at the next 00:00 UTC; ``expired_at`` records
  that it was seen to end (logged and audited). The risk service reads it before every decision,
  so a pause survives a restart. Forced row-level security; no role may INSERT, UPDATE or DELETE
  directly.
- ``equity_snapshots.lateness``: for a start-of-day snapshot, how long after 00:00 UTC it was
  taken. The service refuses every entry (``start_of_day_unknown``) when the day's start-of-day
  snapshot is missing or later than its tolerance, and never computes a daily loss from it.

Writes go through two ``SECURITY DEFINER`` functions, for ``risk_app`` and the session's account
only (SQLSTATE 42501 otherwise):

- ``daily_loss_pause_set(account, day, reason, start_equity, equity, loss, limit_fraction)``:
  ``paused`` or ``already_paused``. A new pause writes a critical ``risk_events`` row and an
  ``audit_log`` row (``risk.daily_loss.paused``) in the same transaction. ``limit_fraction`` can
  never exceed the approved 2% (a check constraint); the service passes the ceiling-guarded value.
- ``daily_loss_pause_expire(account)``: marks the pauses of **earlier** UTC days as expired, by
  the database clock (so it can never end today's pause), with an info ``risk_events`` row and an
  audit row (``risk.daily_loss.cleared``) each; returns how many.

The pause is not the persistent halt: ``halt_state`` is not touched, and exits never ask for an
approval (contract v1), so nothing here can block an exit.

Revision ID: 0016
Revises: 0015 (S4-03)
Create Date: 2026-12-10
"""

from __future__ import annotations

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

UPGRADE = r"""
ALTER TABLE equity_snapshots ADD COLUMN lateness INTERVAL;
ALTER TABLE equity_snapshots ADD CONSTRAINT equity_snapshots_lateness CHECK
    (lateness IS NULL OR (kind = 'start_of_day' AND lateness >= interval '0'));
COMMENT ON COLUMN equity_snapshots.lateness IS
    'S4-05: start-of-day snapshots only, taken_at minus 00:00 UTC of trading_day';

CREATE TABLE daily_loss_pauses (
    account_id          UUID        NOT NULL REFERENCES accounts (id),
    trading_day         DATE        NOT NULL,
    reason              TEXT        NOT NULL
                                    CHECK (reason IN ('daily_loss_limit', 'equity_unknown')),
    start_equity        NUMERIC     CHECK (start_equity > 0),
    equity              NUMERIC     CHECK (equity >= 0),
    daily_loss          NUMERIC,
    limit_fraction      NUMERIC     NOT NULL CHECK (limit_fraction > 0 AND limit_fraction <= 0.02),
    paused_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    expired_at          TIMESTAMPTZ,
    PRIMARY KEY (account_id, trading_day),
    CHECK ((reason = 'equity_unknown') = (equity IS NULL)),
    CHECK (reason = 'equity_unknown'
           OR (start_equity IS NOT NULL AND daily_loss IS NOT NULL
               AND daily_loss >= limit_fraction)),
    CHECK (expired_at IS NULL OR expired_at >= paused_at)
);
COMMENT ON TABLE daily_loss_pauses IS
    'S4-05: L1 daily-loss pause per account and UTC day; written only by daily_loss_pause_*';

ALTER TABLE daily_loss_pauses ENABLE ROW LEVEL SECURITY;
ALTER TABLE daily_loss_pauses FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON daily_loss_pauses
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());

CREATE FUNCTION daily_loss_pause_set(
    account uuid, day date, reason text, start_equity numeric, equity numeric, loss numeric,
    limit_fraction numeric
) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    inserted INTEGER;
BEGIN
    IF daily_loss_pause_set.account IS NULL
       OR daily_loss_pause_set.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    INSERT INTO public.daily_loss_pauses AS p
        (account_id, trading_day, reason, start_equity, equity, daily_loss, limit_fraction)
    VALUES (daily_loss_pause_set.account, daily_loss_pause_set.day, daily_loss_pause_set.reason,
            daily_loss_pause_set.start_equity, daily_loss_pause_set.equity,
            daily_loss_pause_set.loss, daily_loss_pause_set.limit_fraction)
    ON CONFLICT (account_id, trading_day) DO NOTHING;
    GET DIAGNOSTICS inserted = ROW_COUNT;
    IF inserted = 0 THEN
        RETURN 'already_paused';
    END IF;
    INSERT INTO public.risk_events (account_id, event_type, severity, details)
    VALUES (daily_loss_pause_set.account, 'daily_loss_pause', 'critical',
            jsonb_build_object('trading_day', daily_loss_pause_set.day,
                               'reason', daily_loss_pause_set.reason,
                               'start_equity', daily_loss_pause_set.start_equity::text,
                               'equity', daily_loss_pause_set.equity::text,
                               'daily_loss', daily_loss_pause_set.loss::text,
                               'limit', daily_loss_pause_set.limit_fraction::text));
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (daily_loss_pause_set.account, 'risk service', 'risk.daily_loss.paused', NULL,
            jsonb_build_object('trading_day', daily_loss_pause_set.day,
                               'reason', daily_loss_pause_set.reason));
    RETURN 'paused';
END
$$;

CREATE FUNCTION daily_loss_pause_expire(account uuid) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    today DATE := (now() AT TIME ZONE 'UTC')::date;
    ended RECORD;
    n INTEGER := 0;
BEGIN
    IF daily_loss_pause_expire.account IS NULL
       OR daily_loss_pause_expire.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    FOR ended IN
        UPDATE public.daily_loss_pauses p SET expired_at = now()
         WHERE p.account_id = daily_loss_pause_expire.account
           AND p.trading_day < today
           AND p.expired_at IS NULL
        RETURNING p.trading_day, p.reason
    LOOP
        n := n + 1;
        INSERT INTO public.risk_events (account_id, event_type, severity, details)
        VALUES (daily_loss_pause_expire.account, 'daily_loss_pause_cleared', 'info',
                jsonb_build_object('trading_day', ended.trading_day, 'reason', ended.reason));
        INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
        VALUES (daily_loss_pause_expire.account, 'risk service', 'risk.daily_loss.cleared', NULL,
                jsonb_build_object('trading_day', ended.trading_day));
    END LOOP;
    RETURN n;
END
$$;

REVOKE ALL ON daily_loss_pauses FROM PUBLIC;
GRANT SELECT ON daily_loss_pauses TO risk_app;
REVOKE ALL ON FUNCTION daily_loss_pause_set(uuid, date, text, numeric, numeric, numeric, numeric)
    FROM PUBLIC;
REVOKE ALL ON FUNCTION daily_loss_pause_expire(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION daily_loss_pause_set(uuid, date, text, numeric, numeric, numeric,
    numeric) TO risk_app;
GRANT EXECUTE ON FUNCTION daily_loss_pause_expire(uuid) TO risk_app;
"""

DOWNGRADE = r"""
DROP FUNCTION daily_loss_pause_expire(uuid);
DROP FUNCTION daily_loss_pause_set(uuid, date, text, numeric, numeric, numeric, numeric);
DROP TABLE daily_loss_pauses;
ALTER TABLE equity_snapshots DROP CONSTRAINT equity_snapshots_lateness;
ALTER TABLE equity_snapshots DROP COLUMN lateness;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
