"""S4-22 (#327): a practice account's orders against PostgreSQL, through the real service: each
order once, closed only when the bot no longer lists it, filled only when the books say so."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from riskengine import practice
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_practice_db import Practice, desk, from_now  # noqa: F401
from test_risk_service_db import owner, risk_url, set_scope  # noqa: F401

OK = (200, {"recorded": True, "result": "recorded"})


def rows(desk: Practice) -> dict[str, tuple[str, str, str]]:  # noqa: F811
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        found = conn.execute(
            text(
                "SELECT order_ref, side, order_type, state FROM practice_orders"
                " WHERE account_id = :a"
            ),
            {"a": desk.account},
        )
        return {r.order_ref: (r.side, r.order_type, r.state) for r in found}


def now() -> str:
    return datetime.now(UTC).isoformat()


def entry(
    desk: Practice,  # noqa: F811
    ref: str,
    pair: str = "BTC/USDT",
    stop: str = "0.97",
    **changes: Any,
) -> dict[str, Any]:
    approval = desk.ask(pair, stop)
    assert approval["decision"] == "approve", approval
    fields = {k: approval[k] for k in ("client_order_id", "quantity")}
    fields |= {"symbol": pair, "price": desk.prices[pair]}
    return desk.order(ref, **(fields | changes))


def fill_of(order: dict[str, Any], **changes: Any) -> dict[str, Any]:
    fields = ("client_order_id", "symbol", "side", "quantity")
    return {"fill_ref": order["order_ref"], **{k: order[k] for k in fields}, **changes}


def test_an_order_is_recorded_once_and_filled_by_its_fill(desk: Practice) -> None:  # noqa: F811
    order = entry(desk, "e1")
    assert desk.report_open(order) == OK
    assert desk.report_open(order) == OK
    assert rows(desk) == {"e1": ("buy", "limit", "submitted")}
    assert desk.report(**fill_of(order))[0] == 200
    assert rows(desk) == {"e1": ("buy", "limit", "filled")}
    stop = desk.order("s1", side="sell", order_type="stop", quantity=order["quantity"])
    assert desk.report_open(stop) == OK
    assert rows(desk) == {"e1": ("buy", "limit", "filled"), "s1": ("sell", "stop", "submitted")}
    assert desk.halt() == (False, None)


def test_an_order_no_longer_listed_is_cancelled(desk: Practice) -> None:  # noqa: F811
    assert desk.report_open(entry(desk, "e1")) == OK
    assert desk.ask()["reasons"] == ["exposure_cap_pair"]  # it still counts as exposure
    assert desk.report_open() == OK
    assert rows(desk)["e1"][2] == "cancelled"
    assert desk.ask()["decision"] == "approve"  # its room is free again, before the 15 minutes


def test_a_partly_filled_order_that_closed_is_cancelled_not_filled(desk: Practice) -> None:  # noqa: F811
    order = entry(desk, "e1")
    half = str(Decimal(order["quantity"]) / 2)
    assert desk.report(**fill_of(order, quantity=half), order_quantity=order["quantity"])[0] == 200
    assert rows(desk)["e1"][2] == "cancelled"
    assert desk.balances()["BTC"] == Decimal(half)


def test_an_order_between_two_reports_is_known_from_its_fill(desk: Practice) -> None:  # noqa: F811
    bought = desk.buy()
    assert desk.report(quantity=bought["quantity"], fill_ref="x1")[0] == 200
    assert rows(desk) == {
        bought["fill_ref"]: ("buy", "limit", "filled"),
        "x1": ("sell", "limit", "filled"),
    }


def test_an_exit_no_list_ever_held_is_recorded_cancelled(desk: Practice) -> None:  # noqa: F811
    """TD-51: a stop placed and replaced within one loop of the bot."""
    bought = desk.buy()
    stop = desk.order("s1", side="sell", order_type="stop", quantity=bought["quantity"])
    assert desk.report_closed(stop) == OK
    assert rows(desk)["s1"] == ("sell", "stop", "cancelled")
    assert desk.report_closed(stop) == (200, {"recorded": True, "result": "duplicate"})
    assert desk.report_closed(stop | {"quantity": "9"})[1]["reasons"] == ["conflict"]
    assert desk.halt()[0] is True


def test_a_closed_exit_that_was_listed_open_or_filled_ends_as_the_books_say(
    desk: Practice,  # noqa: F811
) -> None:
    bought = desk.buy()
    stop = desk.order("s1", side="sell", order_type="stop", quantity=bought["quantity"])
    assert desk.report_open(stop) == OK
    assert desk.report_closed(stop)[0] == 200
    assert rows(desk)["s1"][2] == "cancelled"
    sale = desk.order("x1", side="sell", quantity=bought["quantity"])
    assert desk.report(quantity=bought["quantity"], fill_ref="x1")[0] == 200
    assert desk.report_closed(sale)[0] == 200
    assert rows(desk)["x1"][2] == "filled"  # never from filled to cancelled
    assert desk.halt() == (False, None)


def test_a_closed_entry_is_not_reported_this_way(desk: Practice) -> None:  # noqa: F811
    assert desk.report_closed(entry(desk, "e1")) == (
        400,
        {"recorded": False, "reasons": ["invalid_request"]},
    )
    assert rows(desk) == {}


# Review of #346, R2: a cancelled entry gives its room to others, so it must never fill unnoticed.


@pytest.mark.parametrize("part", [1, 2])
def test_a_fill_for_an_entry_recorded_cancelled_is_booked_and_halts(
    desk: Practice,  # noqa: F811
    part: int,
) -> None:
    order = entry(desk, "e1")
    desk.report_open(order)
    desk.report_open()
    assert rows(desk)["e1"][2] == "cancelled" and desk.halt() == (False, None)
    sold = str(Decimal(order["quantity"]) / part)
    late = fill_of(order, quantity=sold)
    assert desk.report(**late, order_quantity=order["quantity"])[0] == 200
    assert desk.balances()["BTC"] == Decimal(sold)
    assert rows(desk)["e1"][2] == ("filled" if part == 1 else "cancelled")
    assert desk.halt() == (True, "L2")


def test_the_total_cap_cannot_be_passed_through_orders_wrongly_closed(desk: Practice) -> None:  # noqa: F811
    held = [entry(desk, "e1", "BTC/USDT", "0.982"), entry(desk, "e2", "ETH/USDT", "0.982")]
    assert desk.report_open(*held) == OK
    assert desk.ask("BNB/USDT", "0.982")["reasons"] == ["exposure_cap_total"]
    assert desk.report_open() == OK  # wrong: both can still fill
    third = entry(desk, "e3", "BNB/USDT", "0.982")
    assert desk.report(**fill_of(held[0]), price="50000")[0] == 200
    assert desk.halt() == (True, "L2")
    assert desk.report_open(third)[0] == 200


def test_an_exit_recorded_cancelled_that_filled_only_corrects_the_record(desk: Practice) -> None:  # noqa: F811
    bought = desk.buy()
    exit_order = desk.order("x1", side="sell", quantity=bought["quantity"])
    desk.report_open(exit_order)
    desk.report_open()
    assert desk.report(quantity=bought["quantity"], fill_ref="x1")[0] == 200
    assert rows(desk)["x1"][2] == "filled" and desk.halt() == (False, None)
    desk.report_open(exit_order)  # filled is final
    assert rows(desk)["x1"][2] == "filled"


def test_a_late_list_changes_nothing(desk: Practice) -> None:  # noqa: F811
    before = now()
    order = entry(desk, "e1")
    assert desk.report_open(order) == OK
    late = (200, {"recorded": True, "result": "duplicate"})
    assert desk.report_open(at=before) == late  # empty, made before the entry was placed
    assert rows(desk)["e1"][2] == "submitted"
    between = now()
    assert desk.report_open() == OK
    assert desk.report_open(order, at=between) == late  # made while it was still open
    assert rows(desk)["e1"][2] == "cancelled" and desk.halt() == (False, None)


def test_a_list_never_closes_an_order_placed_after_it(desk: Practice) -> None:  # noqa: F811
    bought = desk.buy()
    made = now()
    stop = desk.order("s1", side="sell", quantity=bought["quantity"], placed_at=from_now(seconds=1))
    assert desk.report_open(stop, at=made) == OK
    assert desk.report_open() == OK
    assert rows(desk)["s1"][2] == "submitted"


def test_an_order_listed_again_after_it_was_cancelled_counts_again_and_halts(
    desk: Practice,  # noqa: F811
) -> None:
    order = entry(desk, "e1")
    desk.report_open(order)
    desk.report_open()
    reopened = (409, {"recorded": False, "reasons": ["reopened"]})
    assert desk.report_open(order) == reopened
    assert rows(desk)["e1"][2] == "submitted" and desk.halt() == (True, "L2")
    pending = desk.run(lambda conn: practice.read_books(conn, desk.account)).pending
    assert pending["BTC/USDT"] == Decimal(order["quantity"]) * 50000


def test_a_list_from_the_future_is_refused(desk: Practice) -> None:  # noqa: F811
    assert desk.report_open(at=from_now(minutes=2))[0] == 503
    assert desk.report_open() == OK


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"client_order_id": "NOSUCHAPPROVAL"}, "unapproved"),
        ({"client_order_id": None}, "unapproved"),
        ({"symbol": "ETH/USDT"}, "unapproved"),
        ({"quantity": "1"}, "above_approved_quantity"),
    ],
)
def test_an_open_entry_without_its_approval_halts_at_once(
    desk: Practice,  # noqa: F811
    change: dict[str, Any],
    reason: str,
) -> None:
    refused = (409, {"recorded": False, "reasons": [reason]})
    order = entry(desk, "e1", **change)
    sell = desk.order("s1", side="sell")
    assert desk.report_open(order, sell) == refused
    assert desk.report_open(order, sell) == refused
    assert set(rows(desk)) == {"s1"}  # the others are recorded all the same
    assert desk.halt() == (True, "L2")
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        events = conn.execute(
            text(
                "SELECT count(*) FROM risk_events WHERE account_id = :a"
                " AND event_type = 'practice_order_refused'"
            ),
            {"a": desk.account},
        ).scalar_one()
    assert events == 1


def test_an_approval_places_one_order_only(desk: Practice) -> None:  # noqa: F811
    order = entry(desk, "e1")
    assert desk.report_open(order, order | {"order_ref": "e2"})[1]["reasons"] == ["approval_reused"]
    assert desk.halt() == (True, "L2")


def test_a_second_order_cannot_fill_on_a_used_approval(desk: Practice) -> None:  # noqa: F811
    order = entry(desk, "e1")
    half = str(Decimal(order["quantity"]) / 2)
    desk.report(**fill_of(order, quantity=half))
    again = fill_of(order, quantity=half, fill_ref="e2")
    assert desk.report(**again) == (409, {"recorded": False, "reasons": ["approval_reused"]})
    assert desk.halt() == (True, "L2")


def test_a_reference_reused_for_another_order_is_a_conflict(desk: Practice) -> None:  # noqa: F811
    desk.report_open(desk.order("s1", side="sell"))
    changed = desk.order("s1", side="sell", quantity="0.2")
    assert desk.report_open(changed)[1]["reasons"] == ["conflict"]
    assert desk.halt() == (True, "L2")


@pytest.mark.parametrize(
    "orders",
    [
        [{"order_type": "market"}],
        [{"price": None}],
        [{"quantity": "1e3"}],
        [{}, {}],
        [{"order_ref": str(n)} for n in range(13)],
    ],
)
def test_a_malformed_list_changes_nothing(
    desk: Practice,  # noqa: F811
    orders: list[dict[str, Any]],
) -> None:
    desk.report_open(desk.order("s1", side="sell"))
    listed = [desk.order("x", side="sell") | order for order in orders]
    assert desk.report_open(*listed) == (400, {"recorded": False, "reasons": ["invalid_request"]})
    assert rows(desk) == {"s1": ("sell", "limit", "submitted")}


def test_a_testnet_account_has_no_practice_orders(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    other = Practice(owner, risk_url, "testnet")
    assert other.report_open() == (403, {"recorded": False, "reasons": ["not_a_practice_account"]})


def test_one_account_never_reads_or_closes_anothers_orders(
    desk: Practice,  # noqa: F811
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    other = Practice(owner, risk_url).start()
    order = entry(desk, "e1")
    desk.report_open(order)
    assert other.report_open(order)[1]["reasons"] == ["unapproved"]
    assert other.report_open() == OK
    assert rows(desk)["e1"][2] == "submitted" and desk.halt() == (False, None)

    async def act(conn: AsyncConnection, sql: str) -> Any:
        await conn.execute(
            text("SELECT set_config('app.account_id', :a, true)"), {"a": str(other.account)}
        )
        return (await conn.execute(text(sql), {"a": desk.account})).scalar_one_or_none()

    assert desk.run(lambda c: act(c, "SELECT count(*) FROM practice_orders")) == 0
    close = "SELECT practice_orders_close(:a, '{}')"
    record = (
        "SELECT practice_order_record(:a, 'z', NULL, 'BTC/USDT', 'sell', 'market', 1, NULL,"
        " now(), true)"
    )
    with pytest.raises(DBAPIError, match="session account only"):
        desk.run(lambda c: act(c, close))
    with pytest.raises(DBAPIError, match="session account only"):
        desk.run(lambda c: act(c, record))
    with pytest.raises(DBAPIError, match="permission denied"):
        desk.run(lambda c: act(c, "UPDATE practice_orders SET state = 'filled' RETURNING 1"))


@pytest.mark.parametrize("refs", ["NULL", "ARRAY['a', NULL]"])
def test_the_list_of_open_orders_must_be_complete(desk: Practice, refs: str) -> None:  # noqa: F811
    async def close(conn: AsyncConnection) -> None:
        await conn.execute(
            text("SELECT set_config('app.account_id', :a, true)"), {"a": str(desk.account)}
        )
        await conn.execute(text(f"SELECT practice_orders_close(:a, {refs})"), {"a": desk.account})

    with pytest.raises(DBAPIError, match="a list of order references is needed"):
        desk.run(close)


# TD-45 (#351) and the review of #367, L-1 --------------------------------------------------------


@pytest.mark.parametrize("filled", [False, True])
def test_a_list_from_before_an_order_closed_never_opens_it_again(
    desk: Practice,  # noqa: F811
    filled: bool,
) -> None:
    """The list timed out at the bot and reached the service after the order's own report."""
    if filled:  # part of an entry filled, the rest was cancelled
        order = entry(desk, "o1")
        before = now()
        half = str(Decimal(order["quantity"]) / 2)
        report = desk.report(**fill_of(order, quantity=half), order_quantity=order["quantity"])
    else:
        bought = desk.buy()
        order = desk.order("o1", side="sell", order_type="stop", quantity=bought["quantity"])
        before = now()
        report = desk.report_closed(order)
    assert report[0] == 200
    assert desk.report_open(order, at=before) == (200, {"recorded": True, "result": "duplicate"})
    assert rows(desk)["o1"][2] == "cancelled" and desk.halt() == (False, None)
    assert desk.report_open(order)[1]["reasons"] == ["reopened"]  # a newer list still says so
    assert desk.halt() == (True, "L2")


def test_after_the_clock_stepped_back_an_unapproved_entry_halts_once_it_catches_up(
    desk: Practice,  # noqa: F811
) -> None:
    """The bot repeats its list with a new time until the answer is ``recorded``."""
    assert desk.report_open(at=from_now(seconds=1)) == OK
    unapproved = desk.order("e1")
    ignored = (200, {"recorded": True, "result": "duplicate"})
    assert desk.report_open(unapproved, at=from_now(seconds=-30)) == ignored
    assert desk.halt() == (False, None)
    assert desk.report_open(unapproved, at=from_now(seconds=2))[1]["reasons"] == ["unapproved"]
    assert desk.halt() == (True, "L2")


def test_a_report_time_ahead_of_ours_does_not_make_later_lists_old(desk: Practice) -> None:  # noqa: F811
    async def seen(conn: AsyncConnection) -> None:
        await conn.execute(
            text("SELECT set_config('app.account_id', :a, true)"), {"a": str(desk.account)}
        )
        await conn.execute(
            text("SELECT practice_report_seen(:a, now() + interval '1 hour')"), {"a": desk.account}
        )

    desk.run(seen)
    assert desk.report_open() == OK
