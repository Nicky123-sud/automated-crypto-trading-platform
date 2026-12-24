"""Reconciliation runs and the order trace (S4-12 Part A, #70; ADR-011 R1 to R7, FR-19).

- ``reconciliation_runs``: one row per reconciliation of one account (R1), append-only (R2):
  what triggered it (``start``, ``timer``, ``fill``; R4), the source label (``testnet`` or
  ``simulated``; R7, A40), the outcome (``clean``, ``explained``, ``unexplained``, ``stale``;
  R5), every difference found (kinds, assets and Decimal strings only; never a key or an
  identifier of the key), the balances the exchange confirmed and ``fills_through``, the highest
  ``fills.id`` the run counted (both ``NULL`` when stale: a run that could not read the exchange
  confirms nothing, R5c). The next run counts fills by id after ``fills_through``, never by time
  (#309 review R-1: a fill landing during a run's reads was counted twice).
- ``reconciliation_record(...)``: the only write path. For the session's account only (SQLSTATE
  42501 otherwise). An ``unexplained`` run raises **L2 for that account only** through
  ``halt_apply`` in the same transaction (R5b, ADR-007), which writes the critical
  ``risk_events`` and ``audit_log`` rows; a ``stale`` run records a ``risk_events`` warning. A
  halt is never lowered here.
- ``v_order_trace``: order -> approval -> request (signal) -> strategy configuration version ->
  model version (always NULL until a model ships). ``security_invoker``: the reader's own
  privileges and row-level security apply to every base table, so a reader sees only its
  session's account. (A definer view would run as the migration role, which is a superuser in
  the compose stack and in CI and so bypasses row-level security: every account's orders would
  show. The cross-account test caught exactly that.) The view never outputs ``client_order_id``,
  ``source_id``, ``exchange_order_id`` or ``trade_id``. It joins an order to its approval by
  ``client_order_id``, and under ``security_invoker`` a reader needs ``SELECT`` on every column the
  view uses, join keys included; so no application role is granted the view in Part A (granting
  ``api_app`` would widen it to ``orders.client_order_id`` and to ``risk_approvals``). It serves
  the owner's incident review; which role reads it, and how, is an open decision.

``trading_app`` reads the runs and writes them through the function; ``risk_app`` reads them to
refuse entries until the account is reconciled (R4a, R5c). Nobody may INSERT, UPDATE or DELETE
directly.

Revision ID: 0019
Revises: 0018 (S4-16 Part A)
Create Date: 2026-12-15
"""

from __future__ import annotations

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE reconciliation_runs (
    id           BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id   UUID        NOT NULL REFERENCES accounts (id),
    run_trigger  TEXT        NOT NULL CHECK (run_trigger IN ('start', 'timer', 'fill')),
    source       TEXT        NOT NULL CHECK (source IN ('testnet', 'simulated')),
    outcome      TEXT        NOT NULL
                             CHECK (outcome IN ('clean', 'explained', 'unexplained', 'stale')),
    differences  JSONB       NOT NULL DEFAULT '[]'::jsonb
                             CHECK (jsonb_typeof(differences) = 'array'),
    balances     JSONB       CHECK (balances IS NULL OR jsonb_typeof(balances) = 'object'),
    fills_through BIGINT     CHECK (fills_through >= 0),
    started_at   TIMESTAMPTZ NOT NULL,
    finished_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK ((outcome = 'stale') = (balances IS NULL)),
    CHECK ((outcome = 'stale') = (fills_through IS NULL)),
    CHECK ((outcome = 'clean') = (jsonb_array_length(differences) = 0)),
    CHECK (started_at <= finished_at)
);
CREATE INDEX reconciliation_runs_account ON reconciliation_runs (account_id, id DESC);
COMMENT ON TABLE reconciliation_runs IS
    'S4-12: one reconciliation of one account (ADR-011); append-only; written by '
    'reconciliation_record';

ALTER TABLE reconciliation_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE reconciliation_runs FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON reconciliation_runs
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

