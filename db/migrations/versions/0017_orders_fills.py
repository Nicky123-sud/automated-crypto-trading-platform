"""Orders, their state history and their fills (S4-10, #68; FR-19, NEW-6, NFR-05).

- ``orders``: one row per order our code places or observes, keyed per account by its
  deterministic client order id (``UNIQUE (account_id, venue, client_order_id)``). The venue can
  only be ``binance-spot-testnet`` (A46): there is no production venue to write. Pairs are the
  three of A30, spot sides and types only.
- ``order_transitions``: every state change, timestamped by the database clock; append-only.
- ``fills``: one row per exchange trade of an order, unique per order and trade id, so recording
  the same fill twice is a no-op.

Every table has forced row-level security on ``app_account_id()``. No role may INSERT, UPDATE or
DELETE directly; ``trading_app`` reads them and writes through three ``SECURITY DEFINER``
functions, for the session's account only (SQLSTATE 42501 otherwise):

- ``order_create(...)``: records a ``new`` order (and its first transition) or, for a client id
  already recorded with the same fields, returns the existing id; different fields under the
  same id raise 23505 (an id is never reused for another order).
- ``order_transition(account, order_id, to_state, exchange_order_id, reason)``: applies one move
  of the state machine (``engine.execution.states``); the same state again is ``unchanged``; an
  illegal move raises 22023; a terminal state never changes; the exchange order id, once set,
  never changes; ``filled`` needs the full quantity filled.
- ``fill_record(...)``: records one fill (``duplicate`` if already there), adds it to
  ``filled_quantity`` (never above the order quantity) and moves a live order to
  ``partially_filled`` or ``filled``, with its transition rows.

Revision ID: 0017
Revises: 0016 (S4-05)
Create Date: 2026-12-10
"""

from __future__ import annotations

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE orders (
    id                UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id        UUID        NOT NULL REFERENCES accounts (id),
    venue             TEXT        NOT NULL CHECK (venue = 'binance-spot-testnet'),
    client_order_id   TEXT        NOT NULL CHECK (client_order_id ~ '^[.A-Z:/a-z0-9_-]{1,36}$'),
    source            TEXT        NOT NULL CHECK (source IN ('platform', 'freqtrade')),
    source_id         TEXT        NOT NULL CHECK (length(source_id) BETWEEN 1 AND 200),
    pair              TEXT        NOT NULL CHECK (pair IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    side              TEXT        NOT NULL CHECK (side IN ('buy', 'sell')),
    order_type        TEXT        NOT NULL CHECK (order_type IN ('limit', 'market')),
    quantity          NUMERIC     NOT NULL CHECK (quantity > 0),
    price             NUMERIC     CHECK (price > 0),
    state             TEXT        NOT NULL DEFAULT 'new'
                                  CHECK (state IN ('new', 'submitted', 'partially_filled',
                                                   'filled', 'cancelled', 'rejected', 'expired')),
    exchange_order_id TEXT        CHECK (length(exchange_order_id) BETWEEN 1 AND 64),
    filled_quantity   NUMERIC     NOT NULL DEFAULT 0
                                  CHECK (filled_quantity >= 0 AND filled_quantity <= quantity),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (account_id, venue, client_order_id),
    UNIQUE (id, account_id),
    CHECK ((order_type = 'limit') = (price IS NOT NULL)),
    CHECK (state <> 'filled' OR filled_quantity = quantity)
);
COMMENT ON TABLE orders IS
    'S4-10: orders by deterministic client id; testnet venue only (A46); written by order_*';

CREATE TABLE order_transitions (
    id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id  UUID        NOT NULL,
    order_id    UUID        NOT NULL,
    from_state  TEXT,
    to_state    TEXT        NOT NULL,
    reason      TEXT        CHECK (length(reason) <= 200),
    at          TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (order_id, account_id) REFERENCES orders (id, account_id)
);
CREATE INDEX order_transitions_order ON order_transitions (order_id, id);
COMMENT ON TABLE order_transitions IS 'S4-10: every order state change, timestamped; append-only';

CREATE TABLE fills (
    id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id  UUID        NOT NULL,
    order_id    UUID        NOT NULL,
    trade_id    TEXT        NOT NULL CHECK (length(trade_id) BETWEEN 1 AND 64),
    quantity    NUMERIC     NOT NULL CHECK (quantity > 0),
    price       NUMERIC     NOT NULL CHECK (price > 0),
    fee         NUMERIC     NOT NULL CHECK (fee >= 0),
    fee_asset   TEXT        NOT NULL CHECK (fee_asset ~ '^[A-Z0-9]{1,16}$'),
    filled_at   TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (order_id, account_id) REFERENCES orders (id, account_id),
    UNIQUE (order_id, trade_id)
);
COMMENT ON TABLE fills IS 'S4-10: one row per exchange trade of an order; written by fill_record';

ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON orders
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());
ALTER TABLE order_transitions ENABLE ROW LEVEL SECURITY;
ALTER TABLE order_transitions FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON order_transitions
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());
ALTER TABLE fills ENABLE ROW LEVEL SECURITY;
ALTER TABLE fills FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON fills
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

