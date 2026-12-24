"""S4-22 (#327): a practice account's orders against PostgreSQL, through the real service: each
order once, closed only when the bot no longer lists it, filled only when the books say so."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_practice_db import Practice, desk  # noqa: F401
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


def entry(desk: Practice, ref: str, **changes: Any) -> dict[str, Any]:  # noqa: F811
    approval = desk.ask()
    assert approval["decision"] == "approve", approval
    fields = {k: approval[k] for k in ("client_order_id", "quantity")}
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


def test_a_fill_that_arrives_after_the_order_closed_corrects_it(desk: Practice) -> None:  # noqa: F811
    order = entry(desk, "e1")
    desk.report_open(order)
    desk.report_open()
    assert rows(desk)["e1"][2] == "cancelled"
    assert desk.report(**fill_of(order))[0] == 200
    assert rows(desk)["e1"][2] == "filled"
    desk.report_open(order)  # an old list never opens it again
    assert rows(desk)["e1"][2] == "filled"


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
