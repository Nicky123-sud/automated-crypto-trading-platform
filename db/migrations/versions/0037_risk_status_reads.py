"""What the risk and positions pages read (S4-17 Part A, #297; S4-18, #298; ADR-011, ADR-017).

The reads write, decide and halt nothing. ``api_app`` still has no access to
``risk_approvals``, ``risk_events``, ``reconciliation_runs`` or ``bot_heartbeats``. The functions
return named columns only and answer for the session's own account only (SQLSTATE 42501 otherwise);
the ``practice_`` ones also refuse an account that is not a practice account.

- ``practice_exposure``: per pair, what the books hold, the approved entries that may still fill
  (the same rule as the risk service's exposure caps; a test compares the two) and the last bid;
- ``practice_open_fills``: the fills behind each open holding, since the pair was last flat;
- ``practice_watch``: when the books were last compared, when the bot was last heard, and the time
  of the last complete list of open orders taken from it;
- ``risk_event_page``: the account's newest risk events: type, severity, pair and fixed reason
  words. Any other detail stays in the database.

``practice_order_lists.taken_at`` is that time. ``listed_at`` cannot serve: a fill's report moves it
too (0029), and a fill says nothing about the other open orders. ``practice_order_list_begin`` sets
the new column and is otherwise unchanged. A row from before has none until the bot's next list.

``api_app`` may also read when and why a day was paused (``daily_loss_pauses``, four columns, under
the table's forced row-level security).

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

UPGRADE = r"""
ALTER TABLE practice_order_lists ADD COLUMN taken_at TIMESTAMPTZ;

CREATE OR REPLACE FUNCTION practice_order_list_begin(account uuid, listed_at timestamptz)
    RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM public.practice_require(practice_order_list_begin.account);
    PERFORM public.practice_lock(practice_order_list_begin.account);
    IF practice_order_list_begin.listed_at IS NULL
       OR practice_order_list_begin.listed_at > clock_timestamp() + interval '60 seconds'
    THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'the list needs a time, not in future';
    END IF;
    INSERT INTO public.practice_order_lists AS l (account_id, listed_at, taken_at)
    VALUES (practice_order_list_begin.account, practice_order_list_begin.listed_at,
            least(practice_order_list_begin.listed_at, clock_timestamp()))
    ON CONFLICT (account_id) DO UPDATE
       SET listed_at = excluded.listed_at, taken_at = excluded.taken_at
     WHERE l.listed_at < excluded.listed_at;
    RETURN FOUND;
END
$$;

