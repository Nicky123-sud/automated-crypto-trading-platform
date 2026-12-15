"""Run and schedule the reconciliation of one account (S4-12 Part A; ADR-011 R1 to R7).

:func:`run` reconciles **one account** (R1): under the S4-10 account lock (submit and reconcile
never race), it first brings our live orders to the exchange's view (``follow.reconcile``, which
never places an order; the reconciler never imports the placing ``lifecycle``), then reads the
exchange (open orders, trades, balances, step sizes; read-only calls) and our rows, classifies
the differences (:mod:`engine.reconcile.classify`) and records the run through
``reconciliation_record``, which raises L2 for this account in the same transaction when a
difference is unexplained.

If any exchange read fails, answers with an error or answers incompletely, the run is
**stale** (R5c): recorded as such, with no balances confirmed, never as "no difference". The
risk service refuses entries until a run succeeds again (R4a: after every start; R4: within 120
seconds).

:class:`Schedule` runs it on start, every 60 seconds and on every fill event (R4).

The connection acts as ``trading_app`` with ``app.account_id`` set **for the session**, as in
``engine.execution.follow``. Nothing here reads Freqtrade's database (R3).
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Final, Literal, Protocol

from sqlalchemy import Connection, Row, text

from engine.execution import follow
from engine.execution.client import (
    PAIRS,
    ExchangeError,
    ExchangeOrder,
    ExchangeTrade,
    OutcomeUnknownError,
    TestnetClient,
)
from engine.execution.hosts import VENUE
from engine.execution.store import LIVE_STATES
from engine.reconcile.classify import (
    IN_FLIGHT,
    Baseline,
    ExchangeView,
    Fill,
    LiveOrder,
    OurView,
    SeenTrade,
    classify,
)

__all__ = ["FIRST_RUN_LOOKBACK", "INTERVAL_SECONDS", "Exchange", "Run", "Schedule", "run"]

INTERVAL_SECONDS: Final = 60  # ADR-011 R4b
FIRST_RUN_LOOKBACK: Final = timedelta(hours=24)  # trades checked on a first run (no baseline)
Trigger = Literal["start", "timer", "fill"]
Source = Literal["testnet", "simulated"]
UNREADABLE: Final = (OutcomeUnknownError, ExchangeError, KeyError, TypeError, ValueError, OSError)


class Exchange(Protocol):
    """The read-only calls the reconciler uses (``TestnetClient`` has them)."""

    def open_orders(self, pair: str) -> list[ExchangeOrder] | tuple[ExchangeOrder, ...]: ...
    def trades(self, pair: str, since: datetime) -> list[ExchangeTrade]: ...
    def balances(self) -> dict[str, Decimal]: ...
    def step_sizes(self) -> dict[str, Decimal]: ...


@dataclass(frozen=True)
class Run:
    run_id: int
    outcome: str
    differences: int


def _session_account(conn: Connection, account: str) -> None:
    conn.execute(text("SELECT set_config('app.account_id', :a, false)"), {"a": account})


def _baseline(conn: Connection, account: str) -> Baseline | None:
    row = conn.execute(
        text(
            "SELECT balances, started_at FROM reconciliation_runs"
            " WHERE account_id = CAST(:a AS uuid) AND outcome <> 'stale' ORDER BY id DESC LIMIT 1"
        ),
        {"a": account},
    ).first()
    if row is None:
        return None
    balances = {asset: Decimal(str(value)) for asset, value in dict(row.balances).items()}
    return Baseline(balances, row.started_at)


def _ours(conn: Connection, account: str, baseline: Baseline | None, read_at: datetime) -> OurView:
    """This account's rows only: filtered explicitly as well as by row-level security (R1)."""
    live = conn.execute(
        text(
            "SELECT client_order_id, pair, created_at FROM orders"
            " WHERE account_id = CAST(:a AS uuid) AND venue = :venue AND state = ANY(:states)"
        ),
        {"a": account, "venue": VENUE, "states": [str(s) for s in LIVE_STATES]},
    ).all()
    issued = conn.execute(
        text(
            "SELECT client_order_id, exchange_order_id FROM orders"
            " WHERE account_id = CAST(:a AS uuid) AND venue = :venue"
        ),
        {"a": account, "venue": VENUE},
    ).all()
    recorded = conn.execute(
        text(
            "SELECT o.exchange_order_id, f.trade_id FROM fills f JOIN orders o"
            " ON o.id = f.order_id AND o.account_id = f.account_id"
            " WHERE f.account_id = CAST(:a AS uuid) AND o.exchange_order_id IS NOT NULL"
        ),
        {"a": account},
    ).all()
    fills: Sequence[Row[Any]] = []
    if baseline is not None:
        fills = conn.execute(
            text(
                "SELECT o.pair, o.side, f.quantity, f.price, f.fee, f.fee_asset, f.filled_at"
                " FROM fills f JOIN orders o ON o.id = f.order_id AND o.account_id = f.account_id"
                " WHERE f.account_id = CAST(:a AS uuid) AND f.filled_at > :since"
                " AND f.filled_at <= :until ORDER BY f.filled_at, f.id"
            ),
            {"a": account, "since": baseline.read_at, "until": read_at},
        ).all()
    return OurView(
        live_orders=[LiveOrder(r.client_order_id, r.pair, r.created_at) for r in live],
        issued_client_ids=frozenset(r.client_order_id for r in issued),
        order_ids={r.exchange_order_id: r.client_order_id for r in issued if r.exchange_order_id},
        recorded_trades=frozenset((r.exchange_order_id, r.trade_id) for r in recorded),
        fills_since_baseline=[
            Fill(
                r.pair,
                r.side,
                Decimal(r.quantity),
                Decimal(r.price),
                Decimal(r.fee),
                r.fee_asset,
                r.filled_at,
            )
            for r in fills
        ],
        baseline=baseline,
    )


