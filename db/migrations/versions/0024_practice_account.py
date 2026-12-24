"""The practice account's own books (S4-20, S4-21, #325, #326; A72, ADR-017).

A practice (dry-run) account has no exchange behind it, and Freqtrade's database is never read for
risk (ADR-011 R3). These tables are the simulated exchange state ADR-011 R7 asks for:

- ``practice_fills``: one row per filled simulated order, per account, append-only, forced RLS. The
  account's cash is its starting capital (``capital_floor_state``, label ``simulated``) plus every
  sale minus every purchase minus fees; its holdings are what it bought minus what it sold.
- ``practice_marks``: the latest best bid per pair from the public price feed (platform data, no
  account). A newer mark replaces an older one, never the other way round.

Functions, all for the session's account only (SQLSTATE 42501 otherwise):

- ``practice_balances(account, through)``: the balances after every fill up to that id;
- ``practice_fill_record(...)``: the only way in. It takes the account lock, answers a repeat with
  ``duplicate`` and records only what the books allow: a purchase needs an approval of this account
  for that pair, with quantity left, at no more than 0.1% above the approved price, and enough
  cash; a sale needs the holding. Anything else is **not** recorded, raises L2 for the account and
  answers with its reason: the bot then holds something the books do not explain;
- ``practice_reconcile(account, run_trigger)``: replays every fill from the starting capital,
  compares with the last confirmed balances plus the fills since, checks that nothing is negative
  and that every purchase has its approval, and records the run through ``reconciliation_record``
  (label ``simulated``), which raises L2 on an unexplained difference.

``risk_app`` reads both tables, writes marks and calls the functions; it cannot write a fill or a
run directly, and none of the functions but the lock accepts an account that is not ``simulated``.

It also corrects ``risk_approvals``: 0011 required a reason on every row, approvals included, so an
approval could not be recorded.

Revision ID: 0024
Revises: 0023 (S4-13 Part A)
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

UPGRADE = r"""
-- An approval has no refusal reason. 0011 demanded one for every decision, so the first approval
-- could never have been recorded (503 decision_not_recorded); a refusal still needs its reason.
ALTER TABLE risk_approvals DROP CONSTRAINT risk_approvals_reasons_check;
ALTER TABLE risk_approvals ADD CONSTRAINT risk_approvals_reasons_check
    CHECK (decision = 'approve' OR cardinality(reasons) >= 1);