CREATE FUNCTION practice_exposure(account uuid)
    RETURNS TABLE (symbol text, held numeric, pending numeric, bid numeric, marked_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
BEGIN
    PERFORM public.practice_require(practice_exposure.account);
    RETURN QUERY
    SELECT m.symbol, coalesce(b.total, 0), coalesce(w.notional, 0), k.bid, k.marked_at
      FROM (VALUES ('BTC/USDT'), ('ETH/USDT'), ('BNB/USDT')) AS m (symbol)
      LEFT JOIN public.practice_balances(practice_exposure.account) b
             ON b.asset = split_part(m.symbol, '/', 1)
      LEFT JOIN public.practice_marks k ON k.symbol = m.symbol
      LEFT JOIN (
          SELECT a.symbol, sum((a.quantity - coalesce(f.filled, 0)) * a.entry_price) AS notional
            FROM public.risk_approvals a
            LEFT JOIN (SELECT p.approval_id, sum(p.quantity) AS filled
                         FROM public.practice_fills p
                        WHERE p.account_id = practice_exposure.account
                        GROUP BY p.approval_id) f ON f.approval_id = a.id
           WHERE a.account_id = practice_exposure.account AND a.decision = 'approve'
             AND a.decided_at > clock_timestamp() - interval '15 minutes'
             AND a.quantity > coalesce(f.filled, 0)
             AND NOT EXISTS (SELECT 1 FROM public.practice_orders o
                              WHERE o.account_id = practice_exposure.account
                                AND o.approval_id = a.id AND o.state <> 'submitted')
           GROUP BY a.symbol) w ON w.symbol = m.symbol
     ORDER BY m.symbol;
END
$$;

CREATE FUNCTION practice_open_fills(account uuid)
    RETURNS TABLE (symbol text, side text, quantity numeric, price numeric, fee numeric,
                   filled_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
BEGIN
    PERFORM public.practice_require(practice_open_fills.account);
    RETURN QUERY
    WITH running AS (
        SELECT p.id, p.symbol, sum(CASE p.side WHEN 'buy' THEN p.quantity ELSE -p.quantity END)
                   OVER (PARTITION BY p.symbol ORDER BY p.id) AS held
          FROM public.practice_fills p WHERE p.account_id = practice_open_fills.account
    ), flat AS (
        SELECT r.symbol, max(r.id) AS id FROM running r WHERE r.held = 0 GROUP BY r.symbol
    )
    SELECT p.symbol, p.side, p.quantity, p.price, p.fee, p.filled_at
      FROM public.practice_fills p LEFT JOIN flat ON flat.symbol = p.symbol
     WHERE p.account_id = practice_open_fills.account AND p.id > coalesce(flat.id, 0)
     ORDER BY p.id;
END
$$;

-- compared_at: the latest successful comparison since the latest start (ADR-011 R4a).
CREATE FUNCTION practice_watch(account uuid)
    RETURNS TABLE (outcome text, compared_at timestamptz, heard_at timestamptz,
                   orders_at timestamptz)
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
BEGIN
    PERFORM public.practice_require(practice_watch.account);
    RETURN QUERY
    SELECT (SELECT r.outcome FROM public.reconciliation_runs r
             WHERE r.account_id = practice_watch.account ORDER BY r.id DESC LIMIT 1),
           (SELECT max(r.finished_at) FROM public.reconciliation_runs r
             WHERE r.account_id = practice_watch.account AND r.outcome IN ('clean', 'explained')
               AND r.id >= coalesce((SELECT max(s.id) FROM public.reconciliation_runs s
                                      WHERE s.account_id = practice_watch.account
                                        AND s.run_trigger = 'start'), 0)),
           (SELECT h.heard_at FROM public.bot_heartbeats h
             WHERE h.account_id = practice_watch.account),
           (SELECT l.taken_at FROM public.practice_order_lists l
             WHERE l.account_id = practice_watch.account);
END
$$;

CREATE FUNCTION risk_event_page(account uuid, rows integer)
    RETURNS TABLE (occurred_at timestamptz, event_type text, severity text, pair text,
                   reasons text[])
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
BEGIN
    IF risk_event_page.account IS NULL
       OR risk_event_page.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'the session account only';
    END IF;
    RETURN QUERY
    SELECT e.occurred_at, e.event_type, e.severity,
           CASE WHEN e.details->>'pair' IN ('BTC/USDT', 'ETH/USDT', 'BNB/USDT')
                THEN e.details->>'pair' END,
           ARRAY(SELECT w.word
                   FROM jsonb_array_elements_text(
                       CASE WHEN jsonb_typeof(e.details->'reasons') = 'array'
                            THEN e.details->'reasons'
                            WHEN jsonb_typeof(e.details->'reason') = 'string'
                            THEN jsonb_build_array(e.details->'reason')
                            ELSE '[]'::jsonb END) WITH ORDINALITY AS w (word, place)
                  WHERE w.word ~ '^[a-z][a-z0-9_]{0,63}$' ORDER BY w.place)
      FROM public.risk_events e
     WHERE e.account_id = risk_event_page.account
     ORDER BY e.id DESC LIMIT least(greatest(risk_event_page.rows, 0), 100);
END
$$;

CREATE INDEX risk_events_newest ON risk_events (account_id, id DESC);

REVOKE ALL ON FUNCTION practice_exposure(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_open_fills(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_watch(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION risk_event_page(uuid, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION practice_exposure(uuid), practice_open_fills(uuid), practice_watch(uuid),
    risk_event_page(uuid, integer) TO api_app;
GRANT SELECT (account_id, trading_day, reason, paused_at) ON daily_loss_pauses TO api_app;
"""

DOWNGRADE = r"""
REVOKE SELECT (account_id, trading_day, reason, paused_at) ON daily_loss_pauses FROM api_app;
DROP INDEX risk_events_newest;
DROP FUNCTION risk_event_page(uuid, integer);
DROP FUNCTION practice_watch(uuid);
DROP FUNCTION practice_open_fills(uuid);
DROP FUNCTION practice_exposure(uuid);

CREATE OR REPLACE FUNCTION practice_order_list_begin(account uuid, listed_at timestamptz)
    RETURNS boolean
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

ALTER TABLE practice_order_lists DROP COLUMN taken_at;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
