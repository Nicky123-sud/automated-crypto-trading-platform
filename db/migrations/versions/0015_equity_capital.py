"""Equity snapshots, starting capital and the capital floor (S4-03, #61; FR-22, FR-23, A4, A5).

- ``equity_snapshots``: per account, ``kind`` ``start_of_day`` (at most one per UTC day, A44) or
  ``periodic``; ``equity`` NUMERIC (never negative), ``taken_at`` timestamptz, ``trading_day`` (the
  UTC date of ``taken_at``) and a ``source`` label (``testnet`` or ``simulated``; never live).
- ``capital_floor_state``: one row per account. ``starting_capital`` (C0) is set once by the
  platform owner; ``floor`` starts at C0 x 0.90 (the 10% ceiling, A4) and **never decreases**:
  a trigger refuses an UPDATE that lowers ``floor`` or ``high_water_equity`` or changes C0
  (lowering a floor is the capital-change procedure, S9-01, not this table). The upward-only
  ratchet (A45) is off by default: ``ratchet_enabled``, ``ratchet_fraction`` (0 < f <= 0.10).

Writes go through ``SECURITY DEFINER`` functions only:

- ``capital_set_starting(actor, account, amount, label)`` (``api_app``; platform owner): sets C0
  once (``set`` or ``already_set``), audited ``capital.starting.set``;
- ``capital_set_ratchet(actor, account, enabled, fraction)`` (``api_app``; platform owner):
  enables or disables the ratchet; never lowers the stored floor; audited ``capital.ratchet.set``;
- ``capital_observe(account, equity)`` (``risk_app``; the session's account only): raises the
  high-water equity and, with the ratchet on, the floor to ``high_water x (1 - fraction)`` if that
  is higher; a raise is recorded in ``risk_events`` (``floor_raised``).

Forced RLS on both tables (per account). ``risk_app``: SELECT and INSERT on ``equity_snapshots``,
SELECT on ``capital_floor_state``; ``api_app``: SELECT on both.

Revision ID: 0015
Revises: 0014 (S3-09a, merged as ac77dd7; first written against 0013, repointed in batch 8b)
Create Date: 2026-12-10
"""

from __future__ import annotations

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE equity_snapshots (
    id           BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id   UUID        NOT NULL REFERENCES accounts (id),
    kind         TEXT        NOT NULL CHECK (kind IN ('start_of_day', 'periodic')),
    equity       NUMERIC     NOT NULL CHECK (equity >= 0),
    taken_at     TIMESTAMPTZ NOT NULL,
    trading_day  DATE        NOT NULL,
    source       TEXT        NOT NULL CHECK (source IN ('testnet', 'simulated')),
    CHECK (trading_day = (taken_at AT TIME ZONE 'UTC')::date)
);
CREATE UNIQUE INDEX equity_snapshots_one_start_of_day
    ON equity_snapshots (account_id, trading_day) WHERE kind = 'start_of_day';
CREATE INDEX equity_snapshots_latest ON equity_snapshots (account_id, kind, taken_at DESC);
COMMENT ON TABLE equity_snapshots IS
    'S4-03: equity per account, start of the UTC day (A44) and periodic; Decimal, never live';

CREATE TABLE capital_floor_state (
    account_id         UUID        PRIMARY KEY REFERENCES accounts (id),
    starting_capital   NUMERIC     NOT NULL CHECK (starting_capital > 0),
    label              TEXT        NOT NULL CHECK (label IN ('testnet', 'simulated')),
    floor              NUMERIC     NOT NULL,
    high_water_equity  NUMERIC     NOT NULL CHECK (high_water_equity >= 0),
    ratchet_enabled    BOOLEAN     NOT NULL DEFAULT FALSE,
    ratchet_fraction   NUMERIC     CHECK (ratchet_fraction > 0 AND ratchet_fraction <= 0.10),
    set_by             UUID        NOT NULL REFERENCES users (id),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (floor >= starting_capital * 0.90),
    CHECK (NOT ratchet_enabled OR ratchet_fraction IS NOT NULL)
);
COMMENT ON TABLE capital_floor_state IS
    'S4-03: C0 and the capital floor per account; the floor never decreases (trigger)';

CREATE FUNCTION capital_floor_guard() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF NEW.floor < OLD.floor THEN
        RAISE EXCEPTION USING ERRCODE = '23514',
            MESSAGE = 'the capital floor never decreases (S9-01 is the capital-change procedure)';
    END IF;
    IF NEW.high_water_equity < OLD.high_water_equity THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'the high-water equity never decreases';
    END IF;
    IF NEW.starting_capital IS DISTINCT FROM OLD.starting_capital THEN
        RAISE EXCEPTION USING ERRCODE = '23514',
            MESSAGE = 'starting capital is set once (S9-01 is the capital-change procedure)';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER capital_floor_guard BEFORE UPDATE ON capital_floor_state
    FOR EACH ROW EXECUTE FUNCTION capital_floor_guard();
CREATE FUNCTION capital_floor_no_delete() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'capital floor rows are never deleted';
END
$$;
CREATE TRIGGER capital_floor_no_delete BEFORE DELETE ON capital_floor_state
    FOR EACH ROW EXECUTE FUNCTION capital_floor_no_delete();

ALTER TABLE equity_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE equity_snapshots FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON equity_snapshots
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());
ALTER TABLE capital_floor_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE capital_floor_state FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON capital_floor_state
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());

-- result: set | already_set
CREATE FUNCTION capital_set_starting(actor uuid, account uuid, amount numeric, label text)
    RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous_account TEXT := current_setting('app.account_id', true);
