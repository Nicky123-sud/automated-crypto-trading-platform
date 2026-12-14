"""Persistent halt: set from the risk service and the API, cleared only by the owner role (S4-07a).

Every write to ``halt_state`` goes through one internal function, ``halt_apply``, which also writes
``risk_events`` (account halts) and ``audit_log`` in the same transaction, the audit row last
(TD-06). A halt is only ever raised: ``L1 < L2 < L3``; a lower or equal level leaves it unchanged
(idempotent: a repeat writes no new rows).

- ``risk_halt_set(account, level, reason)`` (``risk_app``): the risk service's L1/L2 trigger.
- ``account_emergency_stop(actor, account, reason)`` (``api_app``): the account owner's L2 stop,
  for the session's own account only.
- ``platform_emergency_stop(actor, reason)`` (``api_app``): the platform owner's L2 stop for the
  platform row.
- ``platform_clear_halt(actor, account, incident_report, reconciliation_run)`` (``api_app``): the
  platform owner clears an account's halt (``account``) or the platform halt (``NULL``), with an
  incident report of at least 20 characters. It runs as the function's owner, the role that owns
  ``halt_state``, so the 0002 guard lets it clear; ``trading_app``, ``risk_app`` and ``api_app``
  still cannot clear directly. Until the reconciler exists (S4-12) the run is "not available".

No table or column is added. ``api_app`` and ``risk_app`` get EXECUTE on their functions only.

R1 (review of 9 Dec 2026): ``risk_app`` loses the column UPDATE on ``halt_state`` that 0011
granted, so the risk service can change a halt only through ``risk_halt_set`` (which never lowers
one). It keeps SELECT. The downgrade restores the 0011 grant.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-09
"""

from __future__ import annotations

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

