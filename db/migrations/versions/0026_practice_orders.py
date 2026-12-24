"""The practice account's orders, for the dashboard and the exposure count (S4-22, #327; ADR-017).

``practice_orders`` holds each order the dry-run bot places, once: its approval (entries), when it
was placed and whether it is still open. It is a separate table on purpose: ``orders`` accepts only
the Binance testnet venue (A46), and a simulated order must never look like an exchange order. How
much of an order filled is never stored here; it is read from ``practice_fills``, the books.

Functions, for the session's own practice account only (SQLSTATE 42501 otherwise), each under the
account lock:

- ``practice_order_record(...)``: records an order, open or closed. A repeat is ``duplicate``. An
  entry needs an approval of this account for that pair and at least that quantity, used by no other
  order. Anything else is **not** recorded, raises L2 for the account and answers with its reason;
- ``practice_orders_close(account, open_refs)``: every open order that is not in the list has
  closed: ``filled`` if the books hold its whole quantity, else ``cancelled``.

``risk_app`` reads the table and calls the functions. ``api_app`` reads the columns
its queries use of this table and of ``practice_fills``, never an approval id.
No fill recorded before this revision gets an order row: no practice entry could be approved yet.

Revision ID: 0026
Revises: 0024 (0025, S3-14, is on another branch: whichever merges second is re-pointed)
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op

revision = "0026"
down_revision = "0024"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE practice_orders (
    id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id  UUID        NOT NULL REFERENCES accounts (id),
    order_ref   TEXT        NOT NULL CHECK (length(order_ref) BETWEEN 1 AND 128),
    approval_id UUID        REFERENCES risk_approvals (id),
    symbol      TEXT        NOT NULL CHECK (symbol IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    side        TEXT        NOT NULL CHECK (side IN ('buy', 'sell')),
    order_type  TEXT        NOT NULL CHECK (order_type IN ('limit', 'market', 'stop')),
    quantity    NUMERIC     NOT NULL CHECK (quantity > 0 AND quantity < 'Infinity'::numeric),
    price       NUMERIC     CHECK (price > 0 AND price < 'Infinity'::numeric),
    state       TEXT        NOT NULL CHECK (state IN ('submitted', 'filled', 'cancelled')),
    placed_at   TIMESTAMPTZ NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (account_id, order_ref),
    UNIQUE (account_id, approval_id),
    CHECK ((side = 'buy') = (approval_id IS NOT NULL)),
    CHECK ((order_type = 'market') = (price IS NULL))
);
CREATE INDEX practice_orders_newest ON practice_orders (account_id, placed_at DESC, id DESC);
COMMENT ON TABLE practice_orders IS
    'ADR-017: the simulated orders of a practice account; never an exchange order';
ALTER TABLE practice_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE practice_orders FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON practice_orders
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

-- What a closed order is, from the books alone: the bot never says that an order filled.
CREATE FUNCTION practice_closed_state(account uuid, order_ref text, quantity numeric)
    RETURNS text
    LANGUAGE sql STABLE SET search_path = pg_catalog, public AS $$
    SELECT CASE WHEN coalesce(sum(f.quantity), 0) >= practice_closed_state.quantity
                THEN 'filled' ELSE 'cancelled' END
      FROM public.practice_fills f
     WHERE f.account_id = practice_closed_state.account
       AND f.fill_ref = practice_closed_state.order_ref
$$;

-- result: recorded | duplicate, or why it was not recorded (and the account halted):
-- conflict | unapproved | approval_reused | above_approved_quantity
CREATE FUNCTION practice_order_record(
    account uuid, order_ref text, client_order_id text, symbol text, side text, order_type text,
    quantity numeric, price numeric, placed_at timestamptz, is_open boolean
) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    seen public.practice_orders%ROWTYPE;
    approval public.risk_approvals%ROWTYPE;
    closed TEXT;
    problem TEXT;
BEGIN
    PERFORM public.practice_require(practice_order_record.account);
    PERFORM public.practice_lock(practice_order_record.account);
    closed := public.practice_closed_state(practice_order_record.account,
        practice_order_record.order_ref, practice_order_record.quantity);
    SELECT * INTO seen FROM public.practice_orders o
     WHERE o.account_id = practice_order_record.account
       AND o.order_ref = practice_order_record.order_ref;
    IF FOUND THEN
        IF (seen.symbol, seen.side, seen.quantity)
           = (practice_order_record.symbol, practice_order_record.side,
              practice_order_record.quantity)
        THEN
            -- Filled is final. Cancelled becomes filled only when the books hold the fill.
            UPDATE public.practice_orders o SET state = closed, updated_at = clock_timestamp()
             WHERE o.id = seen.id AND o.state <> 'filled' AND o.state <> closed
               AND (closed = 'filled' OR NOT practice_order_record.is_open);
            RETURN 'duplicate';
        END IF;
        problem := 'conflict';
    ELSIF practice_order_record.side = 'buy' THEN
        SELECT * INTO approval FROM public.risk_approvals a
         WHERE a.account_id = practice_order_record.account
           AND a.client_order_id = practice_order_record.client_order_id
           AND a.symbol = practice_order_record.symbol AND a.decision = 'approve';
        IF NOT FOUND THEN
            problem := 'unapproved';
        ELSIF EXISTS (SELECT 1 FROM public.practice_orders o
                       WHERE o.account_id = practice_order_record.account
                         AND o.approval_id = approval.id)
        THEN
            problem := 'approval_reused';
        ELSIF practice_order_record.quantity > approval.quantity THEN
            problem := 'above_approved_quantity';
        END IF;
    END IF;

    IF problem IS NOT NULL THEN
        INSERT INTO public.risk_events (account_id, event_type, severity, details)
        SELECT practice_order_record.account, 'practice_order_refused', 'critical',
               jsonb_build_object('reason', problem, 'order_ref', practice_order_record.order_ref,
                                  'pair', practice_order_record.symbol,
                                  'side', practice_order_record.side)
         WHERE NOT EXISTS (  -- the bot repeats its open orders: one event for each
            SELECT 1 FROM public.risk_events e
             WHERE e.account_id = practice_order_record.account
               AND e.event_type = 'practice_order_refused'
               AND e.details->>'order_ref' = practice_order_record.order_ref);
        PERFORM public.halt_apply(practice_order_record.account, 'L2',
                                  'practice account: a reported order was refused (' || problem
                                  || ')', 'practice books', NULL);
        RETURN problem;
    END IF;

    INSERT INTO public.practice_orders
        (account_id, order_ref, approval_id, symbol, side, order_type, quantity, price, state,
         placed_at)
    VALUES (practice_order_record.account, practice_order_record.order_ref, approval.id,
            practice_order_record.symbol, practice_order_record.side,
            practice_order_record.order_type, practice_order_record.quantity,
            practice_order_record.price,
            CASE WHEN practice_order_record.is_open AND closed <> 'filled' THEN 'submitted'
                 ELSE closed END,
            practice_order_record.placed_at);
    RETURN 'recorded';
END
$$;

CREATE FUNCTION practice_orders_close(account uuid, open_refs text[]) RETURNS integer
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    closed INTEGER;
BEGIN
    PERFORM public.practice_require(practice_orders_close.account);
    PERFORM public.practice_lock(practice_orders_close.account);
    IF practice_orders_close.open_refs IS NULL
       OR array_position(practice_orders_close.open_refs, NULL) IS NOT NULL
    THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'a list of order references is needed';
    END IF;
    UPDATE public.practice_orders o
       SET state = public.practice_closed_state(o.account_id, o.order_ref, o.quantity),
           updated_at = clock_timestamp()
     WHERE o.account_id = practice_orders_close.account AND o.state = 'submitted'
       AND o.order_ref <> ALL (practice_orders_close.open_refs);
    GET DIAGNOSTICS closed = ROW_COUNT;
    RETURN closed;
END
$$;

REVOKE ALL ON practice_orders FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_closed_state(uuid, text, numeric) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_order_record(uuid, text, text, text, text, text, numeric, numeric,
    timestamptz, boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_orders_close(uuid, text[]) FROM PUBLIC;
GRANT SELECT ON practice_orders TO risk_app;
-- As 0020 does for orders and fills: only the columns the API's queries use.
GRANT SELECT (id, account_id, order_ref, symbol, side, order_type, quantity, price, state,
              placed_at, updated_at) ON practice_orders TO api_app;
GRANT SELECT (id, account_id, fill_ref, quantity, price, fee, filled_at)
    ON practice_fills TO api_app;
GRANT EXECUTE ON FUNCTION practice_order_record(uuid, text, text, text, text, text, numeric,
    numeric, timestamptz, boolean) TO risk_app;
GRANT EXECUTE ON FUNCTION practice_orders_close(uuid, text[]) TO risk_app;
"""

DOWNGRADE = r"""
REVOKE SELECT (id, account_id, fill_ref, quantity, price, fee, filled_at)
    ON practice_fills FROM api_app;
DROP FUNCTION practice_orders_close(uuid, text[]);
DROP FUNCTION practice_order_record(uuid, text, text, text, text, text, numeric, numeric,
    timestamptz, boolean);
DROP FUNCTION practice_closed_state(uuid, text, numeric);
DROP TABLE practice_orders;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
