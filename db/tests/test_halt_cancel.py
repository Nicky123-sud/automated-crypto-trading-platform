"""S4-07b (#235): on an L2 halt, an account's open entry orders are cancelled; nothing else.

A mocked exchange (``engine.tests.test_execution.FakeExchange``); nothing is sent anywhere.
Each test runs in a rolled-back transaction; the code under test runs as ``trading_app`` (the
superuser would bypass row-level security).
"""

from __future__ import annotations

import http.client
import io
import os
from collections.abc import Iterator, Mapping
from decimal import Decimal
from email.message import Message
from typing import Any

import pytest
from engine.execution import client as client_module
from engine.execution import halt_cancel
from engine.execution.client import Response
from engine.tests.test_execution import FakeExchange, client
from sqlalchemy import Connection, create_engine, text

from .test_orders import act_as, an_account, move, one

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

VENUE = "binance-spot-testnet"


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def noop() -> None:
    return None


def order(  # noqa: PLR0913 - one argument per column the tests vary
    conn: Connection,
    exchange: FakeExchange,
    account: str,
    cid: str,
    exchange_id: int,
    *,
    side: str = "buy",
    exchange_type: str = "LIMIT",
    sent: bool = True,
) -> str:
    act_as(conn, account)
    (order_id,) = one(
        conn,
        "SELECT order_create(CAST(:a AS uuid), :v, :c, 'freqtrade', :c, 'BTC/USDT', :s, 'limit',"
        " 0.001, 1.00)",
        a=account,
        v=VENUE,
        c=cid,
        s=side,
    )
    if not sent:  # H-3: still ``new`` here, and the exchange never received it
        return str(order_id)
    move(conn, account, str(order_id), "submitted", str(exchange_id))
    exchange.orders[cid] = {
        "symbol": "BTCUSDT",
        "orderId": exchange_id,
        "clientOrderId": cid,
        "price": "1.00",
        "origQty": "0.001",
        "executedQty": "0",
        "status": "NEW",
        "type": exchange_type,
        "side": side.upper(),
        "orderListId": -1,
    }
    return str(order_id)


def halt(conn: Connection, account: str | None, level: str = "L2") -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text(
            "UPDATE halt_state SET halted = TRUE, level = :l WHERE account_id IS NOT DISTINCT FROM"
            " CAST(:a AS uuid)"
        ),
        {"a": account, "l": level},
    )


def clear(conn: Connection, account: str) -> None:
    """The account's row and the platform's (which starts halted) cleared, inside the test's
    rolled-back transaction, so only the halts a test sets are in force."""
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text(
            "UPDATE halt_state SET halted = FALSE, level = NULL"
            " WHERE account_id = :a OR account_id IS NULL"
        ),
        {"a": account},
    )


def run(conn: Connection, account: str, exchange: FakeExchange) -> halt_cancel.Cancelled:
    act_as(conn, account)
    return halt_cancel.cancel_entries_on_halt(conn, account, client(exchange), commit=noop)


def state(conn: Connection, order_id: str) -> Any:
    conn.execute(text("RESET ROLE"))
    return one(conn, "SELECT state FROM orders WHERE id = :o", o=order_id)[0]


def deletes(exchange: FakeExchange) -> int:
    return sum(1 for method, _ in exchange.requests if method == "DELETE")


def test_l2_cancels_the_entries_and_keeps_the_stop_and_the_exit(conn: Connection) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    e1 = order(conn, exchange, account, "ENTRYONE", 101)
    e2 = order(conn, exchange, account, "ENTRYTWO", 102)
    stop = order(conn, exchange, account, "STOPORDER", 103, exchange_type="STOP_LOSS_LIMIT")
    exit_ = order(conn, exchange, account, "EXITORDER", 104, side="sell")
    halt(conn, account)
    result = run(conn, account, exchange)
    assert (result.cancelled, result.kept, result.failed) == (2, 1, 0)
    assert (state(conn, e1), state(conn, e2)) == ("cancelled", "cancelled")
    assert (state(conn, stop), state(conn, exit_)) == ("submitted", "submitted")
    assert exchange.orders["STOPORDER"]["status"] == "NEW"  # never cancelled (A53)
    assert exchange.orders["EXITORDER"]["status"] == "NEW"  # exits stay possible
    assert deletes(exchange) == 2
    conn.execute(text("RESET ROLE"))
    (details,) = one(
        conn,
        "SELECT details FROM audit_log WHERE account_id = :a AND action = 'halt.cancel_entries'",
        a=account,
    )
    assert details == {
        "cancelled": 2,
        "kept": 1,
        "failed": 0,
        "unrecorded": 0,
        "not_sent": 0,
        "source": "testnet",
    }


