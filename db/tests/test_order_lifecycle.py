"""S4-10: the order lifecycle against the real 0017 functions and a mocked exchange.

Covers the acceptance cases that can run without the testnet: a duplicate request makes exactly
one exchange order and one row; a restart mid-order (sent, never answered) reconciles to one, and
an order recorded but never sent is expired, never placed by reconcile (R1);
partial fills move the state and are never counted twice. The same cases run against the testnet
in ``engine/tests/test_testnet_orders.py`` on the owner's machine only.

Each test runs in a transaction that is rolled back; the lifecycle's commits are replaced by
no-ops, so nothing outlives the test.
"""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from engine.execution import follow, lifecycle, order_ids, ratelimit, store
from engine.execution.client import ExchangeOrder, OrderRequest, OutcomeUnknownError, Response
from engine.execution.states import State
from engine.tests.test_execution import FakeExchange, client
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_invitations import add_account, add_user

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)


def noop() -> None:
    return None


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def as_engine(conn: Connection) -> str:
    """A fresh account, and the session acting as trading_app for it."""
    conn.execute(text("RESET ROLE"))
    user, _ = add_user(conn)
    account = str(add_account(conn, user))
    conn.execute(text("SELECT set_config('app.account_id', :v, true)"), {"v": account})
    conn.execute(text('SET LOCAL ROLE "trading_app"'))
    return account


def request(scope: str = "1", quantity: str = "0.002") -> OrderRequest:
    cid = order_ids.client_order_id("killswitch", "ladder-7", scope)
    return OrderRequest(
        "BTC/USDT", "sell", "limit", Decimal(quantity), cid, price=Decimal("50000.01")
    )


def count_orders(conn: Connection) -> int:
    return int(conn.execute(text("SELECT count(*) FROM orders")).scalar_one())


def test_a_submitted_order_is_recorded_with_its_exchange_id(conn: Connection) -> None:
    account = as_engine(conn)
    exchange = FakeExchange()
    order_id, seen = lifecycle.submit(
        conn,
        account,
        client(exchange),
        request(),
        source="platform",
        source_id="ladder-7",
        commit=noop,
    )
    (stored,) = store.live_orders(conn)
    assert stored.id == order_id and stored.state == State.SUBMITTED
    assert seen is not None and stored.exchange_order_id == seen.exchange_order_id


def test_a_duplicate_request_makes_one_exchange_order_and_one_row(conn: Connection) -> None:
    account = as_engine(conn)
    exchange = FakeExchange()
    c = client(exchange)
    first, _ = lifecycle.submit(
        conn, account, c, request(), source="platform", source_id="ladder-7", commit=noop
    )
    second, seen = lifecycle.submit(
        conn, account, c, request(), source="platform", source_id="ladder-7", commit=noop
    )
    assert first == second and seen is None
    assert exchange.sends() == 1 and len(exchange.orders) == 1
    assert count_orders(conn) == 1


def test_a_restart_mid_order_reconciles_to_exactly_one(conn: Connection) -> None:
    account = as_engine(conn)
    exchange = FakeExchange(script=["ok", "timeout_after"] + ["timeout"] * 8)
    c = client(exchange, max_attempts=2)
    # The send reached the exchange, but no answer came back and every lookup timed out: the
    # process gives up (a crash would look the same) with the order still recorded as new.
    with pytest.raises(OutcomeUnknownError):
        lifecycle.submit(
            conn, account, c, request(), source="platform", source_id="ladder-7", commit=noop
        )
    (stored,) = store.live_orders(conn)
    assert stored.state == State.NEW and len(exchange.orders) == 1
    # After the restart the exchange answers again: the order is found, never sent twice.
    exchange.script.clear()
    result = lifecycle.reconcile(conn, account, client(exchange), commit=noop, rollback=noop)
    assert (result.applied, result.expired_unplaced, result.missing, result.unknown) == (1, 0, 0, 0)
    assert exchange.sends() == 1 and len(exchange.orders) == 1
    (stored,) = store.live_orders(conn)
    assert stored.state == State.SUBMITTED


