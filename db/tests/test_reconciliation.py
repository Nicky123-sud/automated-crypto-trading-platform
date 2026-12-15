"""Migration 0019 and the reconciler against a real database (S4-12 Part A; ADR-011).

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``trading_app`` (or ``risk_app``) with ``SET LOCAL ROLE``. The cross-account probes
for ``reconciliation_runs`` are also in ``test_isolation.py`` (PER_ACCOUNT).
"""

from __future__ import annotations

import inspect
import json
import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from engine.execution.client import ExchangeOrder, ExchangeTrade, OutcomeUnknownError
from engine.execution.states import State
from engine.reconcile import runner
from riskengine import reconciliation as risk_side
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_orders import CID, act_as, an_account, create, fill, move, one

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

RECORD = (
    "SELECT reconciliation_record(CAST(:a AS uuid), :t, 'testnet', :o, CAST(:d AS jsonb),"
    " CAST(:b AS jsonb), CASE WHEN CAST(:o AS text) = 'stale' THEN NULL ELSE 0 END, now())"
)
DIFF = json.dumps([{"kind": "unknown_order", "explained": False, "subject": "BTC/USDT"}])
BAL = json.dumps({"BTC": "1", "ETH": "0", "BNB": "0", "USDT": "100"})


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def not_halted(conn: Connection, account: str) -> None:
    """New accounts start halted; the owner role clears it so a new halt can be seen."""
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("UPDATE halt_state SET halted = FALSE, level = NULL WHERE account_id = :a"),
        {"a": account},
    )


def halt_of(conn: Connection, account: str) -> tuple[object, ...]:
    conn.execute(text("RESET ROLE"))
    return one(
        conn, "SELECT halted, level, set_by FROM halt_state WHERE account_id = :a", a=account
    )


def record(
    conn: Connection, account: str, outcome: str, diff: str = "[]", bal: str | None = BAL
) -> object:
    act_as(conn, account)
    return one(conn, RECORD, a=account, t="timer", o=outcome, d=diff, b=bal)[0]


def events(conn: Connection, account: str) -> list[tuple[str, str]]:
    conn.execute(text("RESET ROLE"))
    rows = conn.execute(
        text(
            "SELECT event_type, severity FROM risk_events WHERE account_id = :a"
            " AND event_type LIKE 'reconciliation%' ORDER BY id"
        ),
        {"a": account},
    ).all()
    return [(r.event_type, r.severity) for r in rows]


def raises(conn: Connection, match: str, sql: str, **params: object) -> None:
    conn.execute(text("SAVEPOINT probe"))
    with pytest.raises(DBAPIError, match=match):
        conn.execute(text(sql), params)
    conn.execute(text("ROLLBACK TO SAVEPOINT probe"))


# The record function ---------------------------------------------------------------------------


def test_a_clean_run_is_recorded_and_raises_nothing(conn: Connection) -> None:
    account = an_account(conn)
    not_halted(conn, account)
    assert isinstance(record(conn, account, "clean"), int)
    assert halt_of(conn, account)[0] is False
    assert events(conn, account) == []


def test_r5b_an_unexplained_run_raises_l2_for_that_account_only(conn: Connection) -> None:
    a, b = an_account(conn), an_account(conn)
    not_halted(conn, a)
    not_halted(conn, b)
    record(conn, a, "unexplained", DIFF)
    assert halt_of(conn, a) == (True, "L2", "reconciler")
    assert halt_of(conn, b)[0] is False  # R1: another account is never touched
    assert events(conn, a) == [("reconciliation_unexplained", "critical")]
    assert events(conn, b) == []
    conn.execute(text("RESET ROLE"))
    (halt_events,) = one(
        conn,
        "SELECT count(*) FROM risk_events WHERE account_id = :a AND event_type = 'halt_set'",
        a=a,
    )
    assert halt_events == 1


def test_an_unexplained_run_never_lowers_a_higher_halt(conn: Connection) -> None:
    account = an_account(conn)
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("UPDATE halt_state SET halted = TRUE, level = 'L3' WHERE account_id = :a"),
        {"a": account},
    )
    record(conn, account, "unexplained", DIFF)
    assert halt_of(conn, account)[:2] == (True, "L3")


