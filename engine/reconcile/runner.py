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
import logging
import threading
import time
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
    IN_FLIGHT_KINDS,
    Baseline,
    Difference,
    ExchangeView,
    Fill,
    LiveOrder,
    OurView,
    Result,
    SeenTrade,
    classify,
    outcome_of,
)

__all__ = [
    "FIRST_RUN_LOOKBACK",
    "INTERVAL_SECONDS",
    "UNREADABLE",
    "Check",
    "Exchange",
    "Run",
    "Schedule",
    "Source",
    "run",
]

INTERVAL_SECONDS: Final = 60  # ADR-011 R4b
FIRST_RUN_LOOKBACK: Final = timedelta(hours=24)  # trades checked on a first run (no baseline)
Trigger = Literal["start", "timer", "fill"]
Source = Literal["testnet", "simulated"]
UNREADABLE: Final = (OutcomeUnknownError, ExchangeError, KeyError, TypeError, ValueError, OSError)


# S4-13: a further comparison on the same views, inside the same pass and under the same lock.
Check = Callable[[Connection, OurView, ExchangeView, Result], tuple[Difference, ...]]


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
    unconfirmed: bool = False  # one appeared only on the second pass: the next run decides


def _session_account(conn: Connection, account: str) -> None:
    conn.execute(text("SELECT set_config('app.account_id', :a, false)"), {"a": account})


log = logging.getLogger("engine.reconcile")


def _baseline(conn: Connection, account: str) -> Baseline | None:
    """R-1: the latest run that confirmed balances **and** had no in-flight difference (a run
    with one may have confirmed a fill it did not count), with the fills it counted."""
    row = conn.execute(
        text(
            "SELECT balances, started_at, fills_through FROM reconciliation_runs r"
            " WHERE r.account_id = CAST(:a AS uuid) AND r.outcome <> 'stale'"
            " AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r.differences) d"
            "  WHERE d->>'kind' = ANY(:kinds) OR d->>'kind' LIKE 'unconfirmed\\_%')"
            " ORDER BY r.id DESC LIMIT 1"
        ),
        {"a": account, "kinds": sorted(IN_FLIGHT_KINDS)},
    ).first()
    if row is None:
        return None
    balances = {asset: Decimal(str(value)) for asset, value in dict(row.balances).items()}
    return Baseline(balances, row.started_at, int(row.fills_through))


def _ours(conn: Connection, account: str, baseline: Baseline | None) -> OurView:
    """This account's rows only: filtered explicitly as well as by row-level security (R1).
    Fills are counted by id, after the baseline's ``fills_through`` (R-1), never by time."""
    upto = int(
        conn.execute(
            text("SELECT coalesce(max(id), 0) FROM fills WHERE account_id = CAST(:a AS uuid)"),
            {"a": account},
        ).scalar_one()
    )
    live = conn.execute(
        text(
            "SELECT client_order_id, pair, created_at, exchange_order_id FROM orders"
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
                " WHERE f.account_id = CAST(:a AS uuid) AND f.id > :since AND f.id <= :upto"
                " ORDER BY f.id"
            ),
            {"a": account, "since": baseline.fills_through, "upto": upto},
        ).all()
    return OurView(
        live_orders=[
            LiveOrder(r.client_order_id, r.pair, r.created_at, r.exchange_order_id) for r in live
        ],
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
        fills_through=upto,
    )


def _seen(exchange: Exchange, since: datetime, read_at: datetime) -> ExchangeView:
    """Balances first (R-1 race 2: a fill after this read then shows in the trade lists, read
    later, as in flight), then each pair's open orders and trades."""
    balances = exchange.balances()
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
    return ExchangeView(open_ids, trades, balances, exchange.step_sizes(), read_at)


def _record(  # noqa: PLR0913, PLR0917 - one run's columns
    conn: Connection,
    account: str,
    trigger: Trigger,
    source: Source,
    outcome: str,
    differences: list[dict[str, object]],
    balances: dict[str, str] | None,
    fills_through: int | None,
    started_at: datetime,
) -> int:
    return int(
        conn.execute(
            text(
                "SELECT reconciliation_record(CAST(:a AS uuid), :t, :s, :o, CAST(:d AS jsonb),"
                " CAST(:b AS jsonb), :f, :at)"
            ),
            {
                "a": account,
                "t": trigger,
                "s": source,
                "o": outcome,
                "d": json.dumps(differences),
                "b": None if balances is None else json.dumps(balances),
                "f": fills_through,
                "at": started_at,
            },
        ).scalar_one()
    )


