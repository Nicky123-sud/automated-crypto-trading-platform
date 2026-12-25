"""S4-16 Part A (#234): the account's orders and fills, read only, with the database.

Rows are seeded as the owner role (the 0017 functions are trading_app's; the API never writes).
Each seeded identifier that must never be served carries a marker, and every response's text is
searched for it.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy.exc import OperationalError

from tradeapi.orders import routes, store

from ..auth.conftest import Services, owner_execute

HIDDEN = "MARKERNEVERSERVED"
BASE = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def seed_order(  # noqa: PLR0913 - one argument per column the tests vary
    services: Services,
    account: uuid.UUID,
    *,
    minutes: int,
    order_type: str = "limit",
    quantity: str = "0.00200000",
    price: str | None = "50000.01",
    state: str = "new",
    filled: str = "0",
) -> uuid.UUID:
    order_id = uuid.uuid4()
    at = BASE + timedelta(minutes=minutes)
    owner_execute(
        services,
        "INSERT INTO orders (id, account_id, venue, client_order_id, source, source_id, pair,"
        " side, order_type, quantity, price, state, exchange_order_id, filled_quantity,"
        " created_at, updated_at) VALUES (:id, :a, 'binance-spot-testnet', :cid, 'platform',"
        " :sid, 'BTC/USDT', 'buy', :t, CAST(:q AS numeric), CAST(:p AS numeric), :s, :x,"
        " CAST(:f AS numeric), :at, :at)",
        id=order_id,
        a=account,
        cid=f"{HIDDEN}{minutes}"[:36],
        sid=f"{HIDDEN}-source",
        t=order_type,
        q=quantity,
        p=price,
        s=state,
        x=f"{HIDDEN}X",
        f=filled,
        at=at,
    )
    return order_id


def seed_fill(services: Services, account: uuid.UUID, order_id: uuid.UUID, *, minutes: int) -> None:
    owner_execute(
        services,
        "INSERT INTO fills (account_id, order_id, trade_id, quantity, price, fee, fee_asset,"
        " filled_at) VALUES (:a, :o, :t, 0.001, 50000.5, 0.0000001, 'BTC', :at)",
        a=account,
        o=order_id,
        t=f"{HIDDEN}T{minutes}",
        at=BASE + timedelta(minutes=minutes),
    )


def orders(client: Any, account: object, query: str = "") -> httpx.Response:
    response: httpx.Response = client.get(f"/accounts/{account}/orders{query}")
    return response


def fills(client: Any, account: object, query: str = "") -> httpx.Response:
    response: httpx.Response = client.get(f"/accounts/{account}/fills{query}")
    return response


def test_orders_are_newest_first_labelled_and_in_decimal_strings(
    make_keys: Any, services: Services
) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    older = seed_order(services, account, minutes=1)
    newer = seed_order(
        services, account, minutes=2, order_type="market", price=None, state="submitted"
    )
    response = orders(alice, account)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert [item["id"] for item in body["items"]] == [str(newer), str(older)]
    assert body["next_cursor"] is None
    assert body["as_of"]
    first = body["items"][1]
    assert first == {
        "id": str(older),
        "pair": "BTC/USDT",
        "side": "buy",
        "type": "limit",
        "quantity": "0.00200000",
        "price": "50000.01",
        "state": "new",
        "filled_quantity": "0",
        "created_at": "2026-12-14T12:01:00Z",
        "updated_at": "2026-12-14T12:01:00Z",
        "source": "testnet",
    }
    assert body["items"][0]["price"] is None
    assert HIDDEN not in response.text


def test_fills_are_newest_first_with_their_order_and_no_trade_id(
    make_keys: Any, services: Services
) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    order_id = seed_order(services, account, minutes=1, state="partially_filled", filled="0.002")
    seed_fill(services, account, order_id, minutes=3)
    seed_fill(services, account, order_id, minutes=4)
    response = fills(alice, account)
    assert response.status_code == 200
    body = response.json()
    assert [item["filled_at"] for item in body["items"]] == [
        "2026-12-14T12:04:00Z",
        "2026-12-14T12:03:00Z",
    ]
    assert body["items"][0] == {
        "order_id": str(order_id),
        "quantity": "0.001",
        "price": "50000.5",
        "fee": "0.0000001",  # a plain decimal string, never exponent notation
        "fee_asset": "BTC",
        "filled_at": "2026-12-14T12:04:00Z",
        "source": "testnet",
    }
    assert HIDDEN not in response.text


@pytest.mark.parametrize("path", ["orders", "fills"])
def test_paging_walks_every_row_once_newest_first(
    make_keys: Any, services: Services, path: str
) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    seeded = [seed_order(services, account, minutes=m) for m in range(5)]
    for minutes, order_id in enumerate(seeded):
        seed_fill(services, account, order_id, minutes=10 + minutes)
    seen: list[str] = []
    cursor = None
    for _ in range(4):
        query = "?limit=2" + ("" if cursor is None else f"&cursor={cursor}")
        body = alice.get(f"/accounts/{account}/{path}{query}").json()
        seen += [item["id" if path == "orders" else "filled_at"] for item in body["items"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert cursor is None
    if path == "orders":
        assert seen == [str(o) for o in reversed(seeded)]
    else:
        assert seen == [f"2026-12-14T12:{10 + m}:00Z" for m in reversed(range(5))]


def test_another_accounts_rows_are_never_shown(make_keys: Any, services: Services) -> None:
    alice, bob = make_keys(), make_keys()
    alices, bobs = alice.user.accounts[0], bob.user.accounts[0]
    mine = seed_order(services, alices, minutes=1)
    theirs = seed_order(services, bobs, minutes=2)
    seed_fill(services, bobs, theirs, minutes=3)
    body = orders(alice, alices).json()
    assert [item["id"] for item in body["items"]] == [str(mine)]
    assert fills(alice, alices).json()["items"] == []
    assert orders(alice, bobs).status_code == 404  # no existence oracle
    assert fills(alice, bobs).status_code == 404
    assert orders(alice, uuid.uuid4()).status_code == 404


def test_a_viewer_reads_the_account_and_an_anonymous_caller_is_refused(
    make_keys: Any, services: Services
) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    seed_order(services, account, minutes=1)
    viewer = make_keys(accounts=0)
    owner_execute(
        services,
        "INSERT INTO account_memberships (account_id, user_id, role, granted_by)"
        " VALUES (:a, :u, 'viewer', :g)",
        a=account,
        u=viewer.user.id,
        g=alice.user.id,
    )
    assert viewer.auth.post("/account", {"account_id": str(account)}).status_code == 200
    assert len(orders(viewer, account).json()["items"]) == 1
    alice.http.cookies.clear()
    assert orders(alice, account).status_code == 401


@pytest.mark.parametrize(
    "cursor",
    [
        "not-base64!",
        "bm90IGEgY3Vyc29y",  # "not a cursor"
        "MjAyNi0xMi0xNFQxMjowMDowMHxub3QtYS11dWlk",  # aware time, not a uuid
        "MjAyNi0xMi0xNFQxMjowMDowMHwxMjM",  # naive time
        "x" * 201,
    ],
)
def test_an_invalid_cursor_is_refused(make_keys: Any, cursor: str) -> None:
    alice = make_keys()
    assert orders(alice, alice.user.accounts[0], f"?cursor={cursor}").status_code == 422


def test_limits_are_bounded(make_keys: Any) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    for limit in (0, 101, -1):
        assert orders(alice, account, f"?limit={limit}").status_code == 422


def test_an_unavailable_database_is_503_not_an_empty_list(
    make_keys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = make_keys()

    async def down(*_: object, **__: object) -> list[object]:
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    monkeypatch.setattr(store, "list_orders", down)
    monkeypatch.setattr(store, "list_fills", down)
    for path in ("orders", "fills"):
        response = alice.get(f"/accounts/{alice.user.accounts[0]}/{path}")
        assert response.status_code == 503
        assert response.json()["code"] == "unavailable"


def test_the_source_label_is_never_live() -> None:
    assert routes.source_of("binance-spot-testnet") == "testnet"
    for venue in ("binance-spot", "live", "", "BINANCE-SPOT-TESTNET"):
        assert routes.source_of(venue) == "unavailable"


def test_a_fill_cursor_beyond_bigint_is_422_not_503(make_keys: Any) -> None:
    """#265 finding L2: 19 digits above 2**63 - 1 reached the database and answered 503."""
    alice = make_keys()
    account = alice.user.accounts[0]
    at = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    for key, status in ((2**63, 422), (10**19 - 1, 422), (2**63 - 1, 200)):
        cursor = routes.encode_cursor(at, key)
        assert fills(alice, account, f"?cursor={cursor}").status_code == status, key


