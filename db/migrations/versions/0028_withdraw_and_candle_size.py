"""Withdraw a strategy configuration; name the candle size in it (TD-48, #360; TD-49, #361).

**Withdraw.** ``strategy_config_withdraw(actor, account, config, assertion_hash)`` ends the
configuration in force at once (it only lowers risk, so it is also allowed while halted):

- ``config_approvals`` gets ``withdrawn_at``, ``withdrawn_by`` and ``withdrawal_assertion_hash``;
- ``strategy_config_in_force`` answers cash from that moment. The configuration before it never
  comes back, and an approval still pending is cancelled with it (it was compared with what is now
  gone, so it could never take effect);
- a withdrawn configuration cannot be approved again. The same content needs a new proposal, which
  is compared with cash: a risk increase, 24 hours.

**Candle size.** ``strategy_configs.timeframe`` is one of the five stored sizes (S3-14). It is
NULL only for configurations proposed before this migration, and those are read as 5m
(``strategy_config_timeframe``), the size both strategies had in code. A different size counts as a
risk increase at approval. ``strategy_config_propose`` has a new required argument, so its old
signature is gone.

``api_app`` gets EXECUTE on the new functions, ``risk_app`` and ``trading_app`` nothing new.

Revision ID: 0028
Revises: 0027 (S4-23)
Create Date: 2026-12-25
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

UPGRADE = r"""
ALTER TABLE strategy_configs ADD COLUMN timeframe TEXT
    CHECK (timeframe IN ('5m', '15m', '1h', '4h', '1d'));
COMMENT ON COLUMN strategy_configs.timeframe IS
    'TD-49: the approved candle size; NULL: proposed before 0028, read as 5m';

ALTER TABLE config_approvals
    ADD COLUMN withdrawn_at TIMESTAMPTZ,
    ADD COLUMN withdrawn_by UUID REFERENCES users (id),
    ADD COLUMN withdrawal_assertion_hash TEXT
        CHECK (withdrawal_assertion_hash ~ '^[0-9a-f]{64}$'),
    ADD CONSTRAINT config_approvals_withdrawn_whole
        CHECK (num_nonnulls(withdrawn_at, withdrawn_by, withdrawal_assertion_hash) IN (0, 3)),
    ADD CONSTRAINT config_approvals_withdrawn_in_force
        CHECK (withdrawn_at IS NULL OR (withdrawn_at >= effective_at AND cancelled_at IS NULL
                                        AND superseded_at IS NULL));

-- The one reading of a configuration proposed before candle sizes were named.
CREATE FUNCTION strategy_config_timeframe(stored text) RETURNS text
    LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$ SELECT coalesce(stored, '5m') $$;
REVOKE ALL ON FUNCTION strategy_config_timeframe(text) FROM PUBLIC;

DROP FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean, text);
CREATE FUNCTION strategy_config_propose(
    actor uuid, account uuid, strategy text, params jsonb, pairs text[], allocation numeric,
    risk_increasing boolean, config_hash text, timeframe text
) RETURNS TABLE (config_id uuid, version integer)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    next_version INTEGER;
BEGIN
    IF strategy_config_propose.timeframe IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'name the candle size';
    END IF;
    PERFORM public.strategy_config_require_owner(strategy_config_propose.actor,
                                                 strategy_config_propose.account);
    -- One proposal at a time per account and strategy gets the next version.
    PERFORM pg_advisory_xact_lock(hashtextextended(
        strategy_config_propose.account::text || '/' || strategy_config_propose.strategy, 0));
    SELECT coalesce(max(c.version), 0) + 1 INTO next_version FROM public.strategy_configs c
     WHERE c.account_id = strategy_config_propose.account
       AND c.strategy = strategy_config_propose.strategy;
    RETURN QUERY
    INSERT INTO public.strategy_configs AS c
        (account_id, strategy, version, params, pairs, allocation, risk_increasing, config_hash,
         created_by, timeframe)
    VALUES (strategy_config_propose.account, strategy_config_propose.strategy, next_version,
            strategy_config_propose.params, strategy_config_propose.pairs,
            strategy_config_propose.allocation, strategy_config_propose.risk_increasing,
            strategy_config_propose.config_hash, strategy_config_propose.actor,
            strategy_config_propose.timeframe)
    RETURNING c.id, c.version;
END
$$;

-- As 0014, and a withdrawn configuration ends in cash.
CREATE OR REPLACE FUNCTION strategy_config_in_force(account uuid, strategy text, at timestamptz)
    RETURNS uuid
    LANGUAGE plpgsql STABLE SET search_path = pg_catalog, public AS $$
DECLARE
    current_id UUID;
    r RECORD;
BEGIN
    IF strategy_config_in_force.at IS NULL THEN
        RAISE EXCEPTION 'strategy_config_in_force: at must not be NULL';
    END IF;
    FOR r IN
        SELECT a.config_id, a.baseline_config_id, a.approved_at, a.effective_at, a.withdrawn_at,
               c.pairs, c.allocation, c.params
          FROM public.config_approvals a
          JOIN public.strategy_configs c
            ON c.id = a.config_id AND c.account_id = a.account_id
         WHERE a.account_id = strategy_config_in_force.account
           AND c.strategy = strategy_config_in_force.strategy
           AND a.cancelled_at IS NULL
           AND a.superseded_at IS NULL
           AND a.effective_at <= strategy_config_in_force.at
         ORDER BY a.effective_at, a.approved_at, c.version
    LOOP
        IF r.baseline_config_id IS DISTINCT FROM current_id THEN
            CONTINUE;  -- what it was compared with is no longer in force: void
        END IF;
        IF r.effective_at > r.approved_at
           AND NOT public.strategy_config_valid(r.pairs, r.allocation, r.params) THEN
            CONTINUE;  -- a delayed approval that no longer validates: void
        END IF;
        current_id := r.config_id;
        IF r.withdrawn_at <= strategy_config_in_force.at THEN
            current_id := NULL;  -- withdrawn: cash, never the configuration before it
        END IF;
    END LOOP;
    RETURN current_id;
