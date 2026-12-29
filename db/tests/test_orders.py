"""Migration 0017 (S4-10): orders, their transitions and fills, per account, through functions.

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``trading_app`` (or another role) with ``SET LOCAL ROLE``. The cross-account probes
for these tables are in ``test_isolation.py`` (PER_ACCOUNT).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Final

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_invitations import add_account, add_user

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

CREATE = "order_create(uuid, text, text, text, text, text, text, text, numeric, numeric)"
TRANSITION = "order_transition(uuid, uuid, text, text, text)"
FILL = "fill_record(uuid, uuid, text, numeric, numeric, numeric, text, timestamptz)"
CID = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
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


def act_as(conn: Connection, account: str, role: str = "trading_app") -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.account_id', :v, true)"), {"v": account})
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def one(conn: Connection, sql: str, **params: object) -> tuple[object, ...]:
    return tuple(conn.execute(text(sql), params).one())


def an_account(conn: Connection) -> str:
    user, _ = add_user(conn)
    return str(add_account(conn, user))


def create(  # noqa: PLR0913 - one argument per column of the order
    conn: Connection,
    account: str,
    *,
    cid: str = CID,
    quantity: str = "0.002",
    price: str | None = "50000.01",
    order_type: str = "limit",
    venue: str = VENUE,
    pair: str = "BTC/USDT",
) -> str:
    act_as(conn, account)
    (order_id,) = one(
        conn,
        "SELECT order_create(CAST(:a AS uuid), :v, :c, 'platform', 'ladder-1', :p, 'buy', :t,"
        " CAST(:q AS numeric), CAST(:pr AS numeric))",
        a=account,
        v=venue,
        c=cid,
        p=pair,
        t=order_type,
        q=quantity,
        pr=price,
    )
    return str(order_id)


def move(conn: Connection, account: str, order_id: str, state: str, x: str | None = None) -> str:
    act_as(conn, account)
    (result,) = one(
        conn,
        "SELECT order_transition(CAST(:a AS uuid), CAST(:o AS uuid), :s, :x, 'test')",
        a=account,
        o=order_id,
        s=state,
        x=x,
    )
    return str(result)


def fill(conn: Connection, account: str, order_id: str, trade: str, quantity: str) -> str:
    act_as(conn, account)
    (result,) = one(
        conn,
        "SELECT fill_record(CAST(:a AS uuid), CAST(:o AS uuid), :t, CAST(:q AS numeric), 50000,"
        " 0.0000001, 'BTC', now())",
        a=account,
        o=order_id,
        t=trade,
        q=quantity,
    )
    return str(result)


def order(conn: Connection, account: str, order_id: str) -> tuple[object, ...]:
    act_as(conn, account)
    return one(
        conn,
        "SELECT state, CAST(filled_quantity AS text), exchange_order_id FROM orders WHERE id = :o",
        o=order_id,
    )


def history(conn: Connection, account: str, order_id: str) -> list[tuple[object, object]]:
    act_as(conn, account)
    return [
        (r.from_state, r.to_state)
        for r in conn.execute(
            text(
                "SELECT from_state, to_state FROM order_transitions WHERE order_id = :o ORDER BY id"
            ),
            {"o": order_id},
        )
    ]


def raises(conn: Connection, match: str, call: object) -> None:
    savepoint = conn.begin_nested()
    with pytest.raises(DBAPIError, match=match):
        call()  # type: ignore[operator]
    savepoint.rollback()


# Grants ------------------------------------------------------------------------------------------


def test_only_trading_app_may_call_the_functions(conn: Connection) -> None:
    for signature in (CREATE, TRANSITION, FILL):
        for role, expected in (
            ("trading_app", True),
            ("risk_app", False),
            ("api_app", False),
            ("public", False),
        ):
            (allowed,) = one(
                conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
            )
            assert allowed is expected, (signature, role)
        definer, config = one(
            conn,
            "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
            s=signature,
        )
        assert definer is True and config == ["search_path=pg_catalog, public"]


# S4-16 Part A (0018): api_app reads orders and fills (never order_transitions), under RLS.
# TD-35 (0020): api_app no longer reads them as whole tables, only the columns below.
READERS: Final = {
    "orders": {"trading_app"},
    "order_transitions": {"trading_app"},
    "fills": {"trading_app"},
}
API_COLUMNS: Final = {
    "orders": [
        "id",
        "account_id",
        "venue",
        "pair",
        "side",
        "order_type",
        "quantity",
        "price",
        "state",
        "filled_quantity",
        "created_at",
        "updated_at",
    ],
    "fills": ["id", "account_id", "order_id", "quantity", "price", "fee", "fee_asset", "filled_at"],
}
WITHHELD: Final = {
    "orders": ["client_order_id", "source_id", "exchange_order_id", "source"],
    "fills": ["trade_id", "recorded_at"],
}


@pytest.mark.parametrize("table", ["orders", "order_transitions", "fills"])
def test_only_the_named_roles_read_and_no_role_writes_directly(
    conn: Connection, table: str
) -> None:
    for role in ("trading_app", "risk_app", "api_app", "research_app"):
        for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
            (allowed,) = one(
                conn, "SELECT has_table_privilege(:r, :t, :p)", r=role, t=table, p=privilege
            )
            assert allowed is False, (role, table, privilege)
        (reads,) = one(conn, "SELECT has_table_privilege(:r, :t, 'SELECT')", r=role, t=table)
        assert reads is (role in READERS[table]), (role, table)
    forced, enabled = one(
        conn,
        "SELECT relforcerowsecurity, relrowsecurity FROM pg_class WHERE oid = CAST(:t AS regclass)",
        t=table,
    )
    assert forced is True and enabled is True


def test_api_app_reads_only_its_accounts_orders_and_fills(conn: Connection) -> None:
    """S4-16 Part A (0018): the API role sees the session account's rows, never another's, and
    still cannot call the writing functions or read the transitions."""
    alice, bob = an_account(conn), an_account(conn)
    alices = create(conn, alice)
    bobs = create(conn, bob)
    fill(conn, alice, alices, "t-a", "0.001")
    fill(conn, bob, bobs, "t-b", "0.001")
    for account, own in ((alice, alices), (bob, bobs)):
        act_as(conn, account, "api_app")
        orders = [str(r[0]) for r in conn.execute(text("SELECT id FROM orders"))]
        fills = [str(r[0]) for r in conn.execute(text("SELECT order_id FROM fills"))]
        assert (orders, fills) == ([own], [own])
    act_as(conn, alice, "api_app")
    raises(conn, "permission denied", lambda: conn.execute(text("SELECT 1 FROM order_transitions")))
    raises(
        conn,
        "permission denied",
        lambda: conn.execute(
            text(
                "SELECT order_create(CAST(:a AS uuid), :v, 'OTHER', 'platform', 'x', 'BTC/USDT',"
                " 'buy', 'market', 0.001, NULL)"
            ),
            {"a": alice, "v": VENUE},
        ),
    )


def test_api_app_reads_practice_orders_and_fills_by_column_and_writes_nothing(
    conn: Connection,
) -> None:
    """S4-22 (0026): never the approval, and no practice function."""
    granted = {
        (r.table_name, r.column_name)
        for r in conn.execute(
            text(
                "SELECT table_name, column_name FROM information_schema.column_privileges"
                " WHERE grantee = 'api_app' AND table_name LIKE 'practice%'"
            )
        )
    }
    both = {"id", "account_id", "quantity", "price"}
    orders = both | {"order_ref", "symbol", "side", "order_type", "state"}
    assert granted == (
        {("practice_orders", c) for c in orders | {"placed_at", "updated_at"}}
        | {("practice_fills", c) for c in both | {"fill_ref", "fee", "filled_at"}}
    )
    for role in ("api_app", "trading_app", "research_app"):
        for table in ("practice_orders", "practice_fills"):
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                (allowed,) = one(
                    conn, "SELECT has_table_privilege(:r, :t, :p)", r=role, t=table, p=privilege
                )
                assert allowed is False, (role, table, privilege)
        for signature in (
            "practice_orders_close(uuid, text[])",
            "practice_order_record(uuid, text, text, text, text, text, numeric, numeric,"
            " timestamptz, boolean)",
        ):
            (runs,) = one(
                conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
            )
            assert runs is False, (role, signature)


def test_no_service_touches_the_signals_table_and_each_runs_only_its_own_function(
    conn: Connection,
) -> None:
    """S4-26 (0033): the risk service records, the API reads a page, nobody else does either."""
    record = (
        "trading_signal_record(uuid, text, text, text, text, timestamptz, numeric, numeric, text,"
        " text, uuid)"
    )
    page = "trading_signal_page(uuid, timestamptz, uuid, integer)"
    allowed = {("risk_app", record), ("api_app", page)}
    for role in ("api_app", "risk_app", "feed_app", "trading_app", "research_app"):
        for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            sql = "SELECT has_any_column_privilege(:r, 'trading_signals', :p)"
            if privilege == "DELETE":
                sql = "SELECT has_table_privilege(:r, 'trading_signals', :p)"
            assert one(conn, sql, r=role, p=privilege) == (False,), (role, privilege)
        for signature in (record, page):
            runs = one(
                conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
            )
            assert runs == ((role, signature) in allowed,), (role, signature)


def test_the_monitor_functions_belong_to_one_service_each(conn: Connection) -> None:
    """S6-16 (0034): the risk service raises, the API reads and marks as seen, nobody else."""
    owners = {
        "bot_heartbeat_record(uuid)": "risk_app",
        "monitor_accounts()": "risk_app",
        "monitor_round_done()": "risk_app",
        "alert_raise(uuid, text, text, text)": "risk_app",
        "alert_resolve(uuid, text)": "risk_app",
        "alerts_due(interval)": "risk_app",
        "alert_notified(uuid, uuid)": "risk_app",
        "monitor_backup()": "risk_app",
        "monitor_mail()": "risk_app",
        "monitor_last_round()": "api_app",
        "alert_acknowledge(uuid, uuid, uuid)": "api_app",
        "mail_finished(boolean)": "api_app",
    }
    for role in ("api_app", "risk_app", "feed_app", "trading_app", "research_app"):
        for signature, only in owners.items():
            runs = one(
                conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
            )
            assert runs == (role == only,), (role, signature)
        for table in ("bot_heartbeats", "monitor_rounds", "backup_runs", "mail_state", "alerts"):
            for privilege in ("INSERT", "UPDATE", "SELECT"):
                may = one(
                    conn,
                    "SELECT has_any_column_privilege(:r, :t, :p)",
                    r=role,
                    t=table,
                    p=privilege,
                )
                reads = (role, table, privilege) == ("api_app", "alerts", "SELECT")
                assert may == (reads,), (role, table, privilege)
    who = "SELECT has_column_privilege('api_app', 'alerts', 'acknowledged_by', 'SELECT')"
    assert one(conn, who) == (False,)


# order_create ------------------------------------------------------------------------------------


def test_create_records_a_new_order_and_its_first_transition(conn: Connection) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    assert order(conn, account, order_id) == ("new", "0", None)
    assert history(conn, account, order_id) == [(None, "new")]


def test_the_same_client_id_and_fields_return_the_same_order(conn: Connection) -> None:
    account = an_account(conn)
    first = create(conn, account)
    assert create(conn, account) == first  # a retry or restart: still one row
    act_as(conn, account)
    (count,) = one(conn, "SELECT count(*) FROM orders")
    assert count == 1


def test_a_client_id_is_never_reused_for_a_different_order(conn: Connection) -> None:
    account = an_account(conn)
    create(conn, account)
    raises(conn, "different order", lambda: create(conn, account, quantity="0.003"))


def test_another_account_may_use_the_same_client_id(conn: Connection) -> None:
    a, b = an_account(conn), an_account(conn)
    assert create(conn, a) != create(conn, b)


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"venue": "binance-spot"}, "orders_venue_check"),  # no production venue (A46)
        ({"pair": "SOL/USDT"}, "orders_pair_check"),
        ({"cid": "bad id!"}, "orders_client_order_id_check"),
        ({"quantity": "0"}, "orders_quantity_check"),
        ({"price": None}, "orders_check"),  # a limit order needs a price
    ],
)
def test_create_refuses_what_the_platform_does_not_trade(
    conn: Connection, kwargs: dict[str, object], match: str
) -> None:
    account = an_account(conn)
    raises(conn, match, lambda: create(conn, account, **kwargs))  # type: ignore[arg-type]


def test_the_functions_refuse_another_account(conn: Connection) -> None:
    a, b = an_account(conn), an_account(conn)
    order_id = create(conn, a)
    act_as(conn, b)
    raises(
        conn,
        "the session account only",
        lambda: conn.execute(
            text(
                "SELECT order_transition(CAST(:a AS uuid), CAST(:o AS uuid), 'submitted', NULL,"
                " NULL)"
            ),
            {"a": a, "o": order_id},
        ),
    )
    raises(conn, "no such order", lambda: move(conn, b, order_id, "submitted"))
    raises(conn, "no such order", lambda: fill(conn, b, order_id, "t1", "0.001"))


# order_transition --------------------------------------------------------------------------------


def test_the_full_lifecycle_is_recorded_with_every_transition(conn: Connection) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    assert move(conn, account, order_id, "submitted", "1001") == "moved"
    assert fill(conn, account, order_id, "t1", "0.0005") == "recorded"
    assert order(conn, account, order_id) == ("partially_filled", "0.0005", "1001")
    assert fill(conn, account, order_id, "t2", "0.0015") == "recorded"
    assert order(conn, account, order_id) == ("filled", "0.0020", "1001")
    assert history(conn, account, order_id) == [
        (None, "new"),
        ("new", "submitted"),
        ("submitted", "partially_filled"),
        ("partially_filled", "filled"),
    ]


def test_the_same_state_again_is_unchanged_and_writes_no_transition(conn: Connection) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    move(conn, account, order_id, "submitted", "1001")
    assert move(conn, account, order_id, "submitted", "1001") == "unchanged"
    assert len(history(conn, account, order_id)) == 2


@pytest.mark.parametrize(
    ("path", "illegal"),
    [
        (["submitted", "cancelled"], "submitted"),  # terminal never changes
        (["submitted"], "new"),  # backwards
        (["rejected"], "submitted"),
        (["submitted"], "bogus"),
    ],
)
def test_illegal_moves_are_refused(conn: Connection, path: list[str], illegal: str) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    for state in path:
        move(conn, account, order_id, state)
    raises(conn, "illegal order transition", lambda: move(conn, account, order_id, illegal))


def test_filled_needs_the_full_quantity_in_fills(conn: Connection) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    move(conn, account, order_id, "submitted")
    raises(conn, "full quantity", lambda: move(conn, account, order_id, "filled"))


def test_the_exchange_order_id_never_changes(conn: Connection) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    move(conn, account, order_id, "submitted", "1001")
    raises(conn, "never changes", lambda: move(conn, account, order_id, "cancelled", "2002"))


# fill_record -------------------------------------------------------------------------------------


def test_the_same_fill_twice_is_counted_once(conn: Connection) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    move(conn, account, order_id, "submitted")
    assert fill(conn, account, order_id, "t1", "0.001") == "recorded"
    assert fill(conn, account, order_id, "t1", "0.001") == "duplicate"
    assert order(conn, account, order_id)[1] == "0.001"


def test_fills_never_exceed_the_order_quantity(conn: Connection) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    move(conn, account, order_id, "submitted")
    raises(conn, "exceed the order quantity", lambda: fill(conn, account, order_id, "t1", "0.003"))


def test_a_late_fill_of_a_cancelled_order_is_kept_but_the_state_stays(conn: Connection) -> None:
    account = an_account(conn)
    order_id = create(conn, account)
    move(conn, account, order_id, "submitted")
    move(conn, account, order_id, "cancelled")
    assert fill(conn, account, order_id, "t1", "0.001") == "recorded"
    assert order(conn, account, order_id)[:2] == ("cancelled", "0.001")


def test_transitions_are_append_only_even_for_the_owner(conn: Connection) -> None:
    account = an_account(conn)
    create(conn, account)
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.account_id', :v, true)"), {"v": account})
    raises(conn, "append-only", lambda: conn.execute(text("DELETE FROM order_transitions")))
    raises(
        conn, "append-only", lambda: conn.execute(text("UPDATE order_transitions SET reason = 'x'"))
    )


@pytest.mark.parametrize("table", ["orders", "fills"])
def test_td35_api_app_reads_exactly_the_served_columns(conn: Connection, table: str) -> None:
    columns = [
        r[0]
        for r in conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = 'public' AND table_name = :t"
            ),
            {"t": table},
        )
    ]
    assert set(API_COLUMNS[table]) | set(WITHHELD[table]) == set(columns)  # every column named
    for column in columns:
        (granted,) = one(
            conn, "SELECT has_column_privilege('api_app', :t, :c, 'SELECT')", t=table, c=column
        )
        assert granted is (column in API_COLUMNS[table]), (table, column)


@pytest.mark.parametrize(
    "query",
    [
        "SELECT client_order_id FROM orders",
        "SELECT source_id FROM orders",
        "SELECT exchange_order_id FROM orders",
        "SELECT trade_id FROM fills",
        "SELECT * FROM orders",
    ],
)
def test_td35_a_withheld_column_is_permission_denied(conn: Connection, query: str) -> None:
    account = an_account(conn)
    act_as(conn, account, "api_app")
    raises(conn, "permission denied", lambda: conn.execute(text(query)))