CREATE TABLE practice_fills (
    id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id  UUID        NOT NULL REFERENCES accounts (id),
    fill_ref    TEXT        NOT NULL CHECK (length(fill_ref) BETWEEN 1 AND 128),
    approval_id UUID        REFERENCES risk_approvals (id),
    symbol      TEXT        NOT NULL CHECK (symbol IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    side        TEXT        NOT NULL CHECK (side IN ('buy', 'sell')),
    quantity    NUMERIC     NOT NULL CHECK (quantity > 0 AND quantity < 'Infinity'::numeric),
    price       NUMERIC     NOT NULL CHECK (price > 0 AND price < 'Infinity'::numeric),
    fee         NUMERIC     NOT NULL,
    filled_at   TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (account_id, fill_ref),
    CHECK ((side = 'buy') = (approval_id IS NOT NULL)),
    CHECK (fee >= quantity * price * 0.001 AND fee < 'Infinity'::numeric)
);
CREATE INDEX practice_fills_approval ON practice_fills (account_id, approval_id);
COMMENT ON TABLE practice_fills IS
    'ADR-017: the simulated fills of a practice account; append-only; never live or testnet';
ALTER TABLE practice_fills ENABLE ROW LEVEL SECURITY;
ALTER TABLE practice_fills FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON practice_fills
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

CREATE FUNCTION practice_fills_append_only() RETURNS trigger
    LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'practice_fills is append-only';
END
$$;
CREATE TRIGGER practice_fills_append_only BEFORE UPDATE OR DELETE ON practice_fills
    FOR EACH ROW EXECUTE FUNCTION practice_fills_append_only();

CREATE TABLE practice_marks (
    symbol    TEXT        PRIMARY KEY CHECK (symbol IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    bid       NUMERIC     NOT NULL CHECK (bid > 0 AND bid < 'Infinity'::numeric),
    marked_at TIMESTAMPTZ NOT NULL
);
COMMENT ON TABLE practice_marks IS 'ADR-017: the latest public best bid per pair (no account)';

CREATE FUNCTION practice_require(account uuid) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF practice_require.account IS NULL
       OR practice_require.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.capital_floor_state c
                    WHERE c.account_id = practice_require.account AND c.label = 'simulated')
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'not a practice account';
    END IF;
END
$$;

CREATE FUNCTION practice_lock(account uuid) RETURNS void
    LANGUAGE sql SET search_path = pg_catalog AS $$
    SELECT pg_advisory_xact_lock(hashtextextended('practice|' || account::text, 0))
$$;

CREATE FUNCTION practice_balances(account uuid, through bigint DEFAULT NULL)
    RETURNS TABLE (asset text, total numeric)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.practice_require(practice_balances.account);
    RETURN QUERY
    SELECT 'USDT'::text,
           c.starting_capital + coalesce((
               SELECT sum(CASE f.side WHEN 'buy' THEN -f.quantity * f.price
                                      ELSE f.quantity * f.price END - f.fee)
                 FROM public.practice_fills f
                WHERE f.account_id = practice_balances.account
                  AND (practice_balances.through IS NULL OR f.id <= practice_balances.through)), 0)
      FROM public.capital_floor_state c WHERE c.account_id = practice_balances.account
    UNION ALL
    SELECT split_part(p.symbol, '/', 1),
           coalesce((
               SELECT sum(CASE f.side WHEN 'buy' THEN f.quantity ELSE -f.quantity END)
                 FROM public.practice_fills f
                WHERE f.account_id = practice_balances.account AND f.symbol = p.symbol
                  AND (practice_balances.through IS NULL OR f.id <= practice_balances.through)), 0)
      FROM (VALUES ('BTC/USDT'), ('ETH/USDT'), ('BNB/USDT')) AS p (symbol);
END
$$;

-- result: recorded | duplicate, or why the fill was not recorded (and the account halted):
-- conflict | in_future | unapproved | above_approved_quantity | above_approved_price
-- | insufficient_cash | insufficient_holding
CREATE FUNCTION practice_fill_record(
    account uuid, fill_ref text, client_order_id text, symbol text, side text, quantity numeric,
    price numeric, fee numeric, filled_at timestamptz
) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    seen public.practice_fills%ROWTYPE;
    approval public.risk_approvals%ROWTYPE;
    already NUMERIC;
    problem TEXT;
BEGIN
    PERFORM public.practice_require(practice_fill_record.account);
    PERFORM public.practice_lock(practice_fill_record.account);
    SELECT * INTO seen FROM public.practice_fills f
     WHERE f.account_id = practice_fill_record.account
       AND f.fill_ref = practice_fill_record.fill_ref;
    IF FOUND THEN
        IF (seen.symbol, seen.side, seen.quantity, seen.price)
           = (practice_fill_record.symbol, practice_fill_record.side,
              practice_fill_record.quantity, practice_fill_record.price)
        THEN
            RETURN 'duplicate';
        END IF;
        problem := 'conflict';
    ELSIF practice_fill_record.filled_at > clock_timestamp() + interval '60 seconds' THEN
        problem := 'in_future';
    ELSIF practice_fill_record.side = 'buy' THEN
        SELECT * INTO approval FROM public.risk_approvals a
         WHERE a.account_id = practice_fill_record.account
           AND a.client_order_id = practice_fill_record.client_order_id
           AND a.symbol = practice_fill_record.symbol AND a.decision = 'approve';
        IF NOT FOUND THEN
            problem := 'unapproved';
        ELSE
            SELECT coalesce(sum(f.quantity), 0) INTO already FROM public.practice_fills f
             WHERE f.account_id = practice_fill_record.account AND f.approval_id = approval.id;
            -- Outside these times the entry was not counted as exposure (riskengine.practice
            -- RESERVATION, 15 minutes), so the caps were not decided with it.
            IF practice_fill_record.filled_at > approval.decided_at + interval '15 minutes'
               OR practice_fill_record.filled_at < approval.decided_at - interval '60 seconds'
            THEN
                problem := 'outside_approved_time';
            ELSIF already + practice_fill_record.quantity > approval.quantity THEN
                problem := 'above_approved_quantity';
            ELSIF practice_fill_record.price > approval.entry_price * 1.001 THEN
                problem := 'above_approved_price';
            ELSIF practice_fill_record.quantity * practice_fill_record.price
                  + practice_fill_record.fee
                  > (SELECT b.total FROM public.practice_balances(practice_fill_record.account) b
                      WHERE b.asset = 'USDT')
            THEN
                problem := 'insufficient_cash';
            END IF;
        END IF;
    ELSIF practice_fill_record.quantity
          > (SELECT b.total FROM public.practice_balances(practice_fill_record.account) b
              WHERE b.asset = split_part(practice_fill_record.symbol, '/', 1))
    THEN
        problem := 'insufficient_holding';
    END IF;

    IF problem IS NOT NULL THEN
        INSERT INTO public.risk_events (account_id, event_type, severity, details)
        SELECT practice_fill_record.account, 'practice_fill_refused', 'critical',
               jsonb_build_object('reason', problem, 'fill_ref', practice_fill_record.fill_ref,
                                  'pair', practice_fill_record.symbol,
                                  'side', practice_fill_record.side)
         WHERE NOT EXISTS (  -- the bot repeats a report it could not deliver: one event for each
            SELECT 1 FROM public.risk_events e
             WHERE e.account_id = practice_fill_record.account
               AND e.event_type = 'practice_fill_refused'
               AND e.details->>'fill_ref' = practice_fill_record.fill_ref);
        PERFORM public.halt_apply(practice_fill_record.account, 'L2',
                                  'practice account: a reported fill was refused (' || problem
                                  || ')', 'practice books', NULL);
        RETURN problem;
    END IF;

    INSERT INTO public.practice_fills
        (account_id, fill_ref, approval_id, symbol, side, quantity, price, fee, filled_at)
    VALUES (practice_fill_record.account, practice_fill_record.fill_ref, approval.id,
            practice_fill_record.symbol, practice_fill_record.side,
            practice_fill_record.quantity, practice_fill_record.price, practice_fill_record.fee,
            practice_fill_record.filled_at);
    RETURN 'recorded';
END
$$;

CREATE FUNCTION practice_reconcile(account uuid, run_trigger text) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    began TIMESTAMPTZ := clock_timestamp();
    newest BIGINT;
    last_balances JSONB;
    last_through BIGINT;
    found JSONB := '[]'::jsonb;
    now_balances JSONB;
    row RECORD;
    result TEXT;
BEGIN
    PERFORM public.practice_require(practice_reconcile.account);
    PERFORM public.practice_lock(practice_reconcile.account);
    SELECT coalesce(max(f.id), 0) INTO newest FROM public.practice_fills f
     WHERE f.account_id = practice_reconcile.account;
    SELECT r.balances, r.fills_through INTO last_balances, last_through
      FROM public.reconciliation_runs r
     WHERE r.account_id = practice_reconcile.account AND r.source = 'simulated'
       AND r.outcome IN ('clean', 'explained')
     ORDER BY r.id DESC LIMIT 1;

    SELECT jsonb_object_agg(b.asset, b.total::text) INTO now_balances
      FROM public.practice_balances(practice_reconcile.account, newest) b;
    FOR row IN SELECT b.asset, b.total
                 FROM public.practice_balances(practice_reconcile.account, newest) b LOOP
        IF row.total < 0 THEN
            found := found || jsonb_build_object('kind', 'negative_balance', 'explained', FALSE,
                                                 'subject', row.asset);
        END IF;
    END LOOP;
    -- The books as they stood at the last confirmed run must still say what they said then.
    IF last_balances IS NOT NULL THEN
        FOR row IN SELECT b.asset, b.total - (last_balances->>b.asset)::numeric AS difference
                     FROM public.practice_balances(practice_reconcile.account, last_through) b LOOP
            IF row.difference IS DISTINCT FROM 0 THEN
                found := found || jsonb_build_object(
                    'kind', 'balance_difference', 'explained', FALSE, 'subject', row.asset,
                    'difference', coalesce(row.difference::text, 'unknown'));
            END IF;
        END LOOP;
    END IF;
    FOR row IN SELECT f.symbol FROM public.practice_fills f
                 LEFT JOIN public.risk_approvals a
                        ON a.id = f.approval_id AND a.account_id = f.account_id
                       AND a.decision = 'approve' AND a.symbol = f.symbol
                WHERE f.account_id = practice_reconcile.account AND f.side = 'buy'
                GROUP BY f.symbol, f.approval_id, a.quantity
               HAVING a.quantity IS NULL OR sum(f.quantity) > a.quantity LOOP
        found := found || jsonb_build_object('kind', 'fill_without_approval', 'explained', FALSE,
                                             'subject', row.symbol);
    END LOOP;

    result := CASE WHEN found = '[]'::jsonb THEN 'clean' ELSE 'unexplained' END;
    PERFORM public.reconciliation_record(practice_reconcile.account,
        practice_reconcile.run_trigger, 'simulated', result, found, now_balances, newest, began);
    RETURN result;
END
$$;

REVOKE ALL ON practice_fills, practice_marks FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_fills_append_only() FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_require(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_lock(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_balances(uuid, bigint) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_fill_record(uuid, text, text, text, text, numeric, numeric,
    numeric, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_reconcile(uuid, text) FROM PUBLIC;
GRANT SELECT ON practice_fills TO risk_app;
GRANT SELECT, INSERT, UPDATE ON practice_marks TO risk_app;
GRANT EXECUTE ON FUNCTION practice_lock(uuid) TO risk_app;
GRANT EXECUTE ON FUNCTION practice_balances(uuid, bigint) TO risk_app;
GRANT EXECUTE ON FUNCTION practice_fill_record(uuid, text, text, text, text, numeric, numeric,
    numeric, timestamptz) TO risk_app;
GRANT EXECUTE ON FUNCTION practice_reconcile(uuid, text) TO risk_app;
"""

DOWNGRADE = r"""
DROP FUNCTION practice_reconcile(uuid, text);
DROP FUNCTION practice_fill_record(uuid, text, text, text, text, numeric, numeric, numeric,
    timestamptz);
DROP FUNCTION practice_balances(uuid, bigint);
DROP FUNCTION practice_lock(uuid);
DROP FUNCTION practice_require(uuid);
DROP TABLE practice_marks;
DROP TABLE practice_fills;
DROP FUNCTION practice_fills_append_only();
ALTER TABLE risk_approvals DROP CONSTRAINT risk_approvals_reasons_check;
-- NOT VALID: approvals recorded meanwhile stay (records are never deleted); new rows are checked.
ALTER TABLE risk_approvals ADD CONSTRAINT risk_approvals_reasons_check
    CHECK (cardinality(reasons) >= 1) NOT VALID;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