def _seen(exchange: Exchange, since: datetime, read_at: datetime) -> ExchangeView:
    open_ids: dict[str, str] = {}
    trades: list[SeenTrade] = []
    for pair in PAIRS:
        for order in exchange.open_orders(pair):
            if order.pair != pair:
                raise ExchangeError(200, None, "an open order of another pair")
            open_ids[order.client_order_id] = pair
        trades += [
            SeenTrade(t.pair, t.trade_id, t.exchange_order_id, t.at)
            for t in exchange.trades(pair, since)
        ]
    balances = exchange.balances()
    return ExchangeView(open_ids, trades, balances, exchange.step_sizes(), read_at)


def _record(  # noqa: PLR0913, PLR0917 - one run's columns
    conn: Connection,
    account: str,
    trigger: Trigger,
    source: Source,
    outcome: str,
    differences: list[dict[str, object]],
    balances: dict[str, str] | None,
    started_at: datetime,
) -> int:
    return int(
        conn.execute(
            text(
                "SELECT reconciliation_record(CAST(:a AS uuid), :t, :s, :o, CAST(:d AS jsonb),"
                " CAST(:b AS jsonb), :at)"
            ),
            {
                "a": account,
                "t": trigger,
                "s": source,
                "o": outcome,
                "d": json.dumps(differences),
                "b": None if balances is None else json.dumps(balances),
                "at": started_at,
            },
        ).scalar_one()
    )


def run(  # noqa: PLR0913 - the session, the account, the exchange and the run's context
    conn: Connection,
    account: str,
    exchange: Exchange,
    *,
    trigger: Trigger,
    source: Source,
    clock: Callable[[], datetime],
    follow_client: TestnetClient | None = None,
    commit: Callable[[], None] | None = None,
) -> Run:
    """Reconcile one account and record the run. Never places, amends or cancels an order."""
    commit = commit or conn.commit
    _session_account(conn, account)
    with follow.account_lock(conn, account, commit):
        started = clock()
        stale_reason: str | None = None
        if follow_client is not None:
            applied = follow.reconcile(conn, account, follow_client, commit=commit)
            if applied.unknown:
                stale_reason = "order_lookup_unanswered"
        seen: ExchangeView | None = None
        baseline = _baseline(conn, account)
        read_at = clock()
        if stale_reason is None:
            since = (baseline.read_at if baseline else read_at - FIRST_RUN_LOOKBACK) - IN_FLIGHT
            try:
                seen = _seen(exchange, since, read_at)
            except UNREADABLE as error:
                stale_reason = f"exchange_unreadable:{type(error).__name__}"
        if seen is None:
            differences: list[dict[str, object]] = [
                {"kind": "stale", "explained": False, "subject": "exchange", "reason": stale_reason}
            ]
            run_id = _record(conn, account, trigger, source, "stale", differences, None, started)
            commit()
            return Run(run_id, "stale", len(differences))
        result = classify(_ours(conn, account, baseline, read_at), seen, clock())
        balances = {asset: format(value, "f") for asset, value in result.balances.items()}
        records = [d.as_record() for d in result.differences]
        run_id = _record(conn, account, trigger, source, result.outcome, records, balances, read_at)
        commit()
        return Run(run_id, result.outcome, len(records))


class Schedule:
    """R4: a run on start, then every 60 seconds, and at once after each fill event.

    ``reconcile(trigger)`` performs one run; ``sleep(seconds, wake)`` waits on ``wake`` (a fill
    event sets it) for at most ``seconds``. A run that raises is retried on the next tick; the
    risk service keeps refusing entries meanwhile (no successful run within 120 seconds).
    """

    def __init__(self, reconcile: Callable[[Trigger], object]) -> None:
        self._reconcile = reconcile
        self._fill = threading.Event()
        self.runs: list[Trigger] = []

    def on_fill(self) -> None:
        """Call on every fill event (the order paths, S4-11's stream): reconcile now."""
        self._fill.set()

    def _once(self, trigger: Trigger) -> None:
        self.runs.append(trigger)
        try:
            self._reconcile(trigger)
        except Exception:
            return

    def serve(self, stop: threading.Event, ticks: int | None = None) -> None:
        """Run on start, then until ``stop`` is set (or ``ticks`` waits, for tests)."""
        self._once("start")
        waited = 0
        while not stop.is_set() and (ticks is None or waited < ticks):
            woken = self._fill.wait(INTERVAL_SECONDS)
            waited += 1
            if stop.is_set():
                return
            if woken:
                self._fill.clear()
                self._once("fill")
            else:
                self._once("timer")