def test_a_second_pass_sends_no_duplicate_cancel(conn: Connection) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    order(conn, exchange, account, "ENTRYONE", 101)
    halt(conn, account)
    assert run(conn, account, exchange).cancelled == 1
    before = deletes(exchange)
    again = run(conn, account, exchange)
    assert (again.cancelled, again.kept, again.failed) == (0, 0, 0)
    assert deletes(exchange) == before


@pytest.mark.parametrize("level", [None, "L1"])
def test_without_an_l2_halt_nothing_is_sent(conn: Connection, level: str | None) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    entry = order(conn, exchange, account, "ENTRYONE", 101)
    if level is not None:
        halt(conn, account, level)
    assert run(conn, account, exchange) == halt_cancel.Cancelled()
    assert exchange.requests == [] or deletes(exchange) == 0
    assert state(conn, entry) == "submitted"


def test_a_platform_l2_halt_cancels_the_entries_too(conn: Connection) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    order(conn, exchange, account, "ENTRYONE", 101)
    halt(conn, None)  # the platform row; rolled back with the test
    assert run(conn, account, exchange).cancelled == 1


def test_a_failed_cancel_keeps_the_halt_and_raises_a_critical_event(conn: Connection) -> None:
    account, exchange = an_account(conn), FakeExchange(script=["5xx"] * 40)
    clear(conn, account)
    entry = order(conn, exchange, account, "ENTRYONE", 101)
    halt(conn, account)
    result = run(conn, account, exchange)
    assert (result.cancelled, result.failed) == (0, 1)
    assert state(conn, entry) == "submitted"
    conn.execute(text("RESET ROLE"))
    halted, level = one(
        conn, "SELECT halted, level FROM halt_state WHERE account_id = :a", a=account
    )
    assert (halted, level) == (True, "L2")
    (count,) = one(
        conn,
        "SELECT count(*) FROM risk_events WHERE account_id = :a AND event_type ="
        " 'halt_cancel_failed' AND severity = 'critical'",
        a=account,
    )
    assert count == 1


def test_another_accounts_orders_are_untouched(conn: Connection) -> None:
    a, b = an_account(conn), an_account(conn)
    exchange = FakeExchange()
    clear(conn, a)
    clear(conn, b)
    order(conn, exchange, a, "ENTRYOFA", 101)
    theirs = order(conn, exchange, b, "ENTRYOFB", 202)
    halt(conn, a)
    assert run(conn, a, exchange).cancelled == 1
    assert state(conn, theirs) == "submitted"
    assert exchange.orders["ENTRYOFB"]["status"] == "NEW"
    assert run(conn, b, exchange) == halt_cancel.Cancelled()  # B is not halted


def test_b1_a_pass_leaves_the_callers_scope_and_no_platform_audit_row_visible(
    conn: Connection,
) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    order(conn, exchange, account, "ENTRYONE", 101)
    halt(conn, None)  # a platform L2: the pass must read the platform row, then drop the scope
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("INSERT INTO audit_log (account_id, actor, action) VALUES (NULL, 'probe', 'probe')")
    )
    act_as(conn, account)
    # Postgres keeps a custom setting defined once it has been set, even if rolled back: unset
    # (NULL) then reads as ''. Both mean "no platform scope"; compare them normalised.
    (before,) = one(conn, "SELECT coalesce(current_setting('app.scope', true), '')")
    assert (
        halt_cancel.cancel_entries_on_halt(conn, account, client(exchange), commit=noop).cancelled
        == 1
    )
    (after,) = one(conn, "SELECT coalesce(current_setting('app.scope', true), '')")
    assert after == before
    (platform_rows,) = one(conn, "SELECT count(*) FROM audit_log WHERE account_id IS NULL")
    assert platform_rows == 0  # trading_app still cannot see a platform audit row


