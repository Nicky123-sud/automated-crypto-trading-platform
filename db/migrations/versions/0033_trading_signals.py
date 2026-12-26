"""Every entry signal of the practice bot and what became of it (S4-26, #331; ADR-017).

``trading_signals`` holds one row for each account, strategy, configuration version, pair and
candle. Its links to the decision and the order are by the approval request the bot names, never by
a match on price or time. It is a record only: no function here decides, halts or places anything.

Functions, for the session's own account only (SQLSTATE 42501 otherwise):

- ``trading_signal_record(...)`` (``risk_app``, practice accounts): ``recorded``, or ``duplicate``
  when nothing changed, or ``unapproved`` (nothing stored) when the bot says approved and the
  request it names was not. A repeat of the same candle updates its outcome, but "not asked" never
  replaces an answer and a refusal never replaces an approval;
- ``trading_signal_page(...)`` (``api_app``): the account's signals, newest first, with the
  decision's own reasons and the order's state. It returns no request id, approval id or
  order reference, so ``api_app`` needs no access to ``risk_approvals``.

Revision ID: 0033
Revises: 0030 (0031 and 0032 are reserved by other branches: whichever merges second is re-pointed)
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import op

revision = "0033"
down_revision = "0030"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE trading_signals (
    id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id     UUID        NOT NULL REFERENCES accounts (id),
    label          TEXT        NOT NULL DEFAULT 'simulated' CHECK (label = 'simulated'),
    strategy       TEXT        NOT NULL CHECK (strategy ~ '^[a-z][a-z0-9_]{0,63}$'),
    config_version TEXT        NOT NULL CHECK (config_version ~ '^[A-Za-z0-9._-]{1,64}$'),
    symbol         TEXT        NOT NULL CHECK (symbol IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    timeframe      TEXT        NOT NULL CHECK (timeframe ~ '^[1-9][0-9]?[mhdw]$'),
    candle_at      TIMESTAMPTZ NOT NULL,
    entry_price    NUMERIC     NOT NULL CHECK (entry_price > 0
                                           AND entry_price < 'Infinity'::numeric),
    stop_price     NUMERIC     CHECK (stop_price > 0 AND stop_price < 'Infinity'::numeric),
    outcome        TEXT        NOT NULL CHECK (outcome IN ('approved', 'refused', 'not_asked')),
    reason         TEXT        CHECK (reason ~ '^[a-z][a-z0-9_]{0,63}$'),
    approval_id    UUID        REFERENCES risk_approvals (id),
    recorded_at    TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT trading_signals_once
        UNIQUE (account_id, strategy, config_version, symbol, candle_at),
    CHECK ((outcome = 'approved') = (reason IS NULL)),
    CHECK (outcome <> 'approved' OR approval_id IS NOT NULL)
);
CREATE INDEX trading_signals_newest ON trading_signals (account_id, candle_at DESC, id DESC);
COMMENT ON TABLE trading_signals IS
    'S4-26: every entry signal of a practice account''s bot and what became of it; a record only';
ALTER TABLE trading_signals ENABLE ROW LEVEL SECURITY;
ALTER TABLE trading_signals FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON trading_signals
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

CREATE FUNCTION trading_signal_record(
    account uuid, strategy text, config_version text, symbol text, timeframe text,
    candle_at timestamptz, entry_price numeric, stop_price numeric, outcome text, reason text,
    request_id uuid
) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    decided public.risk_approvals%ROWTYPE;
BEGIN
    PERFORM public.practice_require(trading_signal_record.account);
    IF trading_signal_record.candle_at > clock_timestamp() + interval '60 seconds' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'a signal is never from the future';
    END IF;
    SELECT * INTO decided FROM public.risk_approvals a
     WHERE a.account_id = trading_signal_record.account
       AND a.request_id = trading_signal_record.request_id
       AND a.symbol = trading_signal_record.symbol;
    IF trading_signal_record.outcome = 'approved' AND decided.decision IS DISTINCT FROM 'approve'
    THEN
        RETURN 'unapproved';
    END IF;
    INSERT INTO public.trading_signals AS t
        (account_id, strategy, config_version, symbol, timeframe, candle_at, entry_price,
         stop_price, outcome, reason, approval_id)
    VALUES (trading_signal_record.account, trading_signal_record.strategy,
            trading_signal_record.config_version, trading_signal_record.symbol,
            trading_signal_record.timeframe, trading_signal_record.candle_at,
            trading_signal_record.entry_price, trading_signal_record.stop_price,
            trading_signal_record.outcome, trading_signal_record.reason, decided.id)
    ON CONFLICT ON CONSTRAINT trading_signals_once
    DO UPDATE SET outcome = excluded.outcome, reason = excluded.reason,
                  approval_id = excluded.approval_id, updated_at = clock_timestamp()
     WHERE excluded.outcome <> 'not_asked'
       AND (t.outcome <> 'approved' OR excluded.outcome = 'approved')
       AND (t.outcome, t.reason, t.approval_id)
           IS DISTINCT FROM (excluded.outcome, excluded.reason, excluded.approval_id);
    RETURN CASE WHEN FOUND THEN 'recorded' ELSE 'duplicate' END;
END
$$;

-- The decision's own reasons when the risk service refused, else the bot's word for it.
CREATE FUNCTION trading_signal_page(account uuid, after_at timestamptz, after_id uuid, rows integer)
    RETURNS TABLE (id uuid, label text, strategy text, config_version text, symbol text,
                   timeframe text, candle_at timestamptz, entry_price numeric, stop_price numeric,
                   outcome text, reasons text[], order_state text, updated_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF trading_signal_page.account IS NULL
       OR trading_signal_page.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    RETURN QUERY
    SELECT t.id, t.label, t.strategy, t.config_version, t.symbol, t.timeframe, t.candle_at,
           t.entry_price, t.stop_price, t.outcome,
           CASE WHEN t.outcome = 'approved' THEN '{}'::text[]
                WHEN a.decision = 'refuse' THEN a.reasons
                ELSE ARRAY[t.reason] END,
           CASE WHEN t.outcome = 'approved' THEN o.state END,
           t.updated_at
      FROM public.trading_signals t
      LEFT JOIN public.risk_approvals a ON a.id = t.approval_id AND a.account_id = t.account_id
      LEFT JOIN public.practice_orders o
             ON o.approval_id = t.approval_id AND o.account_id = t.account_id
     WHERE t.account_id = trading_signal_page.account
       AND (trading_signal_page.after_at IS NULL
            OR (t.candle_at, t.id) < (trading_signal_page.after_at, trading_signal_page.after_id))
     ORDER BY t.candle_at DESC, t.id DESC
     LIMIT trading_signal_page.rows;
END
$$;

REVOKE ALL ON trading_signals FROM PUBLIC;
REVOKE ALL ON FUNCTION trading_signal_record(uuid, text, text, text, text, timestamptz, numeric,
    numeric, text, text, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION trading_signal_page(uuid, timestamptz, uuid, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION trading_signal_record(uuid, text, text, text, text, timestamptz, numeric,
    numeric, text, text, uuid) TO risk_app;
GRANT EXECUTE ON FUNCTION trading_signal_page(uuid, timestamptz, uuid, integer) TO api_app;
"""

DOWNGRADE = r"""
DROP FUNCTION trading_signal_page(uuid, timestamptz, uuid, integer);
DROP FUNCTION trading_signal_record(uuid, text, text, text, text, timestamptz, numeric, numeric,
    text, text, uuid);
DROP TABLE trading_signals;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
