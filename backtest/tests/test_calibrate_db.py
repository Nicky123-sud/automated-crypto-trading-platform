"""S3-03: which order book the calibration compares a trade with, read from PostgreSQL.

Needs ``DATABASE_URL`` (an owner connection); CI provides it. Without it the module skips, unless
``REQUIRE_DB=1``. All prices are made up.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from backtest import calibrate

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; calibration tests run in CI", allow_module_level=True)

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "db" / "alembic.ini"
# A period and a name of its own, far from every other test's rows.
VENUE = "calibration-test"
START = datetime(2032, 5, 3, tzinfo=UTC)
END = START + timedelta(minutes=5)
BOOKS = [(START + timedelta(seconds=10 * i), Decimal(1000 + i)) for i in range(1, 25)]


@pytest.fixture(scope="module", autouse=True)
def migrated() -> None:
    command.upgrade(Config(str(ALEMBIC_INI)), "head")


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    assert URL is not None
    with psycopg.connect(URL.replace("postgresql+psycopg://", "postgresql://", 1)) as found:
        _clear(found)
        found.cursor().executemany(
            "INSERT INTO candles (exchange, symbol, timeframe, open_time, open, high, low, close,"
            " volume) VALUES (%s, 'BTC/USDT', '1m', %s, 1000, 1002, 998, 1000, 10)",
            [(VENUE, START + timedelta(minutes=i)) for i in range(-15, 5)],
        )
        found.commit()
        yield found
        _clear(found)


def _clear(conn: psycopg.Connection) -> None:
    for table in ("candles", "orderbook_snapshots", "public_trades"):
        conn.execute(f"DELETE FROM {table} WHERE exchange = %s", (VENUE,))  # noqa: S608
    conn.commit()


def _books(conn: psycopg.Connection, books: list[tuple[datetime, Decimal]]) -> None:
    for n, (at, mid) in enumerate(books):
        conn.execute(
            "INSERT INTO orderbook_snapshots (exchange, symbol, exchange_ts, last_update_id,"
            " depth, bids, asks) VALUES (%s, 'BTC/USDT', %s, %s, 1,"
            " jsonb_build_array(jsonb_build_array(%s::text, '1')),"
            " jsonb_build_array(jsonb_build_array(%s::text, '1')))",
            (VENUE, at, n, mid - 1, mid + 1),
        )
    conn.commit()


def _impacts(conn: psycopg.Connection, trades: list[tuple[datetime, Decimal]]) -> list[Decimal]:
    for n, (at, price) in enumerate(trades):
        conn.execute(
            "INSERT INTO public_trades (exchange, symbol, trade_id, exchange_ts, price, amount)"
            " VALUES (%s, 'BTC/USDT', %s, %s, %s, 1)",
            (VENUE, str(n), at, price),
        )
    conn.commit()
    observations, _ = calibrate._load_from_database(START, END)
    return [o.impact for o in observations["BTC/USDT"]]


@pytest.mark.parametrize("stored", ["in order", "newest first", "mixed"])
def test_a_trade_meets_the_last_book_before_it_however_the_books_are_stored(
    conn: psycopg.Connection, stored: str
) -> None:
    books = {
        "in order": BOOKS,
        "newest first": BOOKS[::-1],
        "mixed": BOOKS[1::2] + BOOKS[::2][::-1],
    }[stored]
    _books(conn, books)
    # Four seconds after each book, at its middle price plus 3.
    found = _impacts(conn, [(at + timedelta(seconds=4), mid + 3) for at, mid in BOOKS])
    assert found == [Decimal(3)] * len(BOOKS)


def test_a_trade_at_the_time_of_a_book_uses_that_book(conn: psycopg.Connection) -> None:
    _books(conn, BOOKS)
    at, mid = BOOKS[5]
    just_before = (at - timedelta(microseconds=1), mid)  # still the book before, one lower
    assert _impacts(conn, [just_before, (at, mid + 2)]) == [Decimal(1), Decimal(2)]


def test_a_trade_before_the_first_book_is_left_out(conn: psycopg.Connection) -> None:
    _books(conn, BOOKS)
    first, mid = BOOKS[0]
    early = (first - timedelta(microseconds=1), mid + 50)
    assert _impacts(conn, [early, (first, mid + 1)]) == [Decimal(1)]