BEGIN
    PERFORM public.app_require_platform_owner(capital_set_starting.actor);
    IF NOT EXISTS (SELECT 1 FROM public.accounts a WHERE a.id = capital_set_starting.account) THEN
        RAISE EXCEPTION USING ERRCODE = '42704', MESSAGE = 'no such account';
    END IF;
    PERFORM set_config('app.account_id', capital_set_starting.account::text, true);
    IF EXISTS (SELECT 1 FROM public.capital_floor_state c
                WHERE c.account_id = capital_set_starting.account) THEN
        PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
        RETURN 'already_set';
    END IF;
    INSERT INTO public.capital_floor_state
        (account_id, starting_capital, label, floor, high_water_equity, set_by)
    VALUES (capital_set_starting.account, capital_set_starting.amount, capital_set_starting.label,
            capital_set_starting.amount * 0.90, capital_set_starting.amount,
            capital_set_starting.actor);
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (capital_set_starting.account, 'platform owner', 'capital.starting.set',
            capital_set_starting.actor,
            jsonb_build_object('starting_capital', capital_set_starting.amount::text,
                               'label', capital_set_starting.label));
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
    RETURN 'set';
END
$$;

-- result: set | no_starting_capital
CREATE FUNCTION capital_set_ratchet(actor uuid, account uuid, enabled boolean, fraction numeric)
    RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous_account TEXT := current_setting('app.account_id', true);
BEGIN
    PERFORM public.app_require_platform_owner(capital_set_ratchet.actor);
    PERFORM set_config('app.account_id', capital_set_ratchet.account::text, true);
    -- The floor is left as it is: disabling or changing the ratchet never lowers it.
    UPDATE public.capital_floor_state c
       SET ratchet_enabled = capital_set_ratchet.enabled,
           ratchet_fraction = coalesce(capital_set_ratchet.fraction, c.ratchet_fraction),
           updated_at = now()
     WHERE c.account_id = capital_set_ratchet.account;
    IF NOT FOUND THEN
        PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
        RETURN 'no_starting_capital';
    END IF;
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (capital_set_ratchet.account, 'platform owner', 'capital.ratchet.set',
            capital_set_ratchet.actor,
            jsonb_build_object('enabled', capital_set_ratchet.enabled,
                               'fraction', capital_set_ratchet.fraction::text));
    PERFORM set_config('app.account_id', coalesce(previous_account, ''), true);
    RETURN 'set';
END
$$;

-- The risk service reports an equity observation for the session's account. Returns the stored
-- floor afterwards (NULL: no starting capital).
CREATE FUNCTION capital_observe(account uuid, equity numeric) RETURNS numeric
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    state public.capital_floor_state%ROWTYPE;
    high_water NUMERIC;
    new_floor NUMERIC;
BEGIN
    IF capital_observe.account IS NULL
       OR capital_observe.account IS DISTINCT FROM public.app_account_id() THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    IF capital_observe.equity IS NULL OR capital_observe.equity < 0 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'equity must be a non-negative number';
    END IF;
    SELECT * INTO state FROM public.capital_floor_state c
     WHERE c.account_id = capital_observe.account FOR UPDATE;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    high_water := greatest(state.high_water_equity, capital_observe.equity);
    new_floor := state.floor;
    IF state.ratchet_enabled THEN
        new_floor := greatest(state.floor, high_water * (1 - state.ratchet_fraction));
    END IF;
    IF high_water > state.high_water_equity OR new_floor > state.floor THEN
        UPDATE public.capital_floor_state c
           SET high_water_equity = high_water, floor = new_floor, updated_at = now()
         WHERE c.account_id = capital_observe.account;
    END IF;
    IF new_floor > state.floor THEN
        INSERT INTO public.risk_events (account_id, event_type, severity, details)
        VALUES (capital_observe.account, 'floor_raised', 'info',
                jsonb_build_object('floor', new_floor::text, 'previous', state.floor::text));
    END IF;
    RETURN new_floor;
END
$$;

REVOKE ALL ON equity_snapshots, capital_floor_state FROM PUBLIC;
GRANT SELECT, INSERT ON equity_snapshots TO risk_app;
GRANT SELECT ON capital_floor_state TO risk_app;
GRANT SELECT ON equity_snapshots, capital_floor_state TO api_app;
REVOKE ALL ON FUNCTION capital_floor_guard() FROM PUBLIC;
REVOKE ALL ON FUNCTION capital_floor_no_delete() FROM PUBLIC;
REVOKE ALL ON FUNCTION capital_set_starting(uuid, uuid, numeric, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION capital_set_ratchet(uuid, uuid, boolean, numeric) FROM PUBLIC;
REVOKE ALL ON FUNCTION capital_observe(uuid, numeric) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION capital_set_starting(uuid, uuid, numeric, text) TO api_app;
GRANT EXECUTE ON FUNCTION capital_set_ratchet(uuid, uuid, boolean, numeric) TO api_app;
GRANT EXECUTE ON FUNCTION capital_observe(uuid, numeric) TO risk_app;
"""

DOWNGRADE = r"""
DROP FUNCTION capital_observe(uuid, numeric);
DROP FUNCTION capital_set_ratchet(uuid, uuid, boolean, numeric);
DROP FUNCTION capital_set_starting(uuid, uuid, numeric, text);
DROP TABLE capital_floor_state;
DROP FUNCTION capital_floor_no_delete();
DROP FUNCTION capital_floor_guard();
DROP TABLE equity_snapshots;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
