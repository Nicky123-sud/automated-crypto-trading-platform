"""S4-14 Part B (#72): partial-fill sequences against the real 0017 functions.

A hostile or confused exchange feed delivers an order's trades out of order, more than once, and
sometimes one too many. Whatever the sequence, the recorded fill total equals the sum of the
distinct trades, never exceeds the order quantity, and the state is ``partially_filled`` until
the total reaches the quantity, then ``filled``. Seeded random sequences (reproducible); each
test runs in a rolled-back transaction (``test_orders.conn``).
"""

from __future__ import annotations

import random
from decimal import Decimal

import pytest
from sqlalchemy import Connection
from sqlalchemy.exc import DBAPIError

from .test_orders import an_account, conn, create, fill, order, raises  # noqa: F401 - fixture

QUANTITY = Decimal("0.010")


def _trades(rng: random.Random) -> list[tuple[str, Decimal]]:
    """Distinct trades that add up to exactly the order quantity (in steps of 0.001)."""
    units = int(QUANTITY / Decimal("0.001"))
    cuts = sorted(rng.sample(range(1, units), rng.randint(0, min(4, units - 1))))
    sizes = [b - a for a, b in zip([0, *cuts], [*cuts, units], strict=True)]
    return [(f"t{i}", Decimal(size) * Decimal("0.001")) for i, size in enumerate(sizes)]


@pytest.mark.parametrize("seed", range(12))
def test_any_order_of_repeated_partial_fills_ends_filled_exactly_once(
    conn: Connection,  # noqa: F811 - the fixture
    seed: int,
) -> None:
    rng = random.Random(seed)  # noqa: S311 - a reproducible test sequence, not a secret
    account = an_account(conn)
    order_id = create(conn, account, quantity=str(QUANTITY))
    trades = _trades(rng)
    feed = trades + rng.sample(trades, k=rng.randint(0, len(trades)))  # some delivered twice
    rng.shuffle(feed)
    seen: set[str] = set()
    for trade_id, size in feed:
        result = fill(conn, account, order_id, trade_id, str(size))
        assert result == ("duplicate" if trade_id in seen else "recorded"), (seed, trade_id)
        seen.add(trade_id)
        total = sum((s for t, s in trades if t in seen), Decimal(0))
        state, filled, _ = order(conn, account, order_id)
        assert Decimal(str(filled)) == total
        assert state == ("filled" if total == QUANTITY else "partially_filled"), (seed, total)


def test_one_trade_too_many_is_refused_and_changes_nothing(conn: Connection) -> None:  # noqa: F811
    account = an_account(conn)
    order_id = create(conn, account, quantity=str(QUANTITY))
    fill(conn, account, order_id, "a", "0.006")
    before = order(conn, account, order_id)
    raises(
        conn,
        "fills exceed the order quantity",
        lambda: fill(conn, account, order_id, "b", "0.005"),
    )
    assert order(conn, account, order_id) == before
    assert fill(conn, account, order_id, "c", "0.004") == "recorded"
    state, filled, _ = order(conn, account, order_id)
    assert (state, Decimal(str(filled))) == ("filled", QUANTITY)


@pytest.mark.parametrize("again", ["0.001", "0.005", "0.002"])
def test_the_same_trade_redelivered_with_another_quantity_changes_nothing(
    conn: Connection,  # noqa: F811 - the fixture
    again: str,
) -> None:
    """#272 L-2: a trade id seen before, now with a different (smaller, larger or equal)
    quantity, is a duplicate or refused; the recorded total never changes."""
    account = an_account(conn)
    order_id = create(conn, account, quantity=str(QUANTITY))
    assert fill(conn, account, order_id, "t1", "0.002") == "recorded"
    before = order(conn, account, order_id)
    attempt = conn.begin_nested()  # a refusal aborts only this savepoint
    try:
        result = fill(conn, account, order_id, "t1", again)
        attempt.commit()
    except DBAPIError:  # a refusal is as good as a duplicate here
        attempt.rollback()
        result = "refused"
    assert result in {"duplicate", "refused"}, result
    assert order(conn, account, order_id) == before