def test_b2_even_a_superuser_session_cancels_only_this_accounts_entries(
    conn: Connection,
) -> None:
    """Row-level security is bypassed by the superuser; the explicit account filter is not."""
    a, b = an_account(conn), an_account(conn)
    exchange = FakeExchange()
    clear(conn, a)
    clear(conn, b)
    order(conn, exchange, a, "ENTRYOFA", 101)
    theirs = order(conn, exchange, b, "ENTRYOFB", 202)
    halt(conn, a)
    conn.execute(text("RESET ROLE"))  # the superuser: RLS filters nothing now
    result = halt_cancel.cancel_entries_on_halt(conn, a, client(exchange), commit=noop)
    assert result.cancelled == 1
    assert state(conn, theirs) == "submitted"
    assert exchange.orders["ENTRYOFB"]["status"] == "NEW"


def events(conn: Connection, account: str) -> list[tuple[str, str, str | None]]:
    conn.execute(text("RESET ROLE"))
    rows = conn.execute(
        text(
            "SELECT event_type, severity, details->>'error_type' AS error FROM risk_events"
            " WHERE account_id = :a AND event_type LIKE 'halt_cancel%' ORDER BY id"
        ),
        {"a": account},
    ).all()
    return [(r.event_type, r.severity, r.error) for r in rows]


def test_h1_an_order_still_open_after_the_cancel_is_a_failure(conn: Connection) -> None:
    """Every DELETE goes unanswered and the lookup shows the order as it was: still open."""
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    entry = order(conn, exchange, account, "ENTRYONE", 101)
    halt(conn, account)
    exchange.script = ["ok", *["timeout"] * client(exchange).max_attempts]
    assert run(conn, account, exchange) == halt_cancel.Cancelled(failed=1)
    assert exchange.orders["ENTRYONE"]["status"] == "NEW"
    assert state(conn, entry) == "submitted"
    assert events(conn, account) == [("halt_cancel_failed", "critical", "OrderStillOpen")]
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1)  # the next pass
    assert state(conn, entry) == "cancelled"


class Trades(FakeExchange):
    """The trades read answers as told; everything else is the ordinary fake."""

    answer: Response | None = None

    def _handle(self, method: str, path: str, params: dict[str, str]) -> Response:
        if path == "/api/v3/myTrades" and self.answer is not None:
            return self.answer
        return super()._handle(method, path, params)


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (Response(503, {}, b"{}"), "OutcomeUnknownError"),
        (Response(400, {}, b'{"code":-1021,"msg":"no"}'), "ExchangeError"),
        (Response(200, {}, b"[{}]"), "KeyError"),
        (  # the database refuses this fill (a quantity of zero)
            Response(
                200,
                {},
                b'[{"id":1,"qty":"0","price":"1","commission":"0","commissionAsset":"USDT",'
                b'"time":1700000000000}]',
            ),
            None,
        ),
    ],
)
def test_h2_an_unreadable_fill_does_not_stop_the_pass(
    conn: Connection, answer: Response, error: str | None
) -> None:
    account, exchange = an_account(conn), Trades()
    clear(conn, account)
    first = order(conn, exchange, account, "ENTRYONE", 101)
    second = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    exchange.orders["ENTRYONE"].update(status="PARTIALLY_FILLED", executedQty="0.0005")
    exchange.answer = answer
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, unrecorded=1)
    assert exchange.orders["ENTRYTWO"]["status"] == "CANCELED"
    assert (state(conn, first), state(conn, second)) == ("submitted", "cancelled")
    [(kind, severity, seen)] = events(conn, account)
    assert (kind, severity) == ("halt_cancel_unrecorded", "warning")
    assert error is None or seen == error
    # The next pass records it, with no second DELETE that could do anything.
    fill = b'[{"id":1,"qty":"0.0005","price":"1","commission":"0","commissionAsset":"USDT",'
    exchange.answer = Response(200, {}, fill + b'"time":1700000000000}]')
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1)
    assert state(conn, first) == "cancelled"


# --- TD-39 (#319): findings H-3, H-4 and H-5 of the review of #316 ----------------------------


def trade(qty: str, trade_id: int = 1) -> dict[str, Any]:
    return {
        "id": trade_id,
        "qty": qty,
        "price": "1",
        "commission": "0",
        "commissionAsset": "USDT",
        "time": 1700000000000,
    }


