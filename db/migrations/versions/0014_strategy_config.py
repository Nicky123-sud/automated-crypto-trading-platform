"""Owner-approved strategy configurations with a 24-hour delay on risk increases (S3-09a, #55).

- ``strategy_configs``: one row per proposed configuration of one strategy for one account
  (ADR-012): pairs (A30 only), allocation (a fraction of equity, above 0 and at most 1), params
  (a JSON object of Decimal strings), the server-computed ``risk_increasing`` flag and the SHA-256
  of the canonical configuration (``config_hash``). ``version`` counts up per account and strategy.
- ``config_approvals``: at most one approval per configuration, in the same account (a composite
  foreign key), with the approver, ``approved_at``, ``effective_at`` (24 hours later for a risk
  increase, immediately otherwise; both from the database clock), the hash of the hardware-key
  assertion's payload, ``cancelled_at``, ``baseline_config_id`` (the configuration in force when
  it was approved) and ``superseded_at`` / ``superseded_by``.

**The configuration in force** has one definition, ``strategy_config_in_force(account, strategy,
at)``, used by the approval baseline, the API and the engine loader. Approvals are taken in the
order they take effect; one takes over only if it is not cancelled or superseded, its baseline is
still the configuration in force, and (for a delayed risk increase) it still passes today's
validation (``strategy_config_valid``, kept equal to the API's rules by a parity test). Otherwise it
is void and the previous configuration stays in force. "The latest effective_at wins" is gone: an
older pending increase can never take effect after a newer change (second review of #197).

Both tables have forced row-level security per account. **No role gets INSERT, UPDATE or DELETE**:
every write is one ``SECURITY DEFINER`` function that re-checks that the actor is the session
user and an active owner of the session's account (SQLSTATE 42501 otherwise):

- ``strategy_config_propose(actor, account, strategy, params, pairs, allocation, risk_increasing,
  config_hash)``: the next version;
- ``strategy_config_approve(actor, account, config, config_hash, assertion_hash)``: refuses a hash
  that is not the stored one (the approval is bound to the exact content). It decides
  ``risk_increasing`` again at approval, against the configuration in force then (the stricter of
  the proposal's flag and the new comparison, ``strategy_config_increases``), so a stale proposal
  cannot skip the 24-hour delay; a risk-increasing approval is refused while the account or the
  platform is halted. Every other pending approval of the same strategy is superseded (a
  ``risk_events`` row each; the API writes the audit rows); a superseded configuration cannot be
  approved again (a new proposal is needed);
- ``strategy_config_cancel(actor, account, config)``: only while the approval is not yet effective
  and not superseded.

``api_app`` gets EXECUTE on the three functions and SELECT on both tables (its own account
only); ``trading_app`` gets SELECT (the engine loader). Both get EXECUTE on the two security-invoker
readers, ``strategy_config_in_force`` and ``strategy_config_valid``. Risk limits are not stored here
(``config/risk.toml``).

Revision ID: 0014
Revises: 0013 (S4-07a)
Create Date: 2026-12-09
"""

from __future__ import annotations

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE strategy_configs (
    id               UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id       UUID        NOT NULL REFERENCES accounts (id),
    strategy         TEXT        NOT NULL CHECK (strategy ~ '^[a-z][a-z0-9_]{0,63}$'),
    version          INTEGER     NOT NULL CHECK (version >= 1),
    params           JSONB       NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(params) = 'object'),
    pairs            TEXT[]      NOT NULL
                                 CHECK (cardinality(pairs) >= 1
                                        AND pairs <@ ARRAY['BTC/USDT', 'ETH/USDT', 'BNB/USDT']),
    allocation       NUMERIC     NOT NULL CHECK (allocation > 0 AND allocation <= 1),
    risk_increasing  BOOLEAN     NOT NULL,
    config_hash      TEXT        NOT NULL CHECK (config_hash ~ '^[0-9a-f]{64}$'),
    created_by       UUID        NOT NULL REFERENCES users (id),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (account_id, strategy, version),
    UNIQUE (id, account_id)
);
COMMENT ON TABLE strategy_configs IS
    'S3-09a: proposed strategy configurations per account; written only by strategy_config_*';

