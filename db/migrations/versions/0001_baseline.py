"""Baseline schema (S1-05).

Market data hypertables (candles, order-book snapshots, public trades), the append-only audit log,
risk events, capital ledger and the persistent halt flag. Money and quantities are NUMERIC.

The application role ``trading_app`` gets INSERT and SELECT only on audit_log, risk_events and
capital_ledger (no UPDATE or DELETE), and may set the halt but not clear it; clearing the halt is
reserved for the owner role (NEW-7).

Revision ID: 0001
Revises:
Create Date: 2026-12-03
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UPGRADE = """
CREATE EXTENSION IF NOT EXISTS timescaledb;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'trading_app') THEN
        CREATE ROLE trading_app NOLOGIN;
    END IF;
END
$$;

CREATE TABLE candles (
    exchange    TEXT        NOT NULL,
    symbol      TEXT        NOT NULL,
    timeframe   TEXT        NOT NULL CHECK (timeframe IN ('1m', '5m', '1h', '1d')),
    open_time   TIMESTAMPTZ NOT NULL,
    open        NUMERIC(38, 18) NOT NULL CHECK (open > 0),
    high        NUMERIC(38, 18) NOT NULL CHECK (high > 0),
    low         NUMERIC(38, 18) NOT NULL CHECK (low > 0),
    close       NUMERIC(38, 18) NOT NULL CHECK (close > 0),
    volume      NUMERIC(38, 18) NOT NULL CHECK (volume >= 0),
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (exchange, symbol, timeframe, open_time),
    CHECK (high >= low AND high >= open AND high >= close AND low <= open AND low <= close)
);
SELECT create_hypertable('candles', by_range('open_time', INTERVAL '30 days'));

-- Binance spot depth snapshots carry no event time. exchange_ts is the exchange server's clock
-- from the HTTP Date header (one-second resolution) and last_update_id is the exchange's book
-- sequence number, which orders snapshots exactly.
CREATE TABLE orderbook_snapshots (
    exchange       TEXT        NOT NULL,
    symbol         TEXT        NOT NULL,
    exchange_ts    TIMESTAMPTZ NOT NULL,
    last_update_id BIGINT      NOT NULL,
    received_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    depth          INTEGER     NOT NULL CHECK (depth > 0),
    bids           JSONB       NOT NULL,
    asks           JSONB       NOT NULL,
    PRIMARY KEY (exchange, symbol, exchange_ts, last_update_id)
);
SELECT create_hypertable('orderbook_snapshots', by_range('exchange_ts', INTERVAL '1 day'));

CREATE TABLE public_trades (
    exchange    TEXT        NOT NULL,
    symbol      TEXT        NOT NULL,
    trade_id    TEXT        NOT NULL,
    exchange_ts TIMESTAMPTZ NOT NULL,
    price       NUMERIC(38, 18) NOT NULL CHECK (price > 0),
    amount      NUMERIC(38, 18) NOT NULL CHECK (amount > 0),
    side        TEXT        CHECK (side IN ('buy', 'sell')),
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (exchange, symbol, trade_id, exchange_ts)
);
SELECT create_hypertable('public_trades', by_range('exchange_ts', INTERVAL '1 day'));

CREATE TABLE audit_log (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor       TEXT        NOT NULL,
    action      TEXT        NOT NULL,
    details     JSONB       NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE risk_events (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    event_type  TEXT        NOT NULL,
    severity    TEXT        NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    details     JSONB       NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE capital_ledger (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    entry_type  TEXT        NOT NULL CHECK (entry_type IN
                    ('deposit', 'withdrawal', 'realised_pnl', 'fee', 'sweep_instruction',
                     'sweep_confirmed', 'reconciliation_adjustment', 'reversal')),
    amount      NUMERIC(38, 18) NOT NULL,
    currency    TEXT        NOT NULL,
    reference   TEXT,
    details     JSONB       NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE halt_state (
    id       SMALLINT    PRIMARY KEY CHECK (id = 1),
    halted   BOOLEAN     NOT NULL,
    level    TEXT        CHECK (level IN ('L1', 'L2', 'L3')),
    reason   TEXT,
    set_by   TEXT        NOT NULL,
    set_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Fail safe: the system starts halted until the owner clears it.
INSERT INTO halt_state (id, halted, level, reason, set_by)
VALUES (1, TRUE, 'L2', 'initial state: halted until the owner clears it', 'migration 0001');

CREATE FUNCTION halt_state_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.halted AND NOT NEW.halted AND current_user = 'trading_app' THEN
        RAISE EXCEPTION 'only the owner role may clear the halt';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER halt_state_guard BEFORE UPDATE ON halt_state
    FOR EACH ROW EXECUTE FUNCTION halt_state_guard();

GRANT USAGE ON SCHEMA public TO trading_app;
GRANT SELECT, INSERT ON candles, orderbook_snapshots, public_trades TO trading_app;
GRANT SELECT, INSERT ON audit_log, risk_events, capital_ledger TO trading_app;
GRANT SELECT ON halt_state TO trading_app;
GRANT UPDATE (halted, level, reason, set_by, set_at) ON halt_state TO trading_app;
"""

DOWNGRADE = """
DROP TABLE IF EXISTS halt_state;
DROP FUNCTION IF EXISTS halt_state_guard();
DROP TABLE IF EXISTS capital_ledger;
DROP TABLE IF EXISTS risk_events;
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS public_trades;
DROP TABLE IF EXISTS orderbook_snapshots;
DROP TABLE IF EXISTS candles;
REVOKE USAGE ON SCHEMA public FROM trading_app;
DROP ROLE IF EXISTS trading_app;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