@pytest.mark.parametrize("field", ["executedQty", "origQty", "price"])
def test_h4_a_number_that_is_not_a_number_does_not_stop_the_pass(
    conn: Connection, field: str
) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    odd = order(conn, exchange, account, "ENTRYONE", 101)
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    exchange.orders["ENTRYONE"][field] = "1.2.3"  # decimal.InvalidOperation, not ValueError
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, failed=1)
    assert (state(conn, odd), state(conn, healthy)) == ("submitted", "cancelled")
    assert exchange.orders["ENTRYTWO"]["status"] == "CANCELED"
    assert events(conn, account) == [("halt_cancel_failed", "critical", "InvalidOperation")]


def test_h4_an_unreadable_number_in_the_trades_is_unrecorded(conn: Connection) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    odd = order(conn, exchange, account, "ENTRYONE", 101)
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    exchange.orders["ENTRYONE"].update(status="FILLED", executedQty="0.001")
    exchange.trades = [trade("abc")]
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, unrecorded=1)
    assert (state(conn, odd), state(conn, healthy)) == ("submitted", "cancelled")
    assert events(conn, account) == [("halt_cancel_unrecorded", "warning", "InvalidOperation")]


def test_h5_filled_with_no_trades_is_unrecorded_then_recorded(conn: Connection) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    filled = order(conn, exchange, account, "ENTRYONE", 101)
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    exchange.orders["ENTRYONE"].update(status="FILLED", executedQty="0.001")
    assert exchange.trades == []  # the trades are not visible yet
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, unrecorded=1)
    assert (state(conn, filled), state(conn, healthy)) == ("submitted", "cancelled")
    assert events(conn, account) == [("halt_cancel_unrecorded", "warning", "FillsMissingError")]
    # The next pass records it once the trades appear, and counts it then.
    exchange.trades = [trade("0.001")]
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1)
    assert state(conn, filled) == "filled"
    assert run(conn, account, exchange) == halt_cancel.Cancelled()  # nothing left to do


def test_h5_a_partial_fill_cancelled_without_its_trades_is_not_lost(conn: Connection) -> None:
    """Without the read-back the row would go ``cancelled`` with no fill, and no later pass would
    look at it again."""
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    partial = order(conn, exchange, account, "ENTRYONE", 101)
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    exchange.orders["ENTRYONE"].update(status="PARTIALLY_FILLED", executedQty="0.0005")
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, unrecorded=1)
    assert exchange.orders["ENTRYONE"]["status"] == "CANCELED"
    assert (state(conn, partial), state(conn, healthy)) == ("submitted", "cancelled")
    exchange.trades = [trade("0.0005")]
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1)
    assert state(conn, partial) == "cancelled"
    conn.execute(text("RESET ROLE"))
    (recorded,) = one(conn, "SELECT filled_quantity FROM orders WHERE id = :o", o=partial)
    assert Decimal(str(recorded)) == Decimal("0.0005")


def test_h3_a_never_sent_order_is_not_a_failure_and_is_left_alone(conn: Connection) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    unsent = order(conn, exchange, account, "ENTRYNEW", 101, sent=False)
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    for _ in range(2):  # every pass says the same, and never a critical event
        result = run(conn, account, exchange)
        assert result.not_sent == 1 and result.failed == 0
    assert state(conn, unsent) == "new"  # never expired or re-sent here (R1 owns it)
    assert state(conn, healthy) == "cancelled"
    assert "ENTRYNEW" not in exchange.orders and exchange.sends() == 0
    assert events(conn, account) == [
        ("halt_cancel_not_sent", "info", None),
        ("halt_cancel_not_sent", "info", None),
    ]
    conn.execute(text("RESET ROLE"))
    rows = conn.execute(
        text(
            "SELECT details FROM audit_log WHERE account_id = :a"
            " AND action = 'halt.cancel_entries' ORDER BY id"
        ),
        {"a": account},
    ).all()
    assert [r.details["not_sent"] for r in rows] == [1, 1]
    assert rows[0].details["cancelled"] == 1


def test_h3_a_submitted_order_absent_on_the_exchange_is_still_a_failure(conn: Connection) -> None:
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    gone = order(conn, exchange, account, "ENTRYONE", 101)
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    del exchange.orders["ENTRYONE"]  # we recorded it as on the exchange; now it is not
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, failed=1)
    assert (state(conn, gone), state(conn, healthy)) == ("submitted", "cancelled")
    assert events(conn, account) == [("halt_cancel_failed", "critical", "NotOnExchangeError")]