CREATE TABLE config_approvals (
    id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id      UUID        NOT NULL,
    config_id       UUID        NOT NULL UNIQUE,
    approved_by     UUID        NOT NULL REFERENCES users (id),
    approved_at     TIMESTAMPTZ NOT NULL,
    effective_at    TIMESTAMPTZ NOT NULL,
    assertion_hash  TEXT        NOT NULL CHECK (assertion_hash ~ '^[0-9a-f]{64}$'),
    cancelled_at    TIMESTAMPTZ,
    cancelled_by    UUID        REFERENCES users (id),
    -- The configuration in force when this one was approved (NULL: cash). At effective_at it
    -- takes over only if that is still the configuration in force (strategy_config_in_force).
    baseline_config_id UUID,
    -- Set when a newer approval of the same strategy is made while this one is still pending: a
    -- superseded approval never takes effect and cannot be approved again.
    superseded_at   TIMESTAMPTZ,
    superseded_by   UUID,
    FOREIGN KEY (config_id, account_id) REFERENCES strategy_configs (id, account_id),
    FOREIGN KEY (baseline_config_id, account_id) REFERENCES strategy_configs (id, account_id),
    FOREIGN KEY (superseded_by, account_id) REFERENCES strategy_configs (id, account_id),
    CHECK (effective_at >= approved_at),
    CHECK ((cancelled_at IS NULL) = (cancelled_by IS NULL)),
    CHECK (cancelled_at IS NULL OR cancelled_at < effective_at),
    CHECK ((superseded_at IS NULL) = (superseded_by IS NULL)),
    CHECK (superseded_at IS NULL OR superseded_at < effective_at),
    CHECK (cancelled_at IS NULL OR superseded_at IS NULL),
    CHECK (baseline_config_id IS DISTINCT FROM config_id),
    CHECK (superseded_by IS DISTINCT FROM config_id)
);
CREATE INDEX config_approvals_effective ON config_approvals (account_id, effective_at);

ALTER TABLE strategy_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE strategy_configs FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON strategy_configs
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());
ALTER TABLE config_approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE config_approvals FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON config_approvals
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());

-- Who may act: the signed-in, active owner of the session's account, re-read on every call.
CREATE FUNCTION strategy_config_require_owner(actor uuid, account uuid) RETURNS void
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF strategy_config_require_owner.actor IS NULL
       OR strategy_config_require_owner.actor IS DISTINCT FROM public.app_user_id()
       OR strategy_config_require_owner.account IS NULL
       OR strategy_config_require_owner.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'actor and account must be the session user and account';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.account_memberships m
          JOIN public.users u ON u.id = m.user_id
          JOIN public.accounts a ON a.id = m.account_id
         WHERE m.account_id = strategy_config_require_owner.account
           AND m.user_id = strategy_config_require_owner.actor
           AND m.role = 'account_owner'
           AND u.disabled_at IS NULL
           AND a.status = 'active'
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'account owner only';
    END IF;
END
$$;
REVOKE ALL ON FUNCTION strategy_config_require_owner(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION strategy_config_propose(
    actor uuid, account uuid, strategy text, params jsonb, pairs text[], allocation numeric,
    risk_increasing boolean, config_hash text
) RETURNS TABLE (config_id uuid, version integer)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    next_version INTEGER;
BEGIN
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
         created_by)
    VALUES (strategy_config_propose.account, strategy_config_propose.strategy, next_version,
            strategy_config_propose.params, strategy_config_propose.pairs,
            strategy_config_propose.allocation, strategy_config_propose.risk_increasing,
            strategy_config_propose.config_hash, strategy_config_propose.actor)
    RETURNING c.id, c.version;
END
$$;