UPGRADE = r"""
-- The one place halt_state changes. Never granted. Returns 'set' or 'unchanged'.
CREATE FUNCTION halt_apply(target uuid, new_level text, why text, who text, actor uuid)
    RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    rank_new INTEGER;
    current_halted BOOLEAN;
    current_level TEXT;
    previous_account TEXT := current_setting('app.account_id', true);
    previous_scope TEXT := current_setting('app.scope', true);
BEGIN
    rank_new := array_position(ARRAY['L1', 'L2', 'L3'], halt_apply.new_level);
    IF rank_new IS NULL THEN
        RAISE EXCEPTION 'halt level must be L1, L2 or L3';
    END IF;
    IF halt_apply.why IS NULL OR length(btrim(halt_apply.why)) = 0 OR length(halt_apply.why) > 500
    THEN
        RAISE EXCEPTION 'a halt needs a reason of 1 to 500 characters';
    END IF;
    IF halt_apply.target IS NULL THEN
        PERFORM set_config('app.scope', 'platform', true);
    ELSE
        PERFORM set_config('app.account_id', halt_apply.target::text, true);
    END IF;
    SELECT h.halted, h.level INTO current_halted, current_level FROM public.halt_state h
     WHERE h.account_id IS NOT DISTINCT FROM halt_apply.target FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no halt row for this scope';
    END IF;
    IF current_halted
       AND coalesce(array_position(ARRAY['L1', 'L2', 'L3'], current_level), 0) >= rank_new
    THEN
        PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
        PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
        RETURN 'unchanged';
    END IF;
    UPDATE public.halt_state
       SET halted = TRUE, level = halt_apply.new_level, reason = halt_apply.why,
           set_by = halt_apply.who, set_at = now()
     WHERE account_id IS NOT DISTINCT FROM halt_apply.target;
    IF halt_apply.target IS NOT NULL THEN
        INSERT INTO public.risk_events (account_id, event_type, severity, details)
        VALUES (halt_apply.target, 'halt_set', 'critical',
                jsonb_build_object('level', halt_apply.new_level, 'set_by', halt_apply.who));
    END IF;
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (halt_apply.target, halt_apply.who, 'halt.set', halt_apply.actor,
            jsonb_build_object('level', halt_apply.new_level, 'reason', halt_apply.why));
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
    PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
    RETURN 'set';
END
$$;
REVOKE ALL ON FUNCTION halt_apply(uuid, text, text, text, uuid) FROM PUBLIC;

-- The risk service (risk_app): L1 or L2 for the session's account only.
CREATE FUNCTION risk_halt_set(account uuid, level text, reason text) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF risk_halt_set.account IS NULL
       OR risk_halt_set.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    IF risk_halt_set.level NOT IN ('L1', 'L2') THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the risk service sets L1 or L2 only';
    END IF;
    RETURN public.halt_apply(risk_halt_set.account, risk_halt_set.level, risk_halt_set.reason,
                             'risk service', NULL);
END
$$;

-- The account owner's emergency stop (L2), for the session's own account.
CREATE FUNCTION account_emergency_stop(actor uuid, account uuid, reason text) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF account_emergency_stop.actor IS NULL
       OR account_emergency_stop.actor IS DISTINCT FROM public.app_user_id()
       OR account_emergency_stop.account IS NULL
       OR account_emergency_stop.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'actor and account must be the session user and account';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.account_memberships m
          JOIN public.users u ON u.id = m.user_id
         WHERE m.account_id = account_emergency_stop.account
           AND m.user_id = account_emergency_stop.actor
           AND m.role = 'account_owner'
           AND u.disabled_at IS NULL
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'account owner only';
    END IF;
    RETURN public.halt_apply(account_emergency_stop.account, 'L2', account_emergency_stop.reason,
                             'account owner', account_emergency_stop.actor);
END
$$;

-- The platform owner's emergency stop (L2) of the whole platform.
CREATE FUNCTION platform_emergency_stop(actor uuid, reason text) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.app_require_platform_owner(platform_emergency_stop.actor);
    RETURN public.halt_apply(NULL, 'L2', platform_emergency_stop.reason, 'platform owner',
                             platform_emergency_stop.actor);
END
$$;

-- The platform owner clears one halt (an account's, or the platform's with NULL), with a report.
-- Runs as this function's owner, which owns halt_state: the 0002 guard allows only that role.
-- result: cleared | not_halted
CREATE FUNCTION platform_clear_halt(
    actor uuid, account uuid, incident_report text, reconciliation_run text
) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    was_halted BOOLEAN;
    previous_account TEXT := current_setting('app.account_id', true);
    previous_scope TEXT := current_setting('app.scope', true);
BEGIN
    PERFORM public.app_require_platform_owner(platform_clear_halt.actor);
    IF platform_clear_halt.incident_report IS NULL
       OR length(btrim(platform_clear_halt.incident_report)) < 20
       OR length(platform_clear_halt.incident_report) > 4000
    THEN
        RAISE EXCEPTION USING ERRCODE = '22023',
            MESSAGE = 'an incident report of 20 to 4000 characters is required';
    END IF;
    IF platform_clear_halt.account IS NULL THEN
        PERFORM set_config('app.scope', 'platform', true);
    ELSE
        PERFORM set_config('app.account_id', platform_clear_halt.account::text, true);
    END IF;
    SELECT h.halted INTO was_halted FROM public.halt_state h
     WHERE h.account_id IS NOT DISTINCT FROM platform_clear_halt.account FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '42704', MESSAGE = 'no halt row for this scope';
    END IF;
    IF NOT was_halted THEN
        PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
        PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
        RETURN 'not_halted';
    END IF;
    UPDATE public.halt_state
       SET halted = FALSE, level = NULL, reason = NULL,
           set_by = 'platform owner (cleared)', set_at = now()
     WHERE account_id IS NOT DISTINCT FROM platform_clear_halt.account;
    IF platform_clear_halt.account IS NOT NULL THEN
        INSERT INTO public.risk_events (account_id, event_type, severity, details)
        VALUES (platform_clear_halt.account, 'halt_cleared', 'warning',
                jsonb_build_object('reconciliation_run', platform_clear_halt.reconciliation_run));
    END IF;
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (platform_clear_halt.account, 'platform owner', 'halt.clear', platform_clear_halt.actor,
            jsonb_build_object('incident_report', platform_clear_halt.incident_report,
                               'reconciliation_run', platform_clear_halt.reconciliation_run));
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
    PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
    RETURN 'cleared';
END
$$;

REVOKE ALL ON FUNCTION risk_halt_set(uuid, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_emergency_stop(uuid, uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_emergency_stop(uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_clear_halt(uuid, uuid, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION risk_halt_set(uuid, text, text) TO risk_app;
GRANT EXECUTE ON FUNCTION account_emergency_stop(uuid, uuid, text) TO api_app;
GRANT EXECUTE ON FUNCTION platform_emergency_stop(uuid, text) TO api_app;
GRANT EXECUTE ON FUNCTION platform_clear_halt(uuid, uuid, text, text) TO api_app;

-- R1: the risk service changes a halt only through risk_halt_set.
REVOKE UPDATE (halted, level, reason, set_by, set_at) ON halt_state FROM risk_app;
"""

DOWNGRADE = r"""
GRANT UPDATE (halted, level, reason, set_by, set_at) ON halt_state TO risk_app;
DROP FUNCTION platform_clear_halt(uuid, uuid, text, text);
DROP FUNCTION platform_emergency_stop(uuid, text);
DROP FUNCTION account_emergency_stop(uuid, uuid, text);
DROP FUNCTION risk_halt_set(uuid, text, text);
DROP FUNCTION halt_apply(uuid, text, text, text, uuid);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