def seed_practice(services: Services, account: uuid.UUID, *, minutes: int, sold: str) -> uuid.UUID:
    """One practice stop order of 0.5 and what it filled so far (S4-22, ADR-017)."""
    order_id, ref = uuid.uuid4(), f"{HIDDEN}{minutes}"
    at = BASE + timedelta(minutes=minutes)
    owner_execute(
        services,
        "INSERT INTO practice_orders (id, account_id, order_ref, symbol, side, order_type,"
        " quantity, price, state, placed_at, updated_at) VALUES (:id, :a, :ref, 'BTC/USDT',"
        " 'sell', 'stop', 0.5, 48500.5, 'submitted', :at, :at)",
        id=order_id,
        a=account,
        ref=ref,
        at=at,
    )
    owner_execute(
        services,
        "INSERT INTO practice_fills (account_id, fill_ref, symbol, side, quantity, price, fee,"
        " filled_at) VALUES (:a, :ref, 'BTC/USDT', 'sell', CAST(:q AS numeric), 48500, 48.5, :at)",
        a=account,
        ref=ref,
        q=sold,
        at=at + timedelta(seconds=30),
    )
    return order_id


def test_practice_orders_and_fills_are_served_as_simulated(
    make_keys: Any, services: Services
) -> None:
    alice, bob = make_keys(), make_keys()
    account = alice.user.accounts[0]
    older = seed_practice(services, account, minutes=1, sold="0.2")
    newer = seed_practice(services, account, minutes=2, sold="0.5")
    seed_practice(services, bob.user.accounts[0], minutes=3, sold="0.5")
    response = orders(alice, account, "?limit=1")
    first = response.json()
    second = orders(alice, account, f"?limit=1&cursor={first['next_cursor']}").json()
    assert [first["items"][0]["id"], second["items"][0]["id"]] == [str(newer), str(older)]
    assert second["next_cursor"] is None
    assert second["items"][0] == {
        "id": str(older),
        "pair": "BTC/USDT",
        "side": "sell",
        "type": "stop",
        "quantity": "0.5",
        "price": "48500.5",
        "state": "submitted",
        "filled_quantity": "0.2",
        "created_at": "2026-12-14T12:01:00Z",
        "updated_at": "2026-12-14T12:01:00Z",
        "source": "simulated",
    }
    sold = fills(alice, account)
    assert [item["order_id"] for item in sold.json()["items"]] == [str(newer), str(older)]
    assert sold.json()["items"][1] == {
        "order_id": str(older),
        "quantity": "0.2",
        "price": "48500",
        "fee": "48.5",
        "fee_asset": "USDT",
        "filled_at": "2026-12-14T12:01:30Z",
        "source": "simulated",
    }
    assert HIDDEN not in response.text + sold.text
