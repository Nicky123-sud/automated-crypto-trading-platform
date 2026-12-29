"""A passed strategy test counts only when the owner approves it (S4-28, #426; ADR-019, A78).

- ``g2_records``: what one recorded walk-forward says about **one pair**: the strategy, candle size
  and parameters it stands for, the hash of the tested code, the verdict and the expected edge
  before costs. Append-only, for every role. Research data without an account, like
  ``research_runs``, so no row-level security. Never a parameter value: only their hash (A32).
- ``g2_record_add(run, report)`` is the one way to write it. It takes the stored report itself,
  whose SHA-256 must be the one of the run, and reads **everything** from it. So a caller cannot
  type a verdict, an edge or a code hash. A pair's record is a ``pass`` only if the pair's own
  trades passed and the whole run passed.
- Role ``verdict_app`` (NOLOGIN): may call that function and nothing else. ``research_app``, the
  API, the bot and the feed cannot write a record.
- ``config_g2_records``: which records an approval names, one per pair. Per account, forced
  row-level security. Written only by ``strategy_config_bind_g2``, in the same transaction as the
  approval and with the same security-key assertion. A record on its own never counts.

Decided by the owner on 29 Dec 2026: a walk-forward stands for the parameters of its newest window
(A83, question 4 of ADR-019), and a pair passes only with the whole run (A84).

Revision ID: 0051
Revises: 0048
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "0051"
down_revision = "0048"
branch_labels = None
depends_on = None

UPGRADE = r"""
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'verdict_app') THEN
        CREATE ROLE verdict_app NOLOGIN;
    END IF;
END
$$;
GRANT USAGE ON SCHEMA public TO verdict_app;