def test_r5c_a_stale_run_confirms_no_balance_and_raises_no_halt(conn: Connection) -> None:
    account = an_account(conn)
    not_halted(conn, account)
    record(conn, account, "stale", json.dumps([{"kind": "stale"}]), None)
    assert halt_of(conn, account)[0] is False
    assert events(conn, account) == [("reconciliation_stale", "warning")]
    act_as(conn, account)
    raises(conn, "check constraint", RECORD, a=account, t="timer", o="stale", d="[]", b=BAL)
    raises(conn, "check constraint", RECORD, a=account, t="timer", o="clean", d="[]", b=None)


def test_a_clean_run_cannot_carry_a_difference_nor_an_unexplained_one_none(
    conn: Connection,
) -> None:
    account = an_account(conn)
    act_as(conn, account)
    raises(conn, "check constraint", RECORD, a=account, t="timer", o="clean", d=DIFF, b=BAL)
    raises(conn, "check constraint", RECORD, a=account, t="timer", o="unexplained", d="[]", b=BAL)


def test_r1_a_run_for_another_account_is_refused(conn: Connection) -> None:
    a, b = an_account(conn), an_account(conn)
    act_as(conn, a)
    raises(conn, "the session account only", RECORD, a=b, t="timer", o="clean", d="[]", b=BAL)


def test_r2_runs_are_append_only_and_written_only_through_the_function(conn: Connection) -> None:
    account = an_account(conn)
    record(conn, account, "clean")
    conn.execute(text("RESET ROLE"))
    raises(conn, "append-only", "UPDATE reconciliation_runs SET outcome = 'clean'")
    raises(conn, "append-only", "DELETE FROM reconciliation_runs")
    act_as(conn, account)
    raises(
        conn,
        "permission denied",
        "INSERT INTO reconciliation_runs (account_id, run_trigger, source, outcome, started_at)"
        " VALUES (:a, 'start', 'testnet', 'stale', now())",
        a=account,
    )
    act_as(conn, account, "api_app")
    raises(conn, "permission denied", "SELECT 1 FROM reconciliation_runs")


def test_trading_app_and_risk_app_read_only_their_accounts_runs(conn: Connection) -> None:
    a, b = an_account(conn), an_account(conn)
    record(conn, a, "clean")
    record(conn, b, "clean")
    for role in ("trading_app", "risk_app"):
        act_as(conn, a, role)
        rows = conn.execute(text("SELECT account_id FROM reconciliation_runs")).all()
        assert {str(r.account_id) for r in rows} == {a}


# The trace view --------------------------------------------------------------------------------


def approve(conn: Connection, account: str, cid: str) -> tuple[str, str, str]:
    """An approval row and the strategy configuration it names, written as the owner role."""
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.account_id', :a, true)"), {"a": account})
    (user,) = one(
        conn,
        "SELECT user_id FROM account_memberships WHERE account_id = :a LIMIT 1",
        a=account,
    )
    (config_id,) = one(
        conn,
        "INSERT INTO strategy_configs (account_id, strategy, version, pairs, allocation,"
        " risk_increasing, config_hash, created_by) VALUES (:a, 'trend_ema_rsi', 3,"
        " ARRAY['BTC/USDT'], 0.1, TRUE, repeat('a', 64), :u) RETURNING id",
        a=account,
        u=user,
    )
    request = str(uuid.uuid4())
    (approval,) = one(
        conn,
        "INSERT INTO risk_approvals (account_id, request_id, contract_version, strategy,"
        " config_version, symbol, side, entry_price, stop_price, signal_ts, decision, reasons,"
        " quantity, client_order_id, risk_amount) VALUES (:a, :r, 'v1', 'trend_ema_rsi', '3',"
        " 'BTC/USDT', 'buy', 50000, 49000, now(), 'approve', ARRAY['approved'], 0.002, :c, 2)"
        " RETURNING id",
        a=account,
        r=request,
        c=cid,
    )
    return str(approval), request, str(config_id)