CREATE FUNCTION order_transitions_append_only() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'order_transitions is append-only (%)', TG_OP;
END
$$;
CREATE TRIGGER order_transitions_append_only BEFORE UPDATE OR DELETE ON order_transitions
    FOR EACH ROW EXECUTE FUNCTION order_transitions_append_only();

-- The state machine, shared by both writers: may an order move from one state to another?
CREATE FUNCTION order_move_allowed(from_state text, to_state text) RETURNS boolean
    LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$
    SELECT CASE from_state
        WHEN 'new' THEN to_state IN ('submitted', 'partially_filled', 'filled', 'cancelled',
                                     'rejected', 'expired')
        WHEN 'submitted' THEN to_state IN ('partially_filled', 'filled', 'cancelled', 'rejected',
                                           'expired')
        WHEN 'partially_filled' THEN to_state IN ('filled', 'cancelled', 'expired')
        ELSE false
    END
$$;

CREATE FUNCTION order_create(
    account uuid, venue text, client_order_id text, source text, source_id text, pair text,
    side text, order_type text, quantity numeric, price numeric
) RETURNS uuid
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    existing public.orders;
    new_id UUID;
BEGIN
    IF order_create.account IS NULL
       OR order_create.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    INSERT INTO public.orders AS o (account_id, venue, client_order_id, source, source_id, pair,
                                    side, order_type, quantity, price)
    VALUES (order_create.account, order_create.venue, order_create.client_order_id,
            order_create.source, order_create.source_id, order_create.pair, order_create.side,
            order_create.order_type, order_create.quantity, order_create.price)
    ON CONFLICT ON CONSTRAINT orders_account_id_venue_client_order_id_key DO NOTHING
    RETURNING o.id INTO new_id;
    IF new_id IS NOT NULL THEN
        INSERT INTO public.order_transitions (account_id, order_id, from_state, to_state, reason)
        VALUES (order_create.account, new_id, NULL, 'new', 'created');
        RETURN new_id;
    END IF;
    SELECT * INTO existing FROM public.orders o
     WHERE o.account_id = order_create.account AND o.venue = order_create.venue
       AND o.client_order_id = order_create.client_order_id;
    IF existing.source IS DISTINCT FROM order_create.source
       OR existing.source_id IS DISTINCT FROM order_create.source_id
       OR existing.pair IS DISTINCT FROM order_create.pair
       OR existing.side IS DISTINCT FROM order_create.side
       OR existing.order_type IS DISTINCT FROM order_create.order_type
       OR existing.quantity IS DISTINCT FROM order_create.quantity
       OR existing.price IS DISTINCT FROM order_create.price
    THEN
        RAISE EXCEPTION USING ERRCODE = '23505',
            MESSAGE = 'client order id already used for a different order';
    END IF;
    RETURN existing.id;
END
$$;

