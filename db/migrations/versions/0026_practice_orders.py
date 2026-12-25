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
- ``practice_order_list_begin(account, listed_at)``: whether the bot's list is newer than every list
  taken so far (``practice_order_lists``). An older one must change nothing;
- ``practice_orders_close(account, open_refs)``: every open order placed before that list and not
  in it has closed: ``filled`` if the books hold its whole quantity, else ``cancelled``.

A cancelled entry no longer counts as exposure. If a fill for it arrives after all, a trigger on
``practice_fills`` halts the account at L2: the fill is booked, but the caps were decided without
it.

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

-- When the bot made its newest list: an older one, delivered late or replayed, changes nothing.
CREATE TABLE practice_order_lists (
    account_id UUID        PRIMARY KEY REFERENCES accounts (id),
    listed_at  TIMESTAMPTZ NOT NULL
);
COMMENT ON TABLE practice_order_lists IS
    'ADR-017: the time of the last list of open orders taken from the account''s bot';
ALTER TABLE practice_order_lists ENABLE ROW LEVEL SECURITY;
ALTER TABLE practice_order_lists FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON practice_order_lists
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

-- One event for each order and reason, and L2 for the account.
CREATE FUNCTION practice_order_halt(account uuid, reason text, order_ref text, pair text,
    side text) RETURNS void
    LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    INSERT INTO public.risk_events (account_id, event_type, severity, details)
    SELECT practice_order_halt.account, 'practice_order_refused', 'critical',
           jsonb_build_object('reason', practice_order_halt.reason,
                              'order_ref', practice_order_halt.order_ref,
                              'pair', practice_order_halt.pair, 'side', practice_order_halt.side)
     WHERE NOT EXISTS (  -- the bot repeats its open orders
        SELECT 1 FROM public.risk_events e
         WHERE e.account_id = practice_order_halt.account
           AND e.event_type = 'practice_order_refused'
           AND e.details->>'reason' = practice_order_halt.reason
           AND e.details->>'order_ref' = practice_order_halt.order_ref);
    PERFORM public.halt_apply(practice_order_halt.account, 'L2',
                              'practice account: a reported order was refused ('
                              || practice_order_halt.reason || ')', 'practice books', NULL);
END
$$;

-- A cancelled entry gave its room to others, so the caps were not decided with this fill. It is
-- booked (the bot holds the coins) and the account halts.
CREATE FUNCTION practice_fill_after_close() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF NEW.side = 'buy' AND EXISTS (
        SELECT 1 FROM public.practice_orders o
         WHERE o.account_id = NEW.account_id AND o.order_ref = NEW.fill_ref
           AND o.state = 'cancelled')
    THEN
        PERFORM public.practice_order_halt(NEW.account_id, 'filled_after_close', NEW.fill_ref,
                                           NEW.symbol, NEW.side);
    END IF;
    RETURN NULL;
END
$$;
CREATE TRIGGER practice_fill_after_close AFTER INSERT ON practice_fills
    FOR EACH ROW EXECUTE FUNCTION practice_fill_after_close();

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
-- conflict | unapproved | approval_reused | above_approved_quantity | reopened (listed as open
-- after it was recorded cancelled: it counts again)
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
            IF practice_order_record.is_open AND closed <> 'filled' THEN
                IF seen.state = 'cancelled' THEN  -- its room may be gone: count it again and halt
                    UPDATE public.practice_orders o
                       SET state = 'submitted', updated_at = clock_timestamp()
                     WHERE o.id = seen.id;
                    problem := 'reopened';
                END IF;
            ELSIF seen.state <> 'filled' AND seen.state <> closed THEN  -- filled is final
                UPDATE public.practice_orders o SET state = closed, updated_at = clock_timestamp()
                 WHERE o.id = seen.id;
            END IF;
            IF problem IS NULL THEN
                RETURN 'duplicate';
            END IF;
        ELSE
            problem := 'conflict';
        END IF;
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
        PERFORM public.practice_order_halt(practice_order_record.account, problem,
            practice_order_record.order_ref, practice_order_record.symbol,
            practice_order_record.side);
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

-- True if this list is newer than every list taken so far; it is then the newest.
CREATE FUNCTION practice_order_list_begin(account uuid, listed_at timestamptz) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.practice_require(practice_order_list_begin.account);
    PERFORM public.practice_lock(practice_order_list_begin.account);
    IF practice_order_list_begin.listed_at IS NULL
       OR practice_order_list_begin.listed_at > clock_timestamp() + interval '60 seconds'
    THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'the list needs a time, not in future';
    END IF;
    INSERT INTO public.practice_order_lists AS l (account_id, listed_at)
    VALUES (practice_order_list_begin.account, practice_order_list_begin.listed_at)
    ON CONFLICT (account_id) DO UPDATE SET listed_at = excluded.listed_at
     WHERE l.listed_at < excluded.listed_at;
    RETURN FOUND;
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
      FROM public.practice_order_lists l
     WHERE l.account_id = o.account_id AND o.placed_at < l.listed_at
       AND o.account_id = practice_orders_close.account AND o.state = 'submitted'
       AND o.order_ref <> ALL (practice_orders_close.open_refs);
    GET DIAGNOSTICS closed = ROW_COUNT;
    RETURN closed;
END
$$;

REVOKE ALL ON practice_orders, practice_order_lists FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_order_halt(uuid, text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_fill_after_close() FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_order_list_begin(uuid, timestamptz) FROM PUBLIC;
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
GRANT EXECUTE ON FUNCTION practice_order_list_begin(uuid, timestamptz) TO risk_app;
"""

DOWNGRADE = r"""
REVOKE SELECT (id, account_id, fill_ref, quantity, price, fee, filled_at)
    ON practice_fills FROM api_app;
DROP TRIGGER practice_fill_after_close ON practice_fills;
DROP FUNCTION practice_fill_after_close();
DROP FUNCTION practice_orders_close(uuid, text[]);
DROP FUNCTION practice_order_list_begin(uuid, timestamptz);
DROP FUNCTION practice_order_record(uuid, text, text, text, text, text, numeric, numeric,
    timestamptz, boolean);
DROP FUNCTION practice_closed_state(uuid, text, numeric);
DROP FUNCTION practice_order_halt(uuid, text, text, text, text);
DROP TABLE practice_order_lists;
DROP TABLE practice_orders;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