-- Is `proposed` riskier than `current` (the configuration in force)? The same rule as
-- tradeapi.strategies.classify.risk_increasing: nothing in force, a new pair, a larger allocation,
-- a wider stop_distance, or any other parameter added, removed or changed.
CREATE FUNCTION strategy_config_increases(
    new_pairs text[], new_allocation numeric, new_params jsonb,
    cur_pairs text[], cur_allocation numeric, cur_params jsonb
) RETURNS boolean
    LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$
    SELECT cur_pairs IS NULL
        OR NOT (new_pairs <@ cur_pairs)
        OR new_allocation > cur_allocation
        OR EXISTS (
            SELECT 1
              FROM (SELECT jsonb_object_keys(new_params)
                    UNION SELECT jsonb_object_keys(cur_params)) AS k (key)
             WHERE NOT (new_params ? k.key) OR NOT (cur_params ? k.key)
                OR CASE WHEN k.key = 'stop_distance'
                        THEN (new_params ->> k.key)::numeric > (cur_params ->> k.key)::numeric
                        ELSE (new_params ->> k.key)::numeric <> (cur_params ->> k.key)::numeric
                   END)
$$;
REVOKE ALL ON FUNCTION strategy_config_increases(text[], numeric, jsonb, text[], numeric, jsonb)
    FROM PUBLIC;