CREATE FUNCTION order_transition(
    account uuid, order_id uuid, to_state text, exchange_order_id text, reason text
) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    current public.orders;
BEGIN
    IF order_transition.account IS NULL
       OR order_transition.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    SELECT * INTO current FROM public.orders o
     WHERE o.id = order_transition.order_id AND o.account_id = order_transition.account
       FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '02000', MESSAGE = 'no such order for this account';
    END IF;
    IF order_transition.exchange_order_id IS NOT NULL
       AND current.exchange_order_id IS NOT NULL
       AND current.exchange_order_id <> order_transition.exchange_order_id
    THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'the exchange order id never changes';
    END IF;
    IF current.state = order_transition.to_state THEN
        IF current.exchange_order_id IS NULL AND order_transition.exchange_order_id IS NOT NULL
        THEN
            UPDATE public.orders o SET exchange_order_id = order_transition.exchange_order_id,
                   updated_at = now()
             WHERE o.id = current.id;
        END IF;
        RETURN 'unchanged';
    END IF;
    IF NOT public.order_move_allowed(current.state, order_transition.to_state) THEN
        RAISE EXCEPTION USING ERRCODE = '22023',
            MESSAGE = format('illegal order transition %s -> %s', current.state,
                             order_transition.to_state);
    END IF;
    IF order_transition.to_state = 'filled' AND current.filled_quantity <> current.quantity THEN
        RAISE EXCEPTION USING ERRCODE = '22023',
            MESSAGE = 'filled needs the full quantity recorded as fills';
    END IF;
    UPDATE public.orders o
       SET state = order_transition.to_state,
           exchange_order_id = coalesce(o.exchange_order_id, order_transition.exchange_order_id),
           updated_at = now()
     WHERE o.id = current.id;
    INSERT INTO public.order_transitions (account_id, order_id, from_state, to_state, reason)
    VALUES (order_transition.account, current.id, current.state, order_transition.to_state,
            left(order_transition.reason, 200));
    RETURN 'moved';
END
$$;

CREATE FUNCTION fill_record(
    account uuid, order_id uuid, trade_id text, quantity numeric, price numeric, fee numeric,
    fee_asset text, filled_at timestamptz
) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    current public.orders;
    inserted INTEGER;
    total NUMERIC;
    target TEXT;
BEGIN
    IF fill_record.account IS NULL
       OR fill_record.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    SELECT * INTO current FROM public.orders o
     WHERE o.id = fill_record.order_id AND o.account_id = fill_record.account
       FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '02000', MESSAGE = 'no such order for this account';
    END IF;
    INSERT INTO public.fills (account_id, order_id, trade_id, quantity, price, fee, fee_asset,
                              filled_at)
    VALUES (fill_record.account, current.id, fill_record.trade_id, fill_record.quantity,
            fill_record.price, fill_record.fee, fill_record.fee_asset, fill_record.filled_at)
    ON CONFLICT ON CONSTRAINT fills_order_id_trade_id_key DO NOTHING;
    GET DIAGNOSTICS inserted = ROW_COUNT;
    IF inserted = 0 THEN
        RETURN 'duplicate';
    END IF;
    total := current.filled_quantity + fill_record.quantity;
    IF total > current.quantity THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'fills exceed the order quantity';
    END IF;
    UPDATE public.orders o SET filled_quantity = total, updated_at = now() WHERE o.id = current.id;
    IF current.state IN ('new', 'submitted', 'partially_filled') THEN
        target := CASE WHEN total = current.quantity THEN 'filled' ELSE 'partially_filled' END;
        IF target <> current.state THEN
            UPDATE public.orders o SET state = target WHERE o.id = current.id;
            INSERT INTO public.order_transitions (account_id, order_id, from_state, to_state,
                                                  reason)
            VALUES (fill_record.account, current.id, current.state, target, 'fill');
        END IF;
    END IF;
    RETURN 'recorded';
END
$$;

REVOKE ALL ON orders, order_transitions, fills FROM PUBLIC;
REVOKE ALL ON FUNCTION order_move_allowed(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION order_transitions_append_only() FROM PUBLIC;
GRANT SELECT ON orders, order_transitions, fills TO trading_app;
REVOKE ALL ON FUNCTION order_create(uuid, text, text, text, text, text, text, text, numeric,
    numeric) FROM PUBLIC;
REVOKE ALL ON FUNCTION order_transition(uuid, uuid, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION fill_record(uuid, uuid, text, numeric, numeric, numeric, text,
    timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION order_create(uuid, text, text, text, text, text, text, text, numeric,
    numeric) TO trading_app;
GRANT EXECUTE ON FUNCTION order_transition(uuid, uuid, text, text, text) TO trading_app;
GRANT EXECUTE ON FUNCTION fill_record(uuid, uuid, text, numeric, numeric, numeric, text,
    timestamptz) TO trading_app;
"""

DOWNGRADE = r"""
DROP FUNCTION fill_record(uuid, uuid, text, numeric, numeric, numeric, text, timestamptz);
DROP FUNCTION order_transition(uuid, uuid, text, text, text);
DROP FUNCTION order_create(uuid, text, text, text, text, text, text, text, numeric, numeric);
DROP FUNCTION order_move_allowed(text, text);
DROP TABLE fills;
DROP TABLE order_transitions;
DROP FUNCTION order_transitions_append_only();
DROP TABLE orders;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
