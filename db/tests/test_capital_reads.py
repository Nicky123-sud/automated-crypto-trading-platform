"""S4-13 Part C (#71, migration 0039): what ``api_app`` may read of an account's capital."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Connection, text

from .test_isolation import DENIED, World, account, act_as, conn, raises, user, world  # noqa: F401

READS = (
    "SELECT * FROM capital_postings(:a, NULL, NULL, 5)",
    "SELECT practice_cash(:a)",
)


def post(conn: Connection, of: str, amount: int, **values: str) -> None:  # noqa: F811
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text(
            "INSERT INTO capital_ledger (account_id, occurred_at, entry_type, amount, currency,"
            " details) VALUES (:a, CAST(:at AS timestamptz), :t, :n, 'USDT', CAST(:d AS jsonb))"
        ),
        {
            "a": of,
            "at": values.get("at", "2020-01-01T00:00:00Z"),
            "t": values.get("kind", "realised_pnl"),
            "n": amount,
            "d": values.get("details", "{}"),
        },
    )


def page(
    conn: Connection,  # noqa: F811
    of: str,
    rows: object,
    at: object = None,
    key: object = None,
) -> Any:
    act_as(conn, "api_app", account_id=of)
    return conn.execute(
        text(
            "SELECT * FROM capital_postings(:a, CAST(:at AS timestamptz), CAST(:k AS bigint),"
            " CAST(:n AS integer))"
        ),
        {"a": of, "at": at, "k": key, "n": rows},
    ).all()


@pytest.mark.parametrize("call", READS)
def test_only_the_sessions_own_account_is_answered(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    call: str,
) -> None:
    act_as(conn, "api_app", account_id=world.a)
    raises(conn, "the session account only", call, a=world.b)
    raises(conn, "the session account only", call, a=None)
    act_as(conn, "api_app")  # no account in the session
    raises(conn, "the session account only", call, a=world.a)
    raises(conn, "the session account only", call, a=None)
    act_as(conn, "api_app", scope="platform")
    raises(conn, "the session account only", call, a=world.a)


@pytest.mark.parametrize("role", ["trading_app", "risk_app", "feed_app"])
@pytest.mark.parametrize("call", READS)
def test_no_other_role_may_call_them(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    role: str,
    call: str,
) -> None:
    act_as(conn, role, account_id=world.a)
    raises(conn, DENIED, call, a=world.a)


def test_the_role_still_has_no_right_on_the_tables(conn: Connection, world: World) -> None:  # noqa: F811
    act_as(conn, "api_app", account_id=world.a)
    for table in ("capital_ledger", "practice_fills"):
        for right in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            assert not conn.execute(
                text("SELECT has_table_privilege('api_app', :t, :r)"), {"t": table, "r": right}
            ).scalar_one(), (table, right)


def test_postings_of_one_moment_are_never_skipped_or_repeated(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    conn.execute(text("RESET ROLE"))
    for n in range(1, 6):
        post(conn, world.a, n)
    post(conn, world.a, 6, at="2019-01-01T00:00:00Z")  # recorded last, but older
    post(conn, world.b, 99)
    post(conn, world.a, 77, kind="sweep_instruction")
    seen: list[Decimal] = []
    at = key = None
    while rows := page(conn, world.a, 2, at, key):
        seen += [r.amount for r in rows if r.occurred_at.year < 2021]
        at, key = rows[-1].occurred_at, rows[-1].id
    assert seen == [5, 4, 3, 2, 1, 6]


@pytest.mark.parametrize(("asked", "served"), [(None, 1), (0, 1), (-5, 1), (100, 100), (5000, 100)])
def test_the_number_of_rows_is_limited_in_the_function(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    asked: int | None,
    served: int,
) -> None:
    for n in range(101):
        post(conn, world.a, n)
    assert len(page(conn, world.a, asked)) == served


def test_only_known_words_of_the_details_are_served(conn: Connection, world: World) -> None:  # noqa: F811
    post(
        conn,
        world.a,
        1,
        at="2090-01-01T00:00:00Z",
        details='{"pair": "a note", "reverses_type": "fee", "included_in_pnl": "true"}',
    )
    row = page(conn, world.a, 1)[0]
    assert (row.pair, row.reverses, row.in_result) == (None, None, False)
    assert set(row._mapping) == {
        "id", "occurred_at", "entry_type", "amount", "currency", "pair", "reverses", "in_result",
    }  # fmt: skip


def test_cash_is_null_without_practice_books(conn: Connection) -> None:  # noqa: F811
    """Never zero: an account without capital, or a testnet account, has no such books."""

    def cash(of: str) -> object:
        act_as(conn, "api_app", account_id=of)
        return conn.execute(text("SELECT practice_cash(:a)"), {"a": of}).scalar_one()

    assert cash(account(conn, "no capital")) is None
    for label, expected in (("testnet", None), ("simulated", Decimal(1000))):
        conn.execute(text("RESET ROLE"))
        mine, by = account(conn, label), user(conn)
        conn.execute(
            text(
                "INSERT INTO capital_floor_state (account_id, starting_capital, label, floor,"
                " high_water_equity, set_by) VALUES (:a, 1000, :l, 900, 1000, :u)"
            ),
            {"a": mine, "l": label, "u": by},
        )
        assert cash(mine) == expected
