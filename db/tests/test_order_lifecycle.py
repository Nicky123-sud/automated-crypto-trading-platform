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
from collections.abc import Iterator
from decimal import Decimal

import pytest
from engine.execution import lifecycle, order_ids, ratelimit, store
from engine.execution.client import OrderRequest, OutcomeUnknownError
from engine.execution.states import State
from engine.tests.test_execution import FakeExchange, client
from sqlalchemy import Connection, create_engine, text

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
    assert stored.exchange_order_id == seen.exchange_order_id


def test_a_duplicate_request_makes_one_exchange_order_and_one_row(conn: Connection) -> None:
    account = as_engine(conn)
    exchange = FakeExchange()
    c = client(exchange)
    first, _ = lifecycle.submit(
        conn, account, c, request(), source="platform", source_id="ladder-7", commit=noop
    )
    second, _ = lifecycle.submit(
        conn, account, c, request(), source="platform", source_id="ladder-7", commit=noop
    )
    assert first == second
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


def test_r1_reconcile_never_places_a_recorded_order_that_never_reached_the_exchange(
    conn: Connection,
) -> None:
    """R1 (#219): still new and confirmed absent at start means expired, never sent now. The
    caller decides again through the risk service (a halt set during an outage must hold)."""
    account = as_engine(conn)
    order_id = store.create(conn, account, request(), source="platform", source_id="ladder-7")
    exchange = FakeExchange()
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
