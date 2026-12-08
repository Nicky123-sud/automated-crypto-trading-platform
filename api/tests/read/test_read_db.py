"""Read endpoints against the real database (S2-08): candles paging, halt rows, cross-account."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from ..auth.conftest import (
    AuthClient,
    Services,
    owner_execute,
    owner_rows,
    require_services,
    seed_user,
)

require_services()

T0 = datetime(2031, 3, 1, tzinfo=UTC)  # far from any real candle in a shared test database
API = "/api/v1"


@pytest.fixture
def candles(services: Services) -> int:
    count = 5_003
    owner_execute(
        services,
        "INSERT INTO candles"
        " (exchange, symbol, timeframe, open_time, open, high, low, close, volume)"
        " SELECT 'binance', 'BNB/USDT', '1m', :t0 + make_interval(mins => g),"
        " 450.5, 451, 450, 450.75, 1.25 FROM generate_series(0, :n - 1) AS g"
        " ON CONFLICT DO NOTHING",
        t0=T0,
        n=count,
    )
    return count


def get(auth: AuthClient, path: str, **params: str) -> dict:  # type: ignore[type-arg]
    response = auth.client.get(f"{API}{path}", params=params)
    assert response.status_code == 200, response.text
    body: dict = response.json()  # type: ignore[type-arg]
    return body


def test_candles_page_at_5000_with_next_from(
    auth: AuthClient, services: Services, candles: int
) -> None:
    auth.sign_in(seed_user(services))
    end = (T0 + timedelta(minutes=candles)).isoformat()
    query = {"symbol": "BNB/USDT", "timeframe": "1m"}
    first = get(auth, "/candles", **query, **{"from": T0.isoformat(), "to": end})
    assert first["source"] == "live" and len(first["rows"]) == 5_000
    assert first["rows"][0]["open"] == "450.500000000000000000"
    assert datetime.fromisoformat(first["next_from"]) == T0 + timedelta(minutes=5_000)
    rest = get(auth, "/candles", **query, **{"from": first["next_from"], "to": end})
    assert len(rest["rows"]) == candles - 5_000 and rest["next_from"] is None


def test_an_empty_range_is_unavailable_not_invented(auth: AuthClient, services: Services) -> None:
    auth.sign_in(seed_user(services))
    body = get(
        auth,
        "/candles",
        symbol="ETH/USDT",
        timeframe="1d",
        **{"from": "2040-01-01T00:00:00+00:00", "to": "2040-02-01T00:00:00+00:00"},
    )
    assert body == {**body, "source": "unavailable", "rows": [], "next_from": None}


def test_halt_shows_the_account_and_the_platform_rows_separately(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    account = user.accounts[0]
    owner_execute(
        services,
        "UPDATE halt_state SET halted = TRUE, level = 'L2', reason = 'test halt'"
        " WHERE account_id = :a",
        a=account,
    )
    auth.sign_in(user)
    body = get(auth, "/halt")
    assert body["account"]["source"] == "live" and body["account"]["halted"] is True
    assert body["account"]["level"] == "L2" and body["account"]["reason"] == "test halt"
    platform = owner_rows(services, "SELECT halted FROM halt_state WHERE account_id IS NULL")
    assert body["platform"]["source"] == "live"
    assert body["platform"]["halted"] is platform[0][0]


def test_another_accounts_halt_never_reaches_this_session(
    auth: AuthClient, make_auth: object, services: Services
) -> None:
    alice, bob = seed_user(services), seed_user(services)
    owner_execute(
        services,
        "UPDATE halt_state SET halted = TRUE, level = 'L3', reason = 'bob only'"
        " WHERE account_id = :a",
        a=bob.accounts[0],
    )
    owner_execute(
        services,
        "UPDATE halt_state SET halted = FALSE, level = NULL, reason = 'alice ok'"
        " WHERE account_id = :a",
        a=alice.accounts[0],
    )
    auth.sign_in(alice)
    for params in ({}, {"account_id": str(bob.accounts[0])}, {"account": str(bob.accounts[0])}):
        body = get(auth, "/halt", **params)
        assert body["account"]["reason"] == "alice ok", params  # the session decides, not a param
        assert "bob only" not in str(body)
