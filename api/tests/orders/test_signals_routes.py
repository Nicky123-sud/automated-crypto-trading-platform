"""S4-26 (#331): the account's entry signals, read only, with the database."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from tradeapi.orders import store

from ..auth.conftest import Services, owner_execute

BASE = datetime(2026, 12, 26, 6, 0, tzinfo=UTC)


def seed(services: Services, account: uuid.UUID, *, minutes: int, approved: bool = False) -> str:
    """One signal; an approved one with its approval and its filled practice order."""
    signal, approval = str(uuid.uuid4()), uuid.uuid4()
    at = BASE + timedelta(minutes=minutes)
    if approved:
        owner_execute(
            services,
            "INSERT INTO risk_approvals (id, account_id, request_id, contract_version, strategy,"
            " config_version, symbol, side, entry_price, stop_price, signal_ts, decision, reasons,"
            " quantity, client_order_id, risk_amount) VALUES (:id, :a, gen_random_uuid(), 'v1',"
            " 'trend', '3', 'BTC/USDT', 'buy', 50000, 48500, :at, 'approve', '{}', 0.01, :cid, 15)",
            id=approval,
            a=account,
            at=at,
            cid=f"x-{approval.hex[:30]}",
        )
        owner_execute(
            services,
            "INSERT INTO practice_orders (account_id, order_ref, approval_id, symbol, side,"
            " order_type, quantity, price, state, placed_at) VALUES (:a, :ref, :p, 'BTC/USDT',"
            " 'buy', 'limit', 0.01, 50000, 'filled', :at)",
            a=account,
            ref=f"ref-{approval}",
            p=approval,
            at=at,
        )
    owner_execute(
        services,
        "INSERT INTO trading_signals (id, account_id, strategy, config_version, symbol, timeframe,"
        " candle_at, entry_price, stop_price, outcome, reason, approval_id, updated_at) VALUES"
        " (:id, :a, 'trend', '3', 'BTC/USDT', '5m', :at, 50000.10, 48500, :o, :r, :p, :at)",
        id=signal,
        a=account,
        at=at,
        o="approved" if approved else "not_asked",
        r=None if approved else "no_free_slot",
        p=approval if approved else None,
    )
    return signal


def test_an_account_reads_its_own_signals_newest_first(make_keys: Any, services: Services) -> None:
    alice, bob = make_keys(), make_keys()
    account = alice.user.accounts[0]
    path = f"/accounts/{account}/signals"
    empty = alice.get(path)
    assert (empty.status_code, empty.json()["items"], empty.json()["next_cursor"]) == (
        200,
        [],
        None,
    )
    older = seed(services, account, minutes=0, approved=True)
    newer = seed(services, account, minutes=5)
    seed(services, bob.user.accounts[0], minutes=10)
    first = alice.get(path + "?limit=1")
    assert first.headers["cache-control"] == "no-store"
    second = alice.get(f"{path}?limit=1&cursor={first.json()['next_cursor']}").json()
    assert first.json()["items"] == [
        {
            "id": newer,
            "strategy": "trend",
            "config_version": "3",
            "pair": "BTC/USDT",
            "timeframe": "5m",
            "candle_at": "2026-12-26T06:05:00Z",
            "entry_price": "50000.10",
            "stop_price": "48500",
            "outcome": "not_asked",
            "reasons": ["no_free_slot"],
            "order_state": None,
            "updated_at": "2026-12-26T06:05:00Z",
            "source": "simulated",
        }
    ]
    (item,) = second["items"]
    assert (item["id"], second["next_cursor"]) == (older, None)
    assert (item["outcome"], item["reasons"], item["order_state"]) == ("approved", [], "filled")


def test_another_accounts_signals_are_not_found(make_keys: Any, services: Services) -> None:
    alice, bob = make_keys(), make_keys()
    seed(services, bob.user.accounts[0], minutes=0)
    for account in (bob.user.accounts[0], uuid.uuid4()):
        response = alice.get(f"/accounts/{account}/signals")
        assert (response.status_code, response.json()["code"]) == (404, "not_found")


def test_a_bad_cursor_or_limit_is_422(make_keys: Any) -> None:
    alice = make_keys()
    for query in ("cursor=x", "limit=0", "limit=101"):
        response = alice.get(f"/accounts/{alice.user.accounts[0]}/signals?{query}")
        assert response.status_code == 422, query


def test_an_unavailable_database_is_503_not_an_empty_list(
    make_keys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = make_keys()

    async def down(*_: object) -> None:
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    monkeypatch.setattr(store, "database_now", down)
    response = alice.get(f"/accounts/{alice.user.accounts[0]}/signals")
    assert (response.status_code, response.json()["code"]) == (503, "unavailable")
