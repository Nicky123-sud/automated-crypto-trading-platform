"""An approval that waited behind a withdrawal is refused (TD-60, #400).

``strategy_config_approve`` dates an approval by the start of its transaction and then waits for the
lock that a withdrawal may hold. If the withdrawal happened after that start, the approval is older
than it, and nothing from before a withdrawal can take effect: the answer was ``approved`` for a
configuration that stays in cash. Now that case records nothing and answers ``superseded``: the
owner looks at the new state and approves again on purpose. No other rule changes, so it can only
refuse more.

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

APPROVE = r"""
CREATE OR REPLACE FUNCTION strategy_config_approve(
    actor uuid, account uuid, config uuid, config_hash text, assertion_hash text
) RETURNS TABLE (result text, approved_at timestamptz, effective_at timestamptz,
                 risk_increasing boolean, superseded uuid[])
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target public.strategy_configs%ROWTYPE;
    baseline UUID;
    cur_pairs TEXT[];
    cur_allocation NUMERIC;
    cur_params JSONB;
    cur_timeframe TEXT;
    increasing BOOLEAN;
    halted_now BOOLEAN;
    halt_rows BIGINT;
    replaced UUID[];
    previous_scope TEXT := current_setting('app.scope', true);
    now_at TIMESTAMPTZ := now();
    takes_effect TIMESTAMPTZ;
BEGIN
    PERFORM public.strategy_config_require_owner(strategy_config_approve.actor,
                                                 strategy_config_approve.account);
    SELECT * INTO target FROM public.strategy_configs c
     WHERE c.id = strategy_config_approve.config
       AND c.account_id = strategy_config_approve.account;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::text, NULL::timestamptz, NULL::timestamptz, NULL::boolean,
                            NULL::uuid[];
        RETURN;
    END IF;
    -- Serialise with proposals and other approvals of this account and strategy.
    PERFORM pg_advisory_xact_lock(hashtextextended(
        strategy_config_approve.account::text || '/' || target.strategy, 0));
    PERFORM 1 FROM public.strategy_configs c WHERE c.id = target.id FOR UPDATE;
    IF target.config_hash IS DISTINCT FROM strategy_config_approve.config_hash THEN
        RETURN QUERY SELECT 'hash_mismatch'::text, NULL::timestamptz, NULL::timestamptz,
                            NULL::boolean, NULL::uuid[];
        RETURN;
    END IF;
    IF EXISTS (SELECT 1 FROM public.config_approvals a
                WHERE a.config_id = strategy_config_approve.config
                  AND a.superseded_at IS NOT NULL) THEN
        RETURN QUERY SELECT 'superseded'::text, NULL::timestamptz, NULL::timestamptz,
                            NULL::boolean, NULL::uuid[];
        RETURN;
    END IF;
    IF EXISTS (SELECT 1 FROM public.config_approvals a
                WHERE a.config_id = strategy_config_approve.config) THEN
        RETURN QUERY SELECT 'already_approved'::text, NULL::timestamptz, NULL::timestamptz,
                            NULL::boolean, NULL::uuid[];
        RETURN;
    END IF;
@waited@
    baseline := public.strategy_config_in_force(strategy_config_approve.account, target.strategy,
                                                now_at);
    SELECT c.pairs, c.allocation, c.params, c.timeframe
      INTO cur_pairs, cur_allocation, cur_params, cur_timeframe
      FROM public.strategy_configs c
     WHERE c.id = baseline AND c.account_id = strategy_config_approve.account;
    increasing := target.risk_increasing
        OR coalesce(public.strategy_config_increases(target.pairs, target.allocation,
                                                     target.params, cur_pairs, cur_allocation,
                                                     cur_params), true)
        OR public.strategy_config_timeframe(target.timeframe)
           <> public.strategy_config_timeframe(cur_timeframe);
    IF increasing THEN
        -- The platform row is visible only in platform scope (0002); restored straight after.
        PERFORM set_config('app.scope', 'platform', true);
        SELECT count(*), coalesce(bool_or(h.halted), true) INTO halt_rows, halted_now
          FROM public.halt_state h
         WHERE h.account_id = strategy_config_approve.account OR h.account_id IS NULL;
        PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
        IF halted_now OR halt_rows <> 2 THEN
            RETURN QUERY SELECT 'halted'::text, NULL::timestamptz, NULL::timestamptz, true,
                                NULL::uuid[];
            RETURN;
        END IF;
    END IF;
    takes_effect := CASE WHEN increasing THEN now_at + interval '24 hours' ELSE now_at END;
    INSERT INTO public.config_approvals
        (account_id, config_id, approved_by, approved_at, effective_at, assertion_hash,
         baseline_config_id)
    VALUES (strategy_config_approve.account, strategy_config_approve.config,
            strategy_config_approve.actor, now_at, takes_effect,
            strategy_config_approve.assertion_hash, baseline);
    WITH gone AS (
        UPDATE public.config_approvals a
           SET superseded_at = now_at, superseded_by = strategy_config_approve.config
          FROM public.strategy_configs c
         WHERE c.id = a.config_id
           AND c.account_id = a.account_id
           AND a.account_id = strategy_config_approve.account
           AND c.strategy = target.strategy
           AND a.config_id <> strategy_config_approve.config
           AND a.cancelled_at IS NULL
           AND a.superseded_at IS NULL
           AND a.effective_at > now_at
        RETURNING a.config_id, c.version
    )
    SELECT coalesce(array_agg(g.config_id ORDER BY g.version), ARRAY[]::uuid[]) INTO replaced
      FROM gone g;
    INSERT INTO public.risk_events (account_id, event_type, severity, details)
    SELECT strategy_config_approve.account, 'strategy_config_superseded', 'warning',
           jsonb_build_object('config', c.id, 'version', c.version, 'strategy', c.strategy,
                              'superseded_by', strategy_config_approve.config,
                              'superseded_by_version', target.version)
      FROM public.strategy_configs c
     WHERE c.id = ANY (replaced) AND c.account_id = strategy_config_approve.account;
    RETURN QUERY SELECT 'approved'::text, now_at, takes_effect, increasing, replaced;
END
$$;
"""

WAITED = """    IF EXISTS (SELECT 1 FROM public.config_approvals a
                 JOIN public.strategy_configs c
                   ON c.id = a.config_id AND c.account_id = a.account_id
                WHERE a.account_id = strategy_config_approve.account
                  AND c.strategy = target.strategy
                  AND a.withdrawn_at >= now_at) THEN
        RETURN QUERY SELECT 'superseded'::text, NULL::timestamptz, NULL::timestamptz,
                            NULL::boolean, NULL::uuid[];
        RETURN;
    END IF;"""


def upgrade() -> None:
    op.execute(APPROVE.replace("@waited@", WAITED))


def downgrade() -> None:
    op.execute(APPROVE.replace("@waited@\n", ""))