def trace_reader(conn: Connection, account: str) -> None:
    """A role with no superuser rights and no BYPASSRLS, granted the view and its base tables:
    what an application reader granted the view in a later ticket would be (rolled back)."""
    conn.execute(text("RESET ROLE"))
    conn.execute(text("DROP ROLE IF EXISTS trace_probe"))
    conn.execute(text("CREATE ROLE trace_probe NOLOGIN NOBYPASSRLS"))
    for grant in (
        "GRANT SELECT ON v_order_trace TO trace_probe",
        # column-level: only what the view reads (its join keys included)
        "GRANT SELECT (id, account_id, client_order_id, source, pair, side, order_type, quantity,"
        " price, state, created_at) ON orders TO trace_probe",
        "GRANT SELECT (id, account_id, client_order_id, decision, request_id, signal_ts,"
        " decided_at, strategy, config_version) ON risk_approvals TO trace_probe",
        "GRANT SELECT (id, account_id, strategy, version, config_hash) ON strategy_configs"
        " TO trace_probe",
    ):
        conn.execute(text(grant))
    act_as(conn, account, "trace_probe")


def test_the_trace_known_answer(conn: Connection) -> None:
    account = an_account(conn)
    approval, request, config_id = approve(conn, account, CID)
    order = create(conn, account)
    trace_reader(conn, account)
    row = conn.execute(text("SELECT * FROM v_order_trace WHERE order_id = :o"), {"o": order}).one()
    assert str(row.approval_id) == approval
    assert str(row.signal_request_id) == request
    assert (row.strategy, row.config_version) == ("trend_ema_rsi", "3")
    assert str(row.strategy_config_id) == config_id
    assert row.strategy_config_hash == "a" * 64
    assert row.model_version is None
    assert (row.pair, row.state) == ("BTC/USDT", "new")
    withheld = {"client_order_id", "source_id", "exchange_order_id", "trade_id"}
    assert withheld.isdisjoint(row._fields)  # the view never outputs an identifier


def test_an_order_without_an_approval_traces_to_nothing(conn: Connection) -> None:
    account = an_account(conn)
    order = create(conn, account)
    trace_reader(conn, account)
    row = conn.execute(
        text("SELECT approval_id, strategy FROM v_order_trace WHERE order_id = :o"), {"o": order}
    ).one()
    assert (row.approval_id, row.strategy) == (None, None)


def test_r1_the_trace_shows_only_the_sessions_account(conn: Connection) -> None:
    a, b = an_account(conn), an_account(conn)
    approve(conn, a, CID)
    create(conn, a)
    trace_reader(conn, b)
    assert conn.execute(text("SELECT count(*) FROM v_order_trace")).scalar_one() == 0
    act_as(conn, a, "trace_probe")
    assert conn.execute(text("SELECT count(*) FROM v_order_trace")).scalar_one() == 1


def test_the_trace_view_runs_with_the_readers_rights(conn: Connection) -> None:
    conn.execute(text("RESET ROLE"))
    (options,) = one(conn, "SELECT reloptions FROM pg_class WHERE relname = 'v_order_trace'")
    assert isinstance(options, list)
    assert "security_invoker=true" in options
    assert "security_barrier=true" in options


def test_no_application_role_is_granted_the_trace(conn: Connection) -> None:
    account = an_account(conn)
    for role in ("trading_app", "risk_app", "api_app"):
        act_as(conn, account, role)
        raises(conn, "permission denied", "SELECT 1 FROM v_order_trace")


# The runner end to end (a fake exchange; nothing is sent anywhere) ----------------------------

STEPS = {
    "BTC/USDT": Decimal("0.00001"),
    "ETH/USDT": Decimal("0.0001"),
    "BNB/USDT": Decimal("0.001"),
}


@dataclass
class FakeExchange:
    balances_now: dict[str, Decimal] = field(
        default_factory=lambda: {"BTC": Decimal("1"), "USDT": Decimal("1000")}
    )
    open_now: dict[str, list[ExchangeOrder]] = field(default_factory=dict)
    trades_now: dict[str, list[ExchangeTrade]] = field(default_factory=dict)
    down: bool = False

    def open_orders(self, pair: str) -> list[ExchangeOrder]:
        if self.down:
            raise OutcomeUnknownError("down")
        return self.open_now.get(pair, [])

    def trades(self, pair: str, since: datetime) -> list[ExchangeTrade]:
        return self.trades_now.get(pair, [])

    def balances(self) -> dict[str, Decimal]:
        return dict(self.balances_now)

    def step_sizes(self) -> dict[str, Decimal]:
        return dict(STEPS)


def an_open(cid: str, pair: str = "BTC/USDT") -> ExchangeOrder:
    return ExchangeOrder(cid, "1", pair, State.SUBMITTED, "NEW", Decimal("1"), Decimal(0), None)