def test_td50_an_order_absent_too_soon_after_its_send_is_kept_until_it_shows_up(
    conn: Connection,
) -> None:
    """The send is still on its way: expiring the row now would lose sight of the order."""
    account = as_engine(conn)
    exchange = FakeExchange(script=["ok", "timeout"])
    with pytest.raises(OutcomeUnknownError):
        lifecycle.submit(
            conn,
            account,
            client(exchange),
            request(),
            source="platform",
            source_id="l",
            commit=noop,
        )
    result = lifecycle.reconcile(conn, account, client(exchange), commit=noop, rollback=noop)
    assert (result.expired_unplaced, result.unknown) == (0, 1)
    (stored,) = store.live_orders(conn)
    assert stored.state == State.NEW and exchange.sends() == 1
    client(exchange).place(request())  # now the exchange has it
    result = lifecycle.reconcile(conn, account, client(exchange), commit=noop, rollback=noop)
    assert result.applied == 1
    (stored,) = store.live_orders(conn)
    assert stored.state == State.SUBMITTED


def test_td50_a_second_submit_never_sends_an_order_whose_first_send_is_unanswered(
    conn: Connection,
) -> None:
    """The first send may still arrive: a second one would be a second order."""
    account = as_engine(conn)
    exchange = FakeExchange(script=["ok", "timeout"])
    for _ in range(2):
        with pytest.raises(OutcomeUnknownError):
            lifecycle.submit(
                conn,
                account,
                client(exchange),
                request(),
                source="platform",
                source_id="l",
                commit=noop,
            )
    assert exchange.sends() == 1 and count_orders(conn) == 1
    (stored,) = store.live_orders(conn)
    assert stored.state == State.NEW


