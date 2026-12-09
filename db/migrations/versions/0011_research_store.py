"""Research store catalog: metadata of research artifacts and runs (S3-10, #56; A42, A32).

A42: the bodies (datasets, reports, tuned parameters, later models) live in the object store
(``backtest.store``: a local directory outside the repository, or a private S3 bucket); PostgreSQL
holds **metadata only**: what was stored, by whom it can be found (content hash), and the
queryable outcome of each run. Never a report body and never a tuned parameter value (A32): a
run records its configuration's hash, and the values stay in the store.

- ``research_artifacts``: one row per stored object, keyed by its SHA-256 (content-addressed).
- ``research_runs``: one row per research run (backtest, walk-forward, Monte Carlo, calibration):
  strategy, period, pairs, configuration and inputs hashes, the artifact holding its report, a
  verdict and metrics as Decimal strings.
- Role ``research_app`` (NOLOGIN): INSERT and SELECT only. ``api_app``: SELECT only (S3-11 pages).
  Both tables are **append-only**: a trigger refuses UPDATE and DELETE for every role, the
  owner included, so a stored result cannot be rewritten after the fact.
- Platform-level research data with no ``account_id``: it belongs to no user's account, so no
  row-level security (ADR-012 applies RLS to per-account tables).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-09
"""

from __future__ import annotations

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

UPGRADE = r"""
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'research_app') THEN
        CREATE ROLE research_app NOLOGIN;
    END IF;
END
$$;
GRANT USAGE ON SCHEMA public TO research_app;

CREATE TABLE research_artifacts (
    sha256       TEXT        PRIMARY KEY CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    kind         TEXT        NOT NULL
                             CHECK (kind IN ('dataset', 'report', 'params', 'model', 'log')),
    size_bytes   BIGINT      NOT NULL CHECK (size_bytes >= 0),
    backend      TEXT        NOT NULL CHECK (backend IN ('file', 's3')),
    object_key   TEXT        NOT NULL CHECK (length(object_key) BETWEEN 64 AND 1024),
    inputs_hash  TEXT        CHECK (inputs_hash ~ '^[0-9a-f]{64}$'),
    code_commit  TEXT        CHECK (code_commit ~ '^[0-9a-f]{40}$'),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE research_runs (
    id               UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    strategy         TEXT        NOT NULL CHECK (strategy ~ '^[a-z][a-z0-9_]{0,63}$'),
    run_kind         TEXT        NOT NULL
                                 CHECK (run_kind IN ('backtest', 'walk_forward', 'monte_carlo',
                                                     'calibration')),
    period_start     TIMESTAMPTZ NOT NULL,
    period_end       TIMESTAMPTZ NOT NULL,
    pairs            TEXT[]      NOT NULL
                                 CHECK (cardinality(pairs) >= 1
                                        AND pairs <@ ARRAY['BTC/USDT', 'ETH/USDT', 'BNB/USDT']),
    config_hash      TEXT        NOT NULL CHECK (config_hash ~ '^[0-9a-f]{64}$'),
    inputs_hash      TEXT        NOT NULL CHECK (inputs_hash ~ '^[0-9a-f]{64}$'),
    artifact_sha256  TEXT        NOT NULL REFERENCES research_artifacts (sha256),
    verdict          TEXT        CHECK (verdict IN ('pass', 'fail', 'inconclusive')),
    metrics          JSONB       NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(metrics) = 'object'),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (period_start < period_end)
);
CREATE INDEX research_runs_strategy_created ON research_runs (strategy, created_at);

-- Append-only, for every role (the owner included).
CREATE FUNCTION research_append_only() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'research tables are append-only (%)', TG_OP;
END
$$;
CREATE TRIGGER research_artifacts_append_only BEFORE UPDATE OR DELETE ON research_artifacts
    FOR EACH ROW EXECUTE FUNCTION research_append_only();
CREATE TRIGGER research_runs_append_only BEFORE UPDATE OR DELETE ON research_runs
    FOR EACH ROW EXECUTE FUNCTION research_append_only();

REVOKE ALL ON research_artifacts, research_runs FROM PUBLIC;
GRANT INSERT, SELECT ON research_artifacts, research_runs TO research_app;
GRANT SELECT ON research_artifacts, research_runs TO api_app;
"""

DOWNGRADE = r"""
DROP TABLE research_runs;
DROP TABLE research_artifacts;
DROP FUNCTION research_append_only();
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'research_app') THEN
        REVOKE USAGE ON SCHEMA public FROM research_app;
        DROP ROLE research_app;
    END IF;
END
$$;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