T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def go(
    conn: Connection,
    account: str,
    exchange: FakeExchange,
    trigger: str = "timer",
    *,
    at: datetime = T0,
) -> runner.Run:
    act_as(conn, account)
    clock = iter(at + timedelta(seconds=i) for i in range(200))
    extra: dict[str, object] = {}
    if "wait" in inspect.signature(runner.run).parameters:  # R-1: the re-read after 10 s
        extra["wait"] = lambda: None
    return runner.run(
        conn,
        account,
        exchange,
        trigger=trigger,  # type: ignore[arg-type]
        source="testnet",
        clock=lambda: next(clock),
        commit=lambda: None,
        **extra,  # type: ignore[arg-type]
    )


def test_runner_first_run_is_clean_then_an_unknown_order_halts_the_account(
    conn: Connection,
) -> None:
    a, b = an_account(conn), an_account(conn)
    not_halted(conn, a)
    not_halted(conn, b)
    exchange = FakeExchange()
    first = go(conn, a, exchange, "start")
    assert (first.outcome, first.differences) == ("clean", 0)
    exchange.open_now = {"ETH/USDT": [an_open("SOMEONE-ELSE", "ETH/USDT")]}
    second = go(conn, a, exchange)
    assert second.outcome == "unexplained"
    assert halt_of(conn, a) == (True, "L2", "reconciler")
    assert halt_of(conn, b)[0] is False
    act_as(conn, a)
    stored = conn.execute(
        text("SELECT outcome, differences, balances FROM reconciliation_runs ORDER BY id")
    ).all()
    assert [r.outcome for r in stored] == ["clean", "unexplained"]
    assert stored[1].differences[0]["kind"] == "unknown_order"
    assert "SOMEONE-ELSE" not in json.dumps(stored[1].differences)  # no identifier recorded
    assert stored[0].balances == {"BTC": "1", "ETH": "0", "BNB": "0", "USDT": "1000"}


def test_runner_r5c_an_unreachable_exchange_is_stale_never_clean(conn: Connection) -> None:
    account = an_account(conn)
    not_halted(conn, account)
    result = go(conn, account, FakeExchange(down=True), "start")
    assert result.outcome == "stale"
    act_as(conn, account)
    row = conn.execute(text("SELECT outcome, balances, differences FROM reconciliation_runs")).one()
    assert (row.outcome, row.balances) == ("stale", None)
    assert row.differences[0]["reason"] == "exchange_unreadable:OutcomeUnknownError"
    assert halt_of(conn, account)[0] is False  # R5c: no L2 on silence alone


def test_runner_a_balance_moved_by_a_recorded_fill_stays_clean(conn: Connection) -> None:
    account = an_account(conn)
    not_halted(conn, account)
    exchange = FakeExchange()
    go(conn, account, exchange, "start")
    order = create(conn, account, cid=CID, quantity="0.002", price="50000.01")
    move(conn, account, order, "submitted", "77")
    fill(conn, account, order, "5", "0.001")  # 0.001 BTC at 50000, fee 0.0000001 BTC
    conn.execute(text("RESET ROLE"))
    # After the start run, and an order old enough not to count as in flight (the database
    # clock, not the test's fixed clock, set created_at).
    conn.execute(
        text("UPDATE fills SET filled_at = '2026-12-15T12:00:30Z' WHERE order_id = :o"),
        {"o": order},
    )
    conn.execute(
        text("UPDATE orders SET created_at = '2026-12-15T11:00:00Z' WHERE id = :o"), {"o": order}
    )
    exchange.balances_now = {
        "BTC": Decimal("1.0009999"),
        "USDT": Decimal("1000") - Decimal("50"),
    }
    exchange.open_now = {"BTC/USDT": [an_open(CID)]}
    exchange.trades_now = {
        "BTC/USDT": [
            ExchangeTrade("BTC/USDT", "5", "77", datetime(2026, 12, 15, 12, 0, 30, tzinfo=UTC))
        ]
    }
    act_as(conn, account)  # as trading_app: never the superuser, which bypasses RLS
    result = runner.run(
        conn,
        account,
        exchange,
        trigger="fill",
        source="testnet",
        clock=lambda: datetime(2026, 12, 15, 12, 1, tzinfo=UTC),
        commit=lambda: None,
    )
    act_as(conn, account)
    stored = conn.execute(
        text("SELECT differences FROM reconciliation_runs ORDER BY id DESC LIMIT 1")
    ).scalar_one()
    assert (result.outcome, result.differences) == ("clean", 0), stored


