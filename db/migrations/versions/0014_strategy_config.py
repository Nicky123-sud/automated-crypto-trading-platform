"""Owner-approved strategy configurations with a 24-hour delay on risk increases (S3-09a, #55).

- ``strategy_configs``: one row per proposed configuration of one strategy for one account
  (ADR-012): pairs (A30 only), allocation (a fraction of equity, above 0 and at most 1), params
  (a JSON object of Decimal strings), the server-computed ``risk_increasing`` flag and the SHA-256
  of the canonical configuration (``config_hash``). ``version`` counts up per account and strategy.
- ``config_approvals``: at most one approval per configuration, in the same account (a composite
  foreign key), with the approver, ``approved_at``, ``effective_at`` (24 hours later for a risk
  increase, immediately otherwise; both from the database clock), the hash of the hardware-key
  assertion's payload, and ``cancelled_at``.

Both tables have forced row-level security per account. **No role gets INSERT, UPDATE or DELETE**:
every write is one ``SECURITY DEFINER`` function that re-checks that the actor is the session
user and an active owner of the session's account (SQLSTATE 42501 otherwise):

- ``strategy_config_propose(actor, account, strategy, params, pairs, allocation, risk_increasing,
  config_hash)``: the next version;
- ``strategy_config_approve(actor, account, config, config_hash, assertion_hash)``: refuses a hash
  that is not the stored one (the approval is bound to the exact content);
- ``strategy_config_cancel(actor, account, config)``: only while the approval is not yet effective.

``api_app`` gets EXECUTE on the three functions and SELECT on both tables (its own account
only); ``trading_app`` gets SELECT (the engine loader). Risk limits are not stored here
(``config/risk.toml``).

Revision ID: 0014
Revises: 0012 (0013 once S4-07a, PR #193, is merged before this branch)
Create Date: 2026-12-09
"""

from __future__ import annotations

from alembic import op

revision = "0014"
down_revision = "0012"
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
    FOREIGN KEY (config_id, account_id) REFERENCES strategy_configs (id, account_id),
    CHECK (effective_at >= approved_at),
    CHECK ((cancelled_at IS NULL) = (cancelled_by IS NULL)),
    CHECK (cancelled_at IS NULL OR cancelled_at < effective_at)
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

-- result: approved | not_found | hash_mismatch | already_approved
CREATE FUNCTION strategy_config_approve(
    actor uuid, account uuid, config uuid, config_hash text, assertion_hash text
) RETURNS TABLE (result text, approved_at timestamptz, effective_at timestamptz)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    row_hash TEXT;
    increasing BOOLEAN;
    now_at TIMESTAMPTZ := now();
    takes_effect TIMESTAMPTZ;
BEGIN
    PERFORM public.strategy_config_require_owner(strategy_config_approve.actor,
                                                 strategy_config_approve.account);
    SELECT c.config_hash, c.risk_increasing INTO row_hash, increasing
      FROM public.strategy_configs c
     WHERE c.id = strategy_config_approve.config
       AND c.account_id = strategy_config_approve.account
       FOR UPDATE;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::text, NULL::timestamptz, NULL::timestamptz;
        RETURN;
    END IF;
    IF row_hash IS DISTINCT FROM strategy_config_approve.config_hash THEN
        RETURN QUERY SELECT 'hash_mismatch'::text, NULL::timestamptz, NULL::timestamptz;
        RETURN;
    END IF;
    IF EXISTS (SELECT 1 FROM public.config_approvals a
                WHERE a.config_id = strategy_config_approve.config) THEN
        RETURN QUERY SELECT 'already_approved'::text, NULL::timestamptz, NULL::timestamptz;
        RETURN;
    END IF;
    takes_effect := CASE WHEN increasing THEN now_at + interval '24 hours' ELSE now_at END;
    INSERT INTO public.config_approvals
        (account_id, config_id, approved_by, approved_at, effective_at, assertion_hash)
    VALUES (strategy_config_approve.account, strategy_config_approve.config,
            strategy_config_approve.actor, now_at, takes_effect,
            strategy_config_approve.assertion_hash);
    RETURN QUERY SELECT 'approved'::text, now_at, takes_effect;
END
$$;

-- result: cancelled | not_found | not_approved | already_effective | already_cancelled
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
"""

DOWNGRADE = r"""
DROP FUNCTION strategy_config_cancel(uuid, uuid, uuid);
DROP FUNCTION strategy_config_approve(uuid, uuid, uuid, text, text);
DROP FUNCTION strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean, text);
DROP FUNCTION strategy_config_require_owner(uuid, uuid);
DROP TABLE config_approvals;
DROP TABLE strategy_configs;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