END
$$;

-- As 0014, and a different candle size is a risk increase.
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

-- result: withdrawn | not_found | not_in_force | already_withdrawn
-- Under the lock of proposals and approvals, and by the clock read after it is held, so a change
-- approved while this call waited is seen.
CREATE FUNCTION strategy_config_withdraw(
    actor uuid, account uuid, config uuid, assertion_hash text
) RETURNS TABLE (result text, withdrawn_at timestamptz, cancelled uuid[])
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target public.strategy_configs%ROWTYPE;
    now_at TIMESTAMPTZ;
    pending UUID[];
BEGIN
    PERFORM public.strategy_config_require_owner(strategy_config_withdraw.actor,
                                                 strategy_config_withdraw.account);
    SELECT * INTO target FROM public.strategy_configs c
     WHERE c.id = strategy_config_withdraw.config
       AND c.account_id = strategy_config_withdraw.account;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::text, NULL::timestamptz, NULL::uuid[];
        RETURN;
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(
        strategy_config_withdraw.account::text || '/' || target.strategy, 0));
    now_at := clock_timestamp();
    IF EXISTS (SELECT 1 FROM public.config_approvals a
                WHERE a.config_id = target.id AND a.withdrawn_at IS NOT NULL) THEN
        RETURN QUERY SELECT 'already_withdrawn'::text, NULL::timestamptz, NULL::uuid[];
        RETURN;
    END IF;
    IF public.strategy_config_in_force(strategy_config_withdraw.account, target.strategy, now_at)
       IS DISTINCT FROM target.id THEN
        RETURN QUERY SELECT 'not_in_force'::text, NULL::timestamptz, NULL::uuid[];
        RETURN;
    END IF;
    UPDATE public.config_approvals a
       SET withdrawn_at = now_at, withdrawn_by = strategy_config_withdraw.actor,
           withdrawal_assertion_hash = strategy_config_withdraw.assertion_hash
     WHERE a.config_id = target.id;
    WITH gone AS (
        UPDATE public.config_approvals a
           SET cancelled_at = now_at, cancelled_by = strategy_config_withdraw.actor
          FROM public.strategy_configs c
         WHERE c.id = a.config_id
           AND c.account_id = a.account_id
           AND a.account_id = strategy_config_withdraw.account
           AND c.strategy = target.strategy
           AND a.cancelled_at IS NULL
           AND a.superseded_at IS NULL
           AND a.effective_at > now_at
        RETURNING a.config_id
    )
    SELECT coalesce(array_agg(g.config_id), ARRAY[]::uuid[]) INTO pending FROM gone g;
    INSERT INTO public.risk_events (account_id, event_type, severity, details)
    VALUES (strategy_config_withdraw.account, 'strategy_config_withdrawn', 'warning',
            jsonb_build_object('config', target.id, 'version', target.version,
                               'strategy', target.strategy));
    RETURN QUERY SELECT 'withdrawn'::text, now_at, pending;
END
$$;

REVOKE ALL ON FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean,
    text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION strategy_config_withdraw(uuid, uuid, uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric,
    boolean, text, text) TO api_app;
GRANT EXECUTE ON FUNCTION strategy_config_withdraw(uuid, uuid, uuid, text) TO api_app;
"""

# Refused while it would lose a decision: a withdrawn configuration would be in force again, and an
# approved candle size would be forgotten. row_security off: an error, not an empty answer, if the
# role running this cannot see every account's rows.
CHECK = """
SET LOCAL row_security = off;
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM config_approvals WHERE withdrawn_at IS NOT NULL)
       OR EXISTS (SELECT 1 FROM strategy_configs WHERE timeframe IS NOT NULL) THEN
        RAISE EXCEPTION '0028 stays: a configuration is withdrawn or names a candle size';
    END IF;
END $$;
SET LOCAL row_security = on;
"""

DOWNGRADE = """
DROP FUNCTION strategy_config_withdraw(uuid, uuid, uuid, text);
DROP FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean, text,
    text);
{functions}
REVOKE ALL ON FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean,
    text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric,
    boolean, text) TO api_app;
DROP FUNCTION strategy_config_timeframe(text);
ALTER TABLE config_approvals
    DROP COLUMN withdrawal_assertion_hash, DROP COLUMN withdrawn_by, DROP COLUMN withdrawn_at;
ALTER TABLE strategy_configs DROP COLUMN timeframe;
"""


def _as_in_0014(name: str) -> str:
    """The function as migration 0014 created it, replacing the present one."""
    path = Path(__file__).with_name("0014_strategy_config.py")
    spec = importlib.util.spec_from_file_location("migration_0014", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("migration 0014 is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    start = module.UPGRADE.index(f"CREATE FUNCTION {name}(")
    end = module.UPGRADE.index("$$;", start) + len("$$;")
    return str(module.UPGRADE[start:end]).replace(
        "CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1
    )


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(CHECK)
    names = ("propose", "in_force", "approve")
    functions = "\n".join(_as_in_0014(f"strategy_config_{name}") for name in names)
    op.execute(DOWNGRADE.format(functions=functions))