def test_runner_r1_sees_only_its_account_even_without_row_level_security(
    conn: Connection,
) -> None:
    """R1 does not rest on RLS alone: run as the superuser (which bypasses RLS), another
    account's live order is still not this account's difference."""
    a, b = an_account(conn), an_account(conn)
    not_halted(conn, a)
    create(conn, b, cid="OTHERACCOUNTORDER")  # B's live order, young and not on A's exchange
    conn.execute(text("RESET ROLE"))  # the superuser: RLS does not filter anything now
    conn.execute(text("SELECT set_config('app.account_id', :a, false)"), {"a": a})
    clock = iter(datetime(2026, 12, 15, 12, 0, tzinfo=UTC) + timedelta(seconds=i) for i in range(9))
    result = runner.run(
        conn,
        a,
        FakeExchange(),
        trigger="start",
        source="testnet",
        clock=lambda: next(clock),
        commit=lambda: None,
    )
    assert (result.outcome, result.differences) == ("clean", 0)


# R-1 (Claude Web's review of #309): a fill during a run must not cause a false L2. Each test
# failed on the head before the fix (ffe0506); see the PR for the failing-first run.

BTC_FILL = Decimal("0.001")
FEE = Decimal("0.0000001")  # the test_orders.fill helper's fee, in BTC
B0 = {"BTC": Decimal("1"), "USDT": Decimal("1000")}
AFTER_FILL = {"BTC": Decimal("1") + BTC_FILL - FEE, "USDT": Decimal("1000") - BTC_FILL * 50000}


def live_order(conn: Connection, account: str, *, age: timedelta = timedelta(minutes=5)) -> str:
    order = create(conn, account, cid=CID, quantity="0.002", price="50000.01")
    move(conn, account, order, "submitted", "77")
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("UPDATE orders SET created_at = :at WHERE id = :o"), {"at": T0 - age, "o": order}
    )
    return order


def test_r1_race_1_a_fill_during_the_reads_is_not_counted_twice(conn: Connection) -> None:
    """The fill is recorded before run 1 reads our rows and is already in the balances run 1
    confirms; its time is after run 1's read time. Run 2 must not count it again."""
    account = an_account(conn)
    not_halted(conn, account)
    order = live_order(conn, account)
    fill(conn, account, order, "5", str(BTC_FILL))
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("UPDATE fills SET filled_at = :at WHERE order_id = :o"),
        {"at": T0 + timedelta(seconds=5), "o": order},
    )
    trade = ExchangeTrade("BTC/USDT", "5", "77", T0 + timedelta(seconds=5))
    exchange = FakeExchange(
        balances_now=dict(AFTER_FILL),
        open_now={"BTC/USDT": [an_open(CID)]},
        trades_now={"BTC/USDT": [trade]},
    )
    assert go(conn, account, exchange, "start").outcome in {"clean", "explained"}
    second = go(conn, account, exchange, at=T0 + timedelta(minutes=5))
    assert second.outcome == "clean", second
    assert halt_of(conn, account)[0] is False


@dataclass
class FillsBetweenReads(FakeExchange):
    """A fill lands on the exchange right after its BTC trade list was read."""

    filled: bool = False

    def trades(self, pair: str, since: datetime) -> list[ExchangeTrade]:
        out = super().trades(pair, since)
        if pair == "BTC/USDT" and not self.filled:
            self.filled = True
            self.balances_now = dict(AFTER_FILL)
        return out


def test_r1_race_2_a_fill_between_the_trade_lists_and_the_balances(conn: Connection) -> None:
    account = an_account(conn)
    not_halted(conn, account)
    go(conn, account, FakeExchange(balances_now=dict(B0)), "start")
    racing = FillsBetweenReads(balances_now=dict(B0))
    result = go(conn, account, racing, at=T0 + timedelta(minutes=5))
    assert result.outcome != "unexplained", result
    assert halt_of(conn, account)[0] is False