def test_td50_a_second_submit_never_sends_an_order_already_expired(
    conn: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sending it would put an order on the exchange that the final row cannot follow."""
    account = as_engine(conn)
    exchange = FakeExchange()
    recorded = store.create(conn, account, request(), source="platform", source_id="l")
    monkeypatch.setattr(follow, "UNPLACED_AFTER", timedelta(0))
    lifecycle.reconcile(conn, account, client(exchange), commit=noop, rollback=noop)
    again, seen = lifecycle.submit(
        conn, account, client(exchange), request(), source="platform", source_id="l", commit=noop
    )
    assert (again, seen) == (recorded, None)
    assert exchange.sends() == 0 and exchange.orders == {}
    assert store.state_of(conn, request().client_order_id) == State.EXPIRED


def test_r1_reconcile_never_places_a_recorded_order_that_never_reached_the_exchange(
    conn: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R1 (#219): still new and confirmed absent at start means expired, never sent now. The
    caller decides again through the risk service (a halt set during an outage must hold)."""
    account = as_engine(conn)
    order_id = store.create(conn, account, request(), source="platform", source_id="ladder-7")
    exchange = FakeExchange()
    monkeypatch.setattr(follow, "UNPLACED_AFTER", timedelta(0))  # TD-50: old enough
    result = lifecycle.reconcile(conn, account, client(exchange), commit=noop, rollback=noop)
    assert (result.applied, result.expired_unplaced, result.missing, result.unknown) == (0, 1, 0, 0)
    assert exchange.sends() == 0 and exchange.orders == {}
    state, reason = conn.execute(
        text(
            "SELECT o.state, t.reason FROM orders o JOIN order_transitions t ON t.order_id = o.id"
            " WHERE o.id = :o ORDER BY t.id DESC LIMIT 1"
        ),
        {"o": str(order_id)},
    ).one()
    assert (state, reason) == ("expired", "not placed before restart; not re-sent")
    again = lifecycle.reconcile(conn, account, client(exchange), commit=noop, rollback=noop)
    assert again == lifecycle.Reconciled()  # nothing live is left; still nothing sent
    assert exchange.sends() == 0


def test_r2_a_refusal_after_an_unanswered_send_leaves_the_row_new_for_reconcile(
    conn: Connection,
) -> None:
    account = as_engine(conn)
    # The send reaches the exchange, no answer arrives, then the lookup is refused (-1021).
    exchange = FakeExchange(script=["ok", "timeout_after", "-1021"])
    with pytest.raises(OutcomeUnknownError):
        lifecycle.submit(
            conn,
            account,
            client(exchange),
            request(),
            source="platform",
            source_id="ladder-7",
            commit=noop,
        )
    (stored,) = store.live_orders(conn)
    assert stored.state == State.NEW  # never recorded as rejected
    result = lifecycle.reconcile(conn, account, client(exchange), commit=noop, rollback=noop)
    assert result.applied == 1 and exchange.sends() == 1
    (stored,) = store.live_orders(conn)
    assert stored.state == State.SUBMITTED


def test_r4_an_open_breaker_during_reconcile_is_rolled_back_and_the_loop_goes_on(
    conn: Connection,
) -> None:
    account = as_engine(conn)
    for scope in ("1", "2"):
        order_id = store.create(
            conn, account, request(scope), source="platform", source_id=f"ladder-{scope}"
        )
        store.transition(conn, account, order_id, State.SUBMITTED, exchange_order_id=scope)
    breaker = ratelimit.CircuitBreaker(threshold=1, cooldown_ms=60_000, clock=lambda: 0)
    breaker.failure("down")
    rollbacks: list[int] = []
    result = lifecycle.reconcile(
        conn,
        account,
        client(FakeExchange(), breaker=breaker),
        commit=noop,
        rollback=lambda: rollbacks.append(1),
    )
    assert result.unknown == 2 and len(rollbacks) == 2  # both orders tried, neither aborted it


def test_a_once_submitted_order_missing_on_the_exchange_is_reported_not_resent(
    conn: Connection,
) -> None:
    account = as_engine(conn)
    order_id = store.create(conn, account, request(), source="platform", source_id="ladder-7")
    store.transition(conn, account, order_id, State.SUBMITTED, exchange_order_id="1")
    exchange = FakeExchange()
    result = lifecycle.reconcile(conn, account, client(exchange), commit=noop, rollback=noop)
    assert result.missing == 1 and exchange.sends() == 0


def test_partial_fills_move_the_state_and_are_counted_once(conn: Connection) -> None:
    account = as_engine(conn)
    trade = {
        "id": 1,
        "qty": "0.0005",
        "price": "50000.01",
        "commission": "0.025",
        "commissionAsset": "USDT",
        "time": 1_700_000_000_000,
    }
    exchange = FakeExchange(fill_on_create="PARTIALLY_FILLED", executed="0.0005", trades=[trade])
    c = client(exchange)
    order_id, _ = lifecycle.submit(
        conn, account, c, request(), source="platform", source_id="ladder-7", commit=noop
    )
    (stored,) = store.live_orders(conn)
    assert stored.state == State.PARTIALLY_FILLED and stored.filled_quantity == stored.quantity / 4
    # The rest fills; reconcile reads both trades and records only the new one.
    exchange.orders[stored.client_order_id] |= {"status": "FILLED", "executedQty": "0.002"}
    exchange.trades.append({**trade, "id": 2, "qty": "0.0015"})
    lifecycle.reconcile(conn, account, c, commit=noop, rollback=noop)
    assert store.live_orders(conn) == []
    state, filled = conn.execute(
        text("SELECT state, CAST(filled_quantity AS text) FROM orders WHERE id = :o"),
        {"o": str(order_id)},
    ).one()
    assert (state, filled) == ("filled", "0.0020")


def test_a_cancel_on_the_exchange_is_applied(conn: Connection) -> None:
    account = as_engine(conn)
    exchange = FakeExchange()
    c = client(exchange)
    lifecycle.submit(
        conn, account, c, request(), source="platform", source_id="ladder-7", commit=noop
    )
    c.cancel("BTC/USDT", request().client_order_id)
    lifecycle.reconcile(conn, account, c, commit=noop, rollback=noop)
    assert store.live_orders(conn) == []


def test_a_definitive_refusal_with_no_earlier_send_is_recorded_as_rejected(
    conn: Connection,
) -> None:
    from engine.execution.client import ExchangeError, Response  # noqa: PLC0415

    class Refusing(FakeExchange):
        def _handle(self, method: str, path: str, params: dict[str, str]) -> Response:
            if method == "POST":
                return Response(400, {}, b'{"code":-1013,"msg":"Filter failure: LOT_SIZE"}')
            return super()._handle(method, path, params)

    account = as_engine(conn)
    with pytest.raises(ExchangeError):
        lifecycle.submit(
            conn,
            account,
            client(Refusing()),
            request(),
            source="platform",
            source_id="ladder-7",
            commit=noop,
        )
    state = conn.execute(text("SELECT state FROM orders")).scalar_one()
    assert state == "rejected" and store.live_orders(conn) == []


def test_td47_an_accepted_order_with_an_unreadable_answer_stays_new(conn: Connection) -> None:
    """The exchange took the order; its answer, and the lookups after it, cannot be read."""

    class Garbled(FakeExchange):
        readable = False

        def _order_json(self, order: dict[str, Any]) -> bytes:
            return super()._order_json(order) if self.readable else b"<html>"

    account, exchange = as_engine(conn), Garbled()
    c = client(exchange)
    with pytest.raises(OutcomeUnknownError):
        lifecycle.submit(
            conn, account, c, request(), source="platform", source_id="ladder-7", commit=noop
        )
    (stored,) = store.live_orders(conn)
    assert stored.state == State.NEW and exchange.sends() == 1
    exchange.readable = True
    lifecycle.reconcile(conn, account, c, commit=noop, rollback=noop)
    (stored,) = store.live_orders(conn)
    assert stored.state == State.SUBMITTED and exchange.sends() == 1


def test_an_order_the_exchange_reports_rejected_is_recorded_as_rejected(conn: Connection) -> None:
    account = as_engine(conn)
    exchange = FakeExchange(fill_on_create="REJECTED")
    lifecycle.submit(
        conn,
        account,
        client(exchange),
        request(),
        source="platform",
        source_id="ladder-7",
        commit=noop,
    )
    assert conn.execute(text("SELECT state FROM orders")).scalar_one() == "rejected"


# --- R5 (#219): reconcile never expires an order whose send is still in progress -------------
#
# These tests commit on separate sessions, as the engine and a restarted reconciler would. Each
# uses a fresh account, so its rows are invisible to every other test (row-level security);
# order_transitions is append-only, so the committed rows stay in the throwaway database.


class HeldSend(FakeExchange):
    """The exchange takes the order, but its answer is held until ``release`` is set."""

    def __init__(self) -> None:
        super().__init__()
        self.in_send = threading.Event()
        self.release = threading.Event()

    def _handle(self, method: str, path: str, params: dict[str, str]) -> Response:
        result = super()._handle(method, path, params)
        if method == "POST":
            self.in_send.set()
            assert self.release.wait(30), "the test never released the send"
        return result


def committed_account() -> str:
    assert URL is not None
    engine = create_engine(URL)
    with engine.begin() as setup:
        user, _ = add_user(setup)
        account = str(add_account(setup, user))
    engine.dispose()
    return account


def engine_session(engine: Engine, account: str) -> Connection:
    """A session acting as trading_app for ``account`` across commits (as the engine does)."""
    session = engine.connect()
    session.execute(text("SELECT set_config('app.account_id', :v, false)"), {"v": account})
    session.execute(text('SET ROLE "trading_app"'))
    session.commit()
    return session


def advisory_waiters(engine: Engine) -> int:
    with engine.connect() as probe:
        return int(
            probe.execute(
                text(
                    "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory'"
                    " AND NOT granted AND classid = :ns"
                ),
                {"ns": lifecycle.LOCK_NAMESPACE},
            ).scalar_one()
        )


def stored_state(engine: Engine, account: str) -> list[str]:
    with engine_session(engine, account) as probe:
        return [str(s) for s in probe.execute(text("SELECT state FROM orders")).scalars()]


def test_r5_a_reconcile_during_an_in_flight_send_waits_and_then_applies_the_send() -> None:
    assert URL is not None
    account = committed_account()
    engine = create_engine(URL)
    exchange = HeldSend()
    order = request(f"r5-{uuid.uuid4().hex[:8]}")
    submitted: list[tuple[object, ExchangeOrder | None]] = []
    reconciled: list[lifecycle.Reconciled] = []
    sender, reconciler = engine_session(engine, account), engine_session(engine, account)
    try:

        def send() -> None:
            submitted.append(
                lifecycle.submit(
                    sender, account, client(exchange), order, source="platform", source_id="r5"
                )
            )

        def restart_reconcile() -> None:
            reconciled.append(lifecycle.reconcile(reconciler, account, client(exchange)))

        sending = threading.Thread(target=send)
        sending.start()
        assert exchange.in_send.wait(10), "the send never reached the exchange"
        # The row is committed as new and its POST is in flight: now a reconcile starts.
        assert stored_state(engine, account) == ["new"]
        reconciling = threading.Thread(target=restart_reconcile)
        reconciling.start()
        reconciling.join(timeout=1)
        assert reconciling.is_alive(), "reconcile must wait for the in-flight send"
        assert advisory_waiters(engine) >= 1  # it waits on the account's lifecycle lock
        assert stored_state(engine, account) == ["new"]  # left new, never expired
        exchange.release.set()
        sending.join(timeout=10)
        reconciling.join(timeout=10)
        assert not sending.is_alive() and not reconciling.is_alive()
    finally:
        exchange.release.set()
        sender.close()
        reconciler.close()
    sent = submitted[0][1]
    assert sent is not None and sent.state == State.SUBMITTED
    assert stored_state(engine, account) == ["submitted"]  # the send's result was applied
    (result,) = reconciled
    assert (result.applied, result.expired_unplaced, result.missing, result.unknown) == (1, 0, 0, 0)
    assert exchange.sends() == 1 and len(exchange.orders) == 1  # R1 holds: nothing re-sent
    engine.dispose()


def test_r5_the_lock_is_released_after_an_unknown_outcome_so_reconcile_runs_at_once() -> None:
    assert URL is not None
    account = committed_account()
    engine = create_engine(URL)
    exchange = FakeExchange(script=["ok", "timeout_after"] + ["timeout"] * 8)
    with engine_session(engine, account) as sender:
        with pytest.raises(OutcomeUnknownError):
            lifecycle.submit(
                sender,
                account,
                client(exchange, max_attempts=2),
                request(f"r5-{uuid.uuid4().hex[:8]}"),
                source="platform",
                source_id="r5",
            )
        # The session that gave up is still open, yet another session gets the lock at once.
        with engine_session(engine, account) as other:
            other.execute(text("SET lock_timeout = '2s'"))
            exchange.script.clear()
            result = lifecycle.reconcile(other, account, client(exchange))
    assert result.applied == 1 and exchange.sends() == 1
    assert stored_state(engine, account) == ["submitted"]
    engine.dispose()


def test_r5_a_failed_transaction_invalidates_the_session_so_the_lock_is_released() -> None:
    assert URL is not None
    account = committed_account()
    engine = create_engine(URL)
    session = engine_session(engine, account)
    with (
        pytest.raises(DBAPIError, match="division by zero"),
        lifecycle.account_lock(session, account),
    ):
        session.execute(text("SELECT 1 / 0"))  # the transaction is now aborted
    assert session.invalidated
    session.close()
    with engine.connect() as other:
        key = {"ns": lifecycle.LOCK_NAMESPACE, "key": lifecycle.lock_key(account)}
        assert other.execute(text("SELECT pg_try_advisory_lock(:ns, :key)"), key).scalar_one()
        other.execute(text("SELECT pg_advisory_unlock(:ns, :key)"), key)
    engine.dispose()


def test_r5_lock_keys_are_stable_32_bit_and_differ_per_account() -> None:
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    assert lifecycle.lock_key(a) == lifecycle.lock_key(a)
    assert -(2**31) <= lifecycle.lock_key(a) < 2**31
    assert lifecycle.lock_key(a) != lifecycle.lock_key(b)