def _wait_in_flight() -> None:
    time.sleep(IN_FLIGHT // timedelta(seconds=1))  # the ADR-011 10 s window, once per run


def _confirmed(first: Result, second: Result) -> tuple[Difference, ...]:
    """The second pass's differences, where an unexplained one counts only if the first pass
    had the same unexplained (kind, subject): a difference that appeared during the wait is
    recorded as ``unconfirmed`` (explained) and checked again by the next run."""
    seen_before = {(d.kind, d.subject) for d in first.differences if not d.explained}
    out: list[Difference] = []
    for d in second.differences:
        if d.explained or (d.kind, d.subject) in seen_before:
            out.append(d)
        else:
            out.append(Difference(f"unconfirmed_{d.kind}", True, d.subject, d.detail))
    return tuple(out)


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
    wait: Callable[[], None] = _wait_in_flight,
    check: Check | None = None,
) -> Run:
    """Reconcile one account and record the run. Never places, amends or cancels an order.

    R-1: a pass that finds an unexplained difference waits out the 10 s in-flight window
    (``wait``) and reads everything again; only a difference present in both passes is recorded
    as unexplained (L2). The account lock is held throughout, so no submit races the re-read.

    ``check`` (S4-13, the weekly ledger check) adds its differences to each pass's own."""
    commit = commit or conn.commit
    _session_account(conn, account)
    with follow.account_lock(conn, account, commit):
        started = clock()
        first: Result | None = None
        for attempt in (1, 2):
            if follow_client is not None:
                applied = follow.reconcile(conn, account, follow_client, commit=commit)
                if applied.unknown:
                    return _stale(
                        conn, account, trigger, source, started, commit, "order_lookup_unanswered"
                    )
            baseline = _baseline(conn, account)
            read_at = clock()
            since = (baseline.read_at if baseline else read_at - FIRST_RUN_LOOKBACK) - IN_FLIGHT
            try:
                seen = _seen(exchange, since, read_at)
            except UNREADABLE as error:
                return _stale(
                    conn,
                    account,
                    trigger,
                    source,
                    started,
                    commit,
                    f"exchange_unreadable:{type(error).__name__}",
                )
            ours = _ours(conn, account, baseline)
            result = classify(ours, seen, clock())
            if check is not None:  # S4-13: the ledger's differences count like any other
                found = (*result.differences, *check(conn, ours, seen, result))
                result = Result(outcome_of(found), found, result.balances)
            if result.outcome != "unexplained":
                break
            if attempt == 1:
                first = result
                wait()
                continue
            if first is None:  # pragma: no cover - set by the first pass
                raise RuntimeError("the second pass needs the first")
            differences = _confirmed(first, result)
            result = Result(outcome_of(differences), differences, result.balances)
        balances = {asset: format(value, "f") for asset, value in result.balances.items()}
        records = [d.as_record() for d in result.differences]
        run_id = _record(
            conn,
            account,
            trigger,
            source,
            result.outcome,
            records,
            balances,
            ours.fills_through,
            read_at,
        )
        commit()
        unconfirmed = any(d.kind.startswith("unconfirmed_") for d in result.differences)
        return Run(run_id, result.outcome, len(records), unconfirmed)


def _stale(  # noqa: PLR0913, PLR0917 - one stale run's context
    conn: Connection,
    account: str,
    trigger: Trigger,
    source: Source,
    started: datetime,
    commit: Callable[[], None],
    reason: str,
) -> Run:
    """R5c: the exchange could not be read; recorded with no balance and no fill mark."""
    differences: list[dict[str, object]] = [
        {"kind": "stale", "explained": False, "subject": "exchange", "reason": reason}
    ]
    run_id = _record(conn, account, trigger, source, "stale", differences, None, None, started)
    commit()
    return Run(run_id, "stale", len(differences))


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
        except Exception as error:  # a failed run is stale; the next tick retries
            log.warning("reconcile_failed trigger=%s error_type=%s", trigger, type(error).__name__)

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