CREATE TABLE g2_records (
    id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id         UUID        NOT NULL REFERENCES research_runs (id),
    report_sha256  TEXT        NOT NULL REFERENCES research_artifacts (sha256),
    strategy       TEXT        NOT NULL CHECK (strategy ~ '^[a-z][a-z0-9_]{0,63}$'),
    timeframe      TEXT        NOT NULL CHECK (timeframe IN ('5m', '15m', '1h', '4h', '1d')),
    params_hash    TEXT        NOT NULL CHECK (params_hash ~ '^[0-9a-f]{64}$'),
    code_sha256    TEXT        NOT NULL CHECK (code_sha256 ~ '^[0-9a-f]{64}$'),
    pair           TEXT        NOT NULL CHECK (pair IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')),
    verdict        TEXT        NOT NULL CHECK (verdict IN ('pass', 'fail')),
    trades         INTEGER     NOT NULL CHECK (trades >= 0),
    expected_edge  NUMERIC     CHECK (expected_edge NOT IN ('NaN', 'Infinity', '-Infinity')),
    record_hash    TEXT        NOT NULL CHECK (record_hash ~ '^[0-9a-f]{64}$'),
    ran_at         TIMESTAMPTZ NOT NULL,  -- when the run was stored: what "a later test" means
    created_at     TIMESTAMPTZ NOT NULL,
    UNIQUE (run_id, pair),
    CHECK ((expected_edge IS NULL) = (trades = 0)),
    CHECK (verdict = 'fail' OR trades > 0)
);
COMMENT ON TABLE g2_records IS
    'S4-28: the G2 verdict of one pair of a recorded walk-forward; written only by g2_record_add';
CREATE INDEX g2_records_tested ON g2_records (strategy, timeframe, pair, code_sha256, ran_at);
CREATE TRIGGER g2_records_append_only BEFORE UPDATE OR DELETE ON g2_records
    FOR EACH ROW EXECUTE FUNCTION research_append_only();

CREATE TABLE config_g2_records (
    account_id      UUID        NOT NULL,
    config_id       UUID        NOT NULL,
    pair            TEXT        NOT NULL,
    record_id       UUID        NOT NULL REFERENCES g2_records (id),
    assertion_hash  TEXT        NOT NULL CHECK (assertion_hash ~ '^[0-9a-f]{64}$'),
    bound_at        TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (config_id, pair),
    FOREIGN KEY (config_id, account_id) REFERENCES strategy_configs (id, account_id)
);
COMMENT ON TABLE config_g2_records IS
    'S4-28: the G2 records an approval names; written only by strategy_config_bind_g2';
ALTER TABLE config_g2_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE config_g2_records FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON config_g2_records
    USING (account_id = app_account_id())
    WITH CHECK (account_id = app_account_id());

-- One hash for one set of parameters, however a number is written ("2", "2.0"). Anything that is
-- not a plain number raises, so it is refused.
CREATE FUNCTION g2_params_hash(params jsonb) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT SET search_path = pg_catalog, public AS $$
    SELECT encode(sha256(convert_to(coalesce(
        jsonb_object_agg(p.key, trim_scale(p.value::numeric)::text), '{}'::jsonb)::text, 'UTF8')),
        'hex')
      FROM jsonb_each_text(params) p
$$;

CREATE FUNCTION g2_record_add(run uuid, report bytea)
    RETURNS TABLE (record_id uuid, pair text, verdict text, record_hash text)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    ran public.research_runs%ROWTYPE;
    body JSONB;
    tested JSONB;
    chosen TEXT;
    seen RECORD;
    result TEXT;
    edge NUMERIC;
    trades INTEGER;
    new_id UUID;
BEGIN
    SELECT * INTO ran FROM public.research_runs r WHERE r.id = g2_record_add.run;
    IF NOT FOUND OR ran.run_kind <> 'walk_forward' OR ran.verdict IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'not a judged walk-forward run';
    END IF;
    IF g2_record_add.report IS NULL
       OR encode(sha256(g2_record_add.report), 'hex') <> ran.artifact_sha256 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'not the report of this run';
    END IF;
    body := convert_from(g2_record_add.report, 'UTF8')::jsonb;
    tested := body -> 'tested';
    IF body ->> 'report_version' IS DISTINCT FROM 's3-05/v5'
       OR tested ->> 'strategy' IS DISTINCT FROM ran.strategy
       OR body #>> '{verdict,verdict}' IS DISTINCT FROM ran.verdict
       OR (SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(body -> 'by_pair') k)
          IS DISTINCT FROM (SELECT array_agg(p ORDER BY p) FROM unnest(ran.pairs) p)
       OR jsonb_array_length(body -> 'windows') < 1 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'the report does not match its run';
    END IF;
    chosen := public.g2_params_hash(body #> '{windows,-1,params}');
    IF chosen IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'the report names no parameters';
    END IF;
    FOR seen IN SELECT p.key AS name, p.value AS said FROM jsonb_each(body -> 'by_pair') p
                 ORDER BY p.key LOOP
        edge := (seen.said #>> '{edge_before_costs,average}')::numeric;
        trades := (seen.said #>> '{edge_before_costs,trades}')::integer;
        result := CASE WHEN ran.verdict = 'pass'
                        AND seen.said #>> '{verdict,own_verdict}' = 'pass'
                        AND seen.said #>> '{verdict,with_whole_run}' = 'pass'
                       THEN 'pass' ELSE 'fail' END;
        new_id := gen_random_uuid();
        INSERT INTO public.g2_records
            (id, run_id, report_sha256, strategy, timeframe, params_hash, code_sha256, pair,
             verdict, trades, expected_edge, record_hash, ran_at, created_at)
        VALUES (new_id, ran.id, ran.artifact_sha256, ran.strategy, tested ->> 'timeframe',
                chosen, tested ->> 'code_sha256', seen.name, result, trades, edge,
                encode(sha256(convert_to(jsonb_build_object(
                    'id', new_id, 'run', ran.id, 'report', ran.artifact_sha256,
                    'strategy', ran.strategy, 'timeframe', tested ->> 'timeframe',
                    'params', chosen, 'code', tested ->> 'code_sha256', 'pair', seen.name,
                    'verdict', result, 'trades', trades, 'edge', edge::text)::text, 'UTF8')),
                    'hex'),
                ran.created_at, clock_timestamp())
        ON CONFLICT (run_id, pair) DO NOTHING;
    END LOOP;
    RETURN QUERY SELECT g.id, g.pair, g.verdict, g.record_hash FROM public.g2_records g
                  WHERE g.run_id = ran.id ORDER BY g.pair;
END
$$;

-- A later fail of the same strategy, candle size, pair and code ends a pass, whichever parameters
-- it chose: the test judges the way they are chosen. "Later" is the time of the runs, so the order
-- in which they were recorded changes nothing, and in doubt the fail counts.
CREATE FUNCTION g2_record_stands(record uuid) RETURNS boolean
    LANGUAGE sql STABLE STRICT SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.g2_records g
         WHERE g.id = g2_record_stands.record AND g.verdict = 'pass'
           AND NOT EXISTS (
               SELECT 1 FROM public.g2_records later
                WHERE later.strategy = g.strategy AND later.timeframe = g.timeframe
                  AND later.pair = g.pair AND later.code_sha256 = g.code_sha256
                  AND later.verdict = 'fail' AND later.ran_at >= g.ran_at))
$$;

-- Ties the approval made in this very transaction to the records the owner's key confirmed.
CREATE FUNCTION strategy_config_bind_g2(
    actor uuid, account uuid, config uuid, assertion_hash text, records uuid[], hashes text[]
) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
DECLARE
    target public.strategy_configs%ROWTYPE;
    wanted BIGINT;
    bound BIGINT;
BEGIN
    PERFORM public.strategy_config_require_owner(strategy_config_bind_g2.actor,
                                                 strategy_config_bind_g2.account);
    SELECT c.* INTO target FROM public.strategy_configs c
      JOIN public.config_approvals a ON a.config_id = c.id AND a.account_id = c.account_id
     WHERE c.id = strategy_config_bind_g2.config
       AND c.account_id = strategy_config_bind_g2.account
       AND a.approved_by = strategy_config_bind_g2.actor
       AND a.approved_at = now()
       AND a.assertion_hash = strategy_config_bind_g2.assertion_hash;
    IF NOT FOUND THEN
        RETURN false;
    END IF;
    wanted := cardinality(strategy_config_bind_g2.records);
    IF wanted IS NULL OR wanted < 1
       OR wanted IS DISTINCT FROM cardinality(strategy_config_bind_g2.hashes) THEN
        RETURN false;
    END IF;
    INSERT INTO public.config_g2_records
        (account_id, config_id, pair, record_id, assertion_hash, bound_at)
    SELECT target.account_id, target.id, g.pair, g.id, strategy_config_bind_g2.assertion_hash,
           now()
      FROM unnest(strategy_config_bind_g2.records, strategy_config_bind_g2.hashes)
           AS named (id, hash)
      JOIN public.g2_records g ON g.id = named.id AND g.record_hash = named.hash
     WHERE g.strategy = target.strategy
       AND g.timeframe = public.strategy_config_timeframe(target.timeframe)
       AND g.params_hash = public.g2_params_hash(target.params)
       AND g.pair = ANY (target.pairs)
       AND public.g2_record_stands(g.id)
    ON CONFLICT (config_id, pair) DO NOTHING;
    GET DIAGNOSTICS bound = ROW_COUNT;
    -- All or nothing: the caller rolls the approval back on false.
    RETURN bound = wanted;
END
$$;

REVOKE ALL ON g2_records, config_g2_records FROM PUBLIC;
GRANT SELECT ON g2_records, config_g2_records TO api_app, risk_app;
REVOKE ALL ON FUNCTION g2_params_hash(jsonb), g2_record_add(uuid, bytea), g2_record_stands(uuid),
    strategy_config_bind_g2(uuid, uuid, uuid, text, uuid[], text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION g2_record_add(uuid, bytea) TO verdict_app;
GRANT EXECUTE ON FUNCTION g2_params_hash(jsonb), g2_record_stands(uuid) TO api_app, risk_app;
GRANT EXECUTE ON FUNCTION strategy_config_bind_g2(uuid, uuid, uuid, text, uuid[], text[])
    TO api_app;
"""

DOWNGRADE = r"""
DROP FUNCTION strategy_config_bind_g2(uuid, uuid, uuid, text, uuid[], text[]);
DROP FUNCTION g2_record_stands(uuid);
DROP FUNCTION g2_record_add(uuid, bytea);
DROP FUNCTION g2_params_hash(jsonb);
DROP TABLE config_g2_records;
DROP TABLE g2_records;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'verdict_app') THEN
        REVOKE USAGE ON SCHEMA public FROM verdict_app;
        DROP ROLE verdict_app;
    END IF;
END
$$;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
