"""Each account's own risk limits, never looser than the platform's (TD-67, #447; ADR-012, A76).

``account_risk_limits``: one row per choice of the three limits (risk per trade, daily loss,
drawdown), numbered per account. Check constraints refuse a value above 0.5%, 2% or 10%, whoever
writes it. Every account has a first row with the platform's values: the existing accounts from
here, a new one from a trigger, as for ``halt_state``. So an account without a row is unreadable,
never "no limit chosen".

- ``account_risk_limits_in_force(account, at)``: the one definition of "in force", used by the risk
  service and by the change below. The newest row that has taken effect and was neither cancelled
  nor replaced. Security invoker: row-level security confines the caller to its own account, and
  another account's scope reads nothing.
- ``account_risk_limits_set(actor, account, ..., assertion_hash)``: compared with the values in
  force, under one lock per account. No value looser: in force at once. Any value looser: the
  whole change waits 24 hours, and is refused while the account or the platform is halted. A
  waiting change is replaced by a newer one. ``result``: ``set``, ``waiting`` or ``halted``.
- ``account_risk_limits_cancel(actor, account, change)``: a change that still waits. ``cancelled``,
  ``not_found``, ``already_effective``, ``already_cancelled`` or ``already_replaced``.

Both are for the signed-in, active owner of the session's account only (SQLSTATE 42501 otherwise)
and write the audit log in the same transaction. Times come from the database clock, read after
the lock, so that two changes at once cannot take effect in the wrong order.

Forced row-level security. No role may INSERT, UPDATE or DELETE. The capital floor in
``capital_floor_state`` is not touched: a stricter drawdown counts at decision time only.

The downgrade drops the table: the platform's values then apply to everyone again.

Revision ID: 0045
Revises: 0046
Create Date: 2026-12-28
"""

from __future__ import annotations

from alembic import op

revision = "0045"
down_revision = "0046"
branch_labels = None
depends_on = None