CREATE FUNCTION reconciliation_runs_append_only() RETURNS trigger
    LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'reconciliation_runs is append-only';
END
$$;
CREATE TRIGGER reconciliation_runs_append_only BEFORE UPDATE OR DELETE ON reconciliation_runs
    FOR EACH ROW EXECUTE FUNCTION reconciliation_runs_append_only();

CREATE FUNCTION reconciliation_record(
    account uuid, run_trigger text, source text, outcome text, differences jsonb,
    balances jsonb, fills_through bigint, started_at timestamptz
) RETURNS bigint
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    run_id BIGINT;
BEGIN
    IF reconciliation_record.account IS NULL
       OR reconciliation_record.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    INSERT INTO public.reconciliation_runs
        (account_id, run_trigger, source, outcome, differences, balances, fills_through,
         started_at)
    VALUES (reconciliation_record.account, reconciliation_record.run_trigger,
            reconciliation_record.source, reconciliation_record.outcome,
            coalesce(reconciliation_record.differences, '[]'::jsonb),
            reconciliation_record.balances, reconciliation_record.fills_through,
            reconciliation_record.started_at)
    RETURNING id INTO run_id;
    IF reconciliation_record.outcome = 'unexplained' THEN
        INSERT INTO public.risk_events (account_id, event_type, severity, details)
        VALUES (reconciliation_record.account, 'reconciliation_unexplained', 'critical',
                jsonb_build_object('run_id', run_id, 'source', reconciliation_record.source,
                                   'differences',
                                   jsonb_array_length(reconciliation_record.differences)));
        PERFORM public.halt_apply(reconciliation_record.account, 'L2',
                                  'reconciliation: unexplained difference (run '
                                  || run_id::text || ')',
                                  'reconciler', NULL);
    ELSIF reconciliation_record.outcome = 'stale' THEN
        INSERT INTO public.risk_events (account_id, event_type, severity, details)
        VALUES (reconciliation_record.account, 'reconciliation_stale', 'warning',
                jsonb_build_object('run_id', run_id, 'source', reconciliation_record.source));
    END IF;
    RETURN run_id;
END
$$;

CREATE VIEW v_order_trace WITH (security_invoker = true, security_barrier = true) AS
SELECT o.account_id,
       o.id               AS order_id,
       o.source           AS order_source,
       o.pair,
       o.side,
       o.order_type,
       o.quantity,
       o.price,
       o.state,
       o.created_at       AS order_created_at,
       a.id               AS approval_id,
       a.request_id       AS signal_request_id,
       a.signal_ts,
       a.decided_at       AS approved_at,
       a.strategy,
       a.config_version,
       sc.id              AS strategy_config_id,
       sc.config_hash     AS strategy_config_hash,
       NULL::text         AS model_version
  FROM public.orders o
  LEFT JOIN public.risk_approvals a
         ON a.account_id = o.account_id
        AND a.client_order_id = o.client_order_id
        AND a.decision = 'approve'
  LEFT JOIN public.strategy_configs sc
         ON sc.account_id = o.account_id
        AND sc.strategy = a.strategy
        AND sc.version::text = a.config_version;
COMMENT ON VIEW v_order_trace IS
    'S4-12: order -> approval -> signal -> strategy config version -> model version (NULL)';

REVOKE ALL ON FUNCTION reconciliation_runs_append_only() FROM PUBLIC;
REVOKE ALL ON FUNCTION reconciliation_record(uuid, text, text, text, jsonb, jsonb, bigint,
    timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION reconciliation_record(uuid, text, text, text, jsonb, jsonb, bigint,
    timestamptz) TO trading_app;
GRANT SELECT ON reconciliation_runs TO trading_app, risk_app;
"""

DOWNGRADE = r"""
DROP VIEW v_order_trace;
DROP FUNCTION reconciliation_record(uuid, text, text, text, jsonb, jsonb, bigint, timestamptz);
DROP TABLE reconciliation_runs;
DROP FUNCTION reconciliation_runs_append_only();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