-- Today's validation, the same rules as tradeapi.strategies.classify.content (a parity test keeps
-- them equal): 1 to 3 distinct A30 pairs, 0 < allocation <= 1, at most 40 snake_case parameters,
-- none named like a risk limit, each a Decimal string, and stop_distance above 0.
CREATE FUNCTION strategy_config_valid(pairs text[], allocation numeric, params jsonb)
    RETURNS boolean
    LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$
    SELECT pairs IS NOT NULL AND allocation IS NOT NULL AND params IS NOT NULL
       AND cardinality(pairs) >= 1
       AND pairs <@ ARRAY['BTC/USDT', 'ETH/USDT', 'BNB/USDT']
       AND cardinality(pairs) = (SELECT count(DISTINCT p) FROM unnest(pairs) AS u (p))
       AND allocation > 0 AND allocation <= 1 AND scale(allocation) <= 18
       AND jsonb_typeof(params) = 'object'
       AND (SELECT count(*) FROM jsonb_object_keys(params)) <= 40
       AND NOT EXISTS (
           SELECT 1 FROM jsonb_each(params) AS e (key, value)
            WHERE e.key !~ '^[a-z][a-z0-9_]{0,39}$'
               OR e.key IN ('risk_per_trade', 'max_drawdown', 'daily_loss', 'daily_loss_limit',
                            'capital_floor', 'max_exposure', 'leverage')
               OR jsonb_typeof(e.value) <> 'string'
               OR (e.value #>> '{}') !~ '^-?\d{1,20}(\.\d{1,18})?$')
       AND (NOT (params ? 'stop_distance')
            OR (jsonb_typeof(params -> 'stop_distance') = 'string'
                AND (params ->> 'stop_distance') ~ '^-?\d{1,20}(\.\d{1,18})?$'
                AND (params ->> 'stop_distance')::numeric > 0))
$$;

-- The configuration in force for one account and strategy at `at` (NULL: cash). The only reader
-- of "in force": the API (store.effective), the approval baseline and the engine loader all call
-- it. Approvals are taken in the order they take effect; one takes over only if
--   - it is not cancelled and not superseded,
--   - its baseline (the configuration in force when it was approved) is still the one in force,
--   - and, for a delayed approval (a risk increase), it still passes today's validation.
-- Otherwise it is void and the configuration before it stays in force. So an old approval can
-- never become active after a newer change, and nothing restores higher risk without a fresh
-- proposal, approval and 24-hour delay. Security invoker: row-level security applies to the
-- caller (the session's account only).
CREATE FUNCTION strategy_config_in_force(account uuid, strategy text, at timestamptz)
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
        SELECT a.config_id, a.baseline_config_id, a.approved_at, a.effective_at,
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
    END LOOP;
    RETURN current_id;
END
$$;

-- result: approved | not_found | hash_mismatch | already_approved | superseded | halted
-- Revalidated at approval, never trusted from the proposal (review of #197): under the same lock
-- as strategy_config_propose, the configuration is compared with the one in force NOW
-- (strategy_config_in_force, stored as baseline_config_id), and it is risk-increasing if it was at
-- proposal OR is now (the stricter of the two). A risk-increasing approval is refused while the
-- account or the platform is halted, or if the halt row is missing.
-- Second review of #197: every other approval of the same strategy that is still pending is
-- superseded by this one (superseded_at, superseded_by, a risk_events row; the API writes the
-- audit rows from the returned ids), so an older increase can never take effect after a newer
-- change. A superseded configuration cannot be approved again: it needs a new proposal.
CREATE FUNCTION strategy_config_approve(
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
    SELECT c.pairs, c.allocation, c.params INTO cur_pairs, cur_allocation, cur_params
      FROM public.strategy_configs c
     WHERE c.id = baseline AND c.account_id = strategy_config_approve.account;
    increasing := target.risk_increasing
        OR coalesce(public.strategy_config_increases(target.pairs, target.allocation,
                                                     target.params, cur_pairs, cur_allocation,
                                                     cur_params), true);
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

-- result: cancelled | not_found | not_approved | already_effective | already_cancelled
--         | already_superseded
CREATE FUNCTION strategy_config_cancel(actor uuid, account uuid, config uuid) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    approval public.config_approvals%ROWTYPE;
BEGIN
    PERFORM public.strategy_config_require_owner(strategy_config_cancel.actor,
                                                 strategy_config_cancel.account);
    IF NOT EXISTS (SELECT 1 FROM public.strategy_configs c
                    WHERE c.id = strategy_config_cancel.config
                      AND c.account_id = strategy_config_cancel.account) THEN
        RETURN 'not_found';
    END IF;
    SELECT * INTO approval FROM public.config_approvals a
     WHERE a.config_id = strategy_config_cancel.config FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'not_approved';
    END IF;
    IF approval.cancelled_at IS NOT NULL THEN
        RETURN 'already_cancelled';
    END IF;
    IF approval.superseded_at IS NOT NULL THEN
        RETURN 'already_superseded';
    END IF;
    IF approval.effective_at <= now() THEN
        RETURN 'already_effective';
    END IF;
    UPDATE public.config_approvals
       SET cancelled_at = now(), cancelled_by = strategy_config_cancel.actor
     WHERE id = approval.id;
    RETURN 'cancelled';
END
$$;

REVOKE ALL ON strategy_configs, config_approvals FROM PUBLIC;
GRANT SELECT ON strategy_configs, config_approvals TO api_app, trading_app;
REVOKE ALL ON FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean,
    text) FROM PUBLIC;
REVOKE ALL ON FUNCTION strategy_config_approve(uuid, uuid, uuid, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION strategy_config_cancel(uuid, uuid, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric,
    boolean, text) TO api_app;
GRANT EXECUTE ON FUNCTION strategy_config_approve(uuid, uuid, uuid, text, text) TO api_app;
GRANT EXECUTE ON FUNCTION strategy_config_cancel(uuid, uuid, uuid) TO api_app;
-- The two readers of "in force" (security invoker: row-level security still confines them).
REVOKE ALL ON FUNCTION strategy_config_valid(text[], numeric, jsonb) FROM PUBLIC;
REVOKE ALL ON FUNCTION strategy_config_in_force(uuid, text, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION strategy_config_valid(text[], numeric, jsonb) TO api_app, trading_app;
GRANT EXECUTE ON FUNCTION strategy_config_in_force(uuid, text, timestamptz)
    TO api_app, trading_app;
"""

DOWNGRADE = r"""
DROP FUNCTION strategy_config_cancel(uuid, uuid, uuid);
DROP FUNCTION strategy_config_approve(uuid, uuid, uuid, text, text);
DROP FUNCTION strategy_config_in_force(uuid, text, timestamptz);
DROP FUNCTION strategy_config_valid(text[], numeric, jsonb);
DROP FUNCTION strategy_config_increases(text[], numeric, jsonb, text[], numeric, jsonb);
DROP FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean, text);
DROP FUNCTION strategy_config_require_owner(uuid, uuid);
DROP TABLE config_approvals;
DROP TABLE strategy_configs;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