UPGRADE = """
CREATE TABLE account_risk_limits (
    id               UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id       UUID        NOT NULL REFERENCES accounts (id),
    version          INTEGER     NOT NULL CHECK (version >= 1),
    risk_per_trade   NUMERIC     NOT NULL CHECK (risk_per_trade > 0 AND risk_per_trade <= 0.005),
    daily_loss_limit NUMERIC     NOT NULL
                                 CHECK (daily_loss_limit > 0 AND daily_loss_limit <= 0.02),
    max_drawdown     NUMERIC     NOT NULL CHECK (max_drawdown > 0 AND max_drawdown <= 0.10),
    set_by           UUID        REFERENCES users (id),
    set_at           TIMESTAMPTZ NOT NULL,
    effective_at     TIMESTAMPTZ NOT NULL,
    assertion_hash   TEXT        CHECK (assertion_hash ~ '^[0-9a-f]{64}$'),
    cancelled_at     TIMESTAMPTZ,
    cancelled_by     UUID        REFERENCES users (id),
    replaced_at      TIMESTAMPTZ,
    UNIQUE (account_id, version),
    CHECK (scale(risk_per_trade) <= 6 AND scale(daily_loss_limit) <= 6
           AND scale(max_drawdown) <= 6),
    -- Only an account's first row, the platform's values, was chosen by nobody.
    CHECK ((version = 1) = (set_by IS NULL) AND (version = 1) = (assertion_hash IS NULL)),
    CHECK (effective_at IN (set_at, set_at + interval '24 hours')),
    CHECK ((cancelled_at IS NULL) = (cancelled_by IS NULL)),
    CHECK (cancelled_at IS NULL OR cancelled_at < effective_at),
    CHECK (replaced_at IS NULL OR replaced_at < effective_at),
    CHECK (cancelled_at IS NULL OR replaced_at IS NULL)
);
COMMENT ON TABLE account_risk_limits IS
    'TD-67: the risk limits each account chose; written only by account_risk_limits_*';

INSERT INTO account_risk_limits
    (account_id, version, risk_per_trade, daily_loss_limit, max_drawdown, set_at, effective_at)
SELECT a.id, 1, 0.005, 0.02, 0.10, now(), now() FROM accounts a;

ALTER TABLE account_risk_limits ENABLE ROW LEVEL SECURITY;
ALTER TABLE account_risk_limits FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON account_risk_limits
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());

-- As account_halt_row (0002): whoever inserts the account, in the new account's scope.
CREATE FUNCTION account_risk_limits_row() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous TEXT := current_setting('app.account_id', true);
BEGIN
    PERFORM set_config('app.account_id', NEW.id::text, true);
    INSERT INTO public.account_risk_limits
        (account_id, version, risk_per_trade, daily_loss_limit, max_drawdown, set_at, effective_at)
    VALUES (NEW.id, 1, 0.005, 0.02, 0.10, now(), now());
    PERFORM set_config('app.account_id', coalesce(previous, ''), true);
    RETURN NEW;
END
$$;
REVOKE ALL ON FUNCTION account_risk_limits_row() FROM PUBLIC;
CREATE TRIGGER account_risk_limits_row AFTER INSERT ON accounts
    FOR EACH ROW EXECUTE FUNCTION account_risk_limits_row();

CREATE FUNCTION account_risk_limits_in_force(account uuid, at timestamptz)
    RETURNS TABLE (version integer, risk_per_trade numeric, daily_loss_limit numeric,
                   max_drawdown numeric)
    LANGUAGE sql STABLE SET search_path = pg_catalog, public, pg_temp AS $$
    SELECT l.version, l.risk_per_trade, l.daily_loss_limit, l.max_drawdown
      FROM public.account_risk_limits l
     WHERE l.account_id = account_risk_limits_in_force.account
       AND l.effective_at <= account_risk_limits_in_force.at
       AND l.cancelled_at IS NULL
       AND l.replaced_at IS NULL
     ORDER BY l.version DESC
     LIMIT 1
$$;

CREATE FUNCTION account_risk_limits_set(
    actor uuid, account uuid, risk_per_trade numeric, daily_loss_limit numeric,
    max_drawdown numeric, assertion_hash text
) RETURNS TABLE (result text, version integer, effective_at timestamptz)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
#variable_conflict use_column
DECLARE
    current_values RECORD;
    looser BOOLEAN;
    halted_now BOOLEAN;
    halt_rows BIGINT;
    previous_scope TEXT := current_setting('app.scope', true);
    now_at TIMESTAMPTZ;
    takes_effect TIMESTAMPTZ;
    next_version INTEGER;
BEGIN
    PERFORM public.strategy_config_require_owner(account_risk_limits_set.actor,
                                                 account_risk_limits_set.account);
    PERFORM pg_advisory_xact_lock(hashtextextended(
        account_risk_limits_set.account::text || '/risk_limits', 0));
    now_at := clock_timestamp();
    SELECT * INTO STRICT current_values
      FROM public.account_risk_limits_in_force(account_risk_limits_set.account, now_at);
    looser := account_risk_limits_set.risk_per_trade > current_values.risk_per_trade
           OR account_risk_limits_set.daily_loss_limit > current_values.daily_loss_limit
           OR account_risk_limits_set.max_drawdown > current_values.max_drawdown;
    IF looser THEN
        -- The platform row is visible only in platform scope (0002); restored straight after.
        PERFORM set_config('app.scope', 'platform', true);
        SELECT count(*), coalesce(bool_or(h.halted), true) INTO halt_rows, halted_now
          FROM public.halt_state h
         WHERE h.account_id = account_risk_limits_set.account OR h.account_id IS NULL;
        PERFORM set_config('app.scope', coalesce(previous_scope, ''), true);
        IF halted_now OR halt_rows <> 2 THEN
            RETURN QUERY SELECT 'halted'::text, NULL::integer, NULL::timestamptz;
            RETURN;
        END IF;
    END IF;
    takes_effect := CASE WHEN looser THEN now_at + interval '24 hours' ELSE now_at END;
    UPDATE public.account_risk_limits l SET replaced_at = now_at
     WHERE l.account_id = account_risk_limits_set.account
       AND l.effective_at > now_at
       AND l.cancelled_at IS NULL
       AND l.replaced_at IS NULL;
    SELECT max(l.version) + 1 INTO next_version FROM public.account_risk_limits l
     WHERE l.account_id = account_risk_limits_set.account;
    INSERT INTO public.account_risk_limits
        (account_id, version, risk_per_trade, daily_loss_limit, max_drawdown, set_by, set_at,
         effective_at, assertion_hash)
    VALUES (account_risk_limits_set.account, next_version, account_risk_limits_set.risk_per_trade,
            account_risk_limits_set.daily_loss_limit, account_risk_limits_set.max_drawdown,
            account_risk_limits_set.actor, now_at, takes_effect,
            account_risk_limits_set.assertion_hash);
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (account_risk_limits_set.account, 'account owner', 'risk.limits.changed',
            account_risk_limits_set.actor,
            jsonb_build_object('version', next_version,
                               'risk_per_trade', account_risk_limits_set.risk_per_trade::text,
                               'daily_loss_limit', account_risk_limits_set.daily_loss_limit::text,
                               'max_drawdown', account_risk_limits_set.max_drawdown::text,
                               'effective_at', takes_effect));
    RETURN QUERY SELECT CASE WHEN looser THEN 'waiting' ELSE 'set' END, next_version, takes_effect;
END
$$;

CREATE FUNCTION account_risk_limits_cancel(actor uuid, account uuid, change uuid) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    waiting public.account_risk_limits%ROWTYPE;
    now_at TIMESTAMPTZ;
BEGIN
    PERFORM public.strategy_config_require_owner(account_risk_limits_cancel.actor,
                                                 account_risk_limits_cancel.account);
    PERFORM pg_advisory_xact_lock(hashtextextended(
        account_risk_limits_cancel.account::text || '/risk_limits', 0));
    now_at := clock_timestamp();
    SELECT * INTO waiting FROM public.account_risk_limits l
     WHERE l.id = account_risk_limits_cancel.change
       AND l.account_id = account_risk_limits_cancel.account;
    IF NOT FOUND THEN
        RETURN 'not_found';
    ELSIF waiting.cancelled_at IS NOT NULL THEN
        RETURN 'already_cancelled';
    ELSIF waiting.replaced_at IS NOT NULL THEN
        RETURN 'already_replaced';
    ELSIF waiting.effective_at <= now_at THEN
        RETURN 'already_effective';
    END IF;
    UPDATE public.account_risk_limits
       SET cancelled_at = now_at, cancelled_by = account_risk_limits_cancel.actor
     WHERE id = waiting.id;
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (account_risk_limits_cancel.account, 'account owner', 'risk.limits.cancelled',
            account_risk_limits_cancel.actor, jsonb_build_object('version', waiting.version));
    RETURN 'cancelled';
END
$$;

REVOKE ALL ON account_risk_limits FROM PUBLIC;
GRANT SELECT ON account_risk_limits TO api_app, risk_app;
REVOKE ALL ON FUNCTION account_risk_limits_in_force(uuid, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_risk_limits_set(uuid, uuid, numeric, numeric, numeric, text)
    FROM PUBLIC;
REVOKE ALL ON FUNCTION account_risk_limits_cancel(uuid, uuid, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION account_risk_limits_in_force(uuid, timestamptz) TO api_app, risk_app;
GRANT EXECUTE ON FUNCTION account_risk_limits_set(uuid, uuid, numeric, numeric, numeric, text)
    TO api_app;
GRANT EXECUTE ON FUNCTION account_risk_limits_cancel(uuid, uuid, uuid) TO api_app;
"""

DOWNGRADE = """
DROP FUNCTION account_risk_limits_cancel(uuid, uuid, uuid);
DROP FUNCTION account_risk_limits_set(uuid, uuid, numeric, numeric, numeric, text);
DROP FUNCTION account_risk_limits_in_force(uuid, timestamptz);
DROP TRIGGER account_risk_limits_row ON accounts;
DROP FUNCTION account_risk_limits_row();
DROP TABLE account_risk_limits;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