def test_r1_race_3_an_order_filled_after_the_sync_is_in_flight(conn: Connection) -> None:
    """Our live order is no longer open (it just filled); its trade is in this run's list."""
    account = an_account(conn)
    not_halted(conn, account)
    go(conn, account, FakeExchange(balances_now=dict(B0)), "start")
    live_order(conn, account)
    now = T0 + timedelta(minutes=5)
    trade = ExchangeTrade("BTC/USDT", "9", "77", now - timedelta(seconds=2))
    exchange = FakeExchange(balances_now=dict(AFTER_FILL), trades_now={"BTC/USDT": [trade]})
    result = go(conn, account, exchange, at=now)
    assert result.outcome == "explained", result
    assert halt_of(conn, account)[0] is False


@dataclass
class Transient(FakeExchange):
    """An unknown open order on the first read only (a moment's inconsistency)."""

    reads: int = 0

    def open_orders(self, pair: str) -> list[ExchangeOrder]:
        if pair == "BTC/USDT":
            self.reads += 1
            if self.reads == 1:
                return [an_open("NOT-OURS")]
        return super().open_orders(pair)


def test_r1_a_difference_gone_after_the_in_flight_window_raises_no_halt(conn: Connection) -> None:
    account = an_account(conn)
    not_halted(conn, account)
    go(conn, account, FakeExchange(balances_now=dict(B0)), "start")
    result = go(conn, account, Transient(balances_now=dict(B0)), at=T0 + timedelta(minutes=5))
    assert result.outcome != "unexplained", result
    assert halt_of(conn, account)[0] is False


# The risk service's read (ADR-011 R4a, R4, R5c) -----------------------------------------------


def risk_state(conn: Connection, account: str) -> risk_side.Reconciliation:
    act_as(conn, account, "risk_app")
    row = conn.execute(risk_side._READ, {"a": account}).one()
    return risk_side.Reconciliation(row.last_success_at, row.latest_outcome, row.now)


def start_run(conn: Connection, account: str, outcome: str) -> None:
    act_as(conn, account)
    diff = "[]" if outcome == "clean" else json.dumps([{"kind": "stale"}])
    bal = None if outcome == "stale" else BAL
    one(conn, RECORD.replace(":t", "'start'"), a=account, o=outcome, d=diff, b=bal)


def test_risk_entries_wait_for_a_success_since_the_latest_start(conn: Connection) -> None:
    account = an_account(conn)
    assert risk_side.refusal(risk_state(conn, account)) == risk_side.PENDING  # no run at all
    record(conn, account, "clean")  # a success before any start run counts until a start
    assert risk_side.refusal(risk_state(conn, account)) is None
    start_run(conn, account, "stale")  # a restart whose first run could not read the exchange
    assert risk_side.refusal(risk_state(conn, account)) == risk_side.PENDING
    record(conn, account, "clean")
    assert risk_side.refusal(risk_state(conn, account)) is None


def test_risk_an_unexplained_latest_run_refuses_and_another_account_is_unaffected(
    conn: Connection,
) -> None:
    a, b = an_account(conn), an_account(conn)
    record(conn, a, "clean")
    record(conn, b, "clean")
    record(conn, a, "unexplained", DIFF)
    assert risk_side.refusal(risk_state(conn, a)) == risk_side.UNEXPLAINED
    assert risk_side.refusal(risk_state(conn, b)) is None


def test_risk_a_success_older_than_120_seconds_is_stale(conn: Connection) -> None:
    account = an_account(conn)
    act_as(conn, account)
    one(
        conn,
        "SELECT reconciliation_record(CAST(:a AS uuid), 'timer', 'testnet', 'clean', '[]',"
        " CAST(:b AS jsonb), 0, now() - interval '10 minutes')",
        a=account,
        b=BAL,
    )
    state = risk_state(conn, account)
    # finished_at is the database clock at insert; age it as the owner role would see it
    aged = risk_side.Reconciliation(
        state.last_success_at, state.latest_outcome, state.now + timedelta(seconds=121)
    )
    assert risk_side.refusal(state) is None
    assert risk_side.refusal(aged) == risk_side.STALE


def test_r2_the_risk_read_names_the_account_even_without_row_level_security(
    conn: Connection,
) -> None:
    """#309 review R-2: as the superuser (RLS bypassed), another account's runs never count."""
    a, b = an_account(conn), an_account(conn)
    record(conn, b, "clean")  # B is reconciled; A has no run at all
    conn.execute(text("RESET ROLE"))
    row = conn.execute(risk_side._READ, {"a": a}).one()
    state = risk_side.Reconciliation(row.last_success_at, row.latest_outcome, row.now)
    assert risk_side.refusal(state) == risk_side.PENDING