def test_h3_a_never_sent_order_the_exchange_does_show_is_cancelled(conn: Connection) -> None:
    """The answer was lost when it was sent: the exchange has it, so it is cancelled as usual."""
    account, exchange = an_account(conn), FakeExchange()
    clear(conn, account)
    unsent = order(conn, exchange, account, "ENTRYNEW", 101, sent=False)
    exchange.orders["ENTRYNEW"] = {
        "symbol": "BTCUSDT",
        "orderId": 101,
        "clientOrderId": "ENTRYNEW",
        "price": "1.00",
        "origQty": "0.001",
        "executedQty": "0",
        "status": "NEW",
        "type": "LIMIT",
        "side": "BUY",
        "orderListId": -1,
    }
    halt(conn, account)
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1)
    assert state(conn, unsent) == "cancelled"


def test_an_order_answer_of_the_wrong_shape_does_not_stop_the_pass(conn: Connection) -> None:
    class Odd(FakeExchange):
        def _order_json(self, order: dict[str, Any]) -> bytes:
            return b"[]" if order["clientOrderId"] == "ENTRYONE" else super()._order_json(order)

    account, exchange = an_account(conn), Odd()
    clear(conn, account)
    odd = order(conn, exchange, account, "ENTRYONE", 101)
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, failed=1)
    assert (state(conn, odd), state(conn, healthy)) == ("submitted", "cancelled")
    assert events(conn, account) == [("halt_cancel_failed", "critical", "AttributeError")]


@pytest.mark.parametrize(
    ("cut_on", "error"), [("GET", "OutcomeUnknownError"), ("DELETE", "OrderStillOpen")]
)
def test_an_answer_cut_short_does_not_stop_the_pass(
    conn: Connection, monkeypatch: pytest.MonkeyPatch, cut_on: str, error: str
) -> None:
    class CutShort(io.BytesIO):
        status, headers = 200, Message()

        def read(self, size: int | None = -1) -> bytes:
            raise http.client.IncompleteRead(b"{")

    class Exchange(FakeExchange):
        """One order's answers come through the real transport, which finds them cut short."""

        def __call__(
            self, method: str, url: str, headers: Mapping[str, str], timeout: int
        ) -> Response:
            if method == cut_on and "ENTRYONE" in url:
                return client_module.urllib_transport(method, url, headers, timeout)
            return super().__call__(method, url, headers, timeout)

    monkeypatch.setattr(client_module._OPENER, "open", lambda request, timeout: CutShort())
    account, exchange = an_account(conn), Exchange()
    clear(conn, account)
    cut = order(conn, exchange, account, "ENTRYONE", 101)
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    halt(conn, account)
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, failed=1)
    assert (state(conn, cut), state(conn, healthy)) == ("submitted", "cancelled")
    assert events(conn, account) == [("halt_cancel_failed", "critical", error)]


def test_h3_a_new_order_seen_open_and_then_gone_is_still_a_failure(conn: Connection) -> None:
    """The first lookup showed it open, so it was sent: its absence afterwards is no comfort."""

    class Vanishes(FakeExchange):
        def _handle(self, method: str, path: str, params: dict[str, str]) -> Response:
            if method == "DELETE" and params["origClientOrderId"] == "ENTRYNEW":
                del self.orders["ENTRYNEW"]
            return super()._handle(method, path, params)

    account, exchange = an_account(conn), Vanishes()
    clear(conn, account)
    act_as(conn, account)
    (row,) = one(
        conn,
        "SELECT order_create(CAST(:a AS uuid), :v, 'ENTRYNEW', 'freqtrade', 'ENTRYNEW',"
        " 'BTC/USDT', 'buy', 'limit', 0.001, 1.00)",
        a=account,
        v=VENUE,
    )
    healthy = order(conn, exchange, account, "ENTRYTWO", 102)
    exchange.orders["ENTRYNEW"] = {**exchange.orders["ENTRYTWO"], "clientOrderId": "ENTRYNEW"}
    halt(conn, account)
    assert run(conn, account, exchange) == halt_cancel.Cancelled(cancelled=1, failed=1)
    assert (state(conn, str(row)), state(conn, healthy)) == ("new", "cancelled")
    assert events(conn, account) == [("halt_cancel_failed", "critical", "ExchangeError")]
