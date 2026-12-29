"""The market data status against the real database (TD-66, #446)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncConnection

from ..auth.conftest import AuthClient, Services, owner_execute, require_services, seed_user

require_services()

PATH = "/api/v1/system/market-data"
CANDLES = ("1m", "5m", "15m", "1h", "4h", "1d")


@pytest.fixture(autouse=True)
def empty(services: Services) -> Iterator[None]:
    def clear() -> None:
        owner_execute(services, "DELETE FROM market_data_status")
        owner_execute(services, "DELETE FROM market_data_gaps")

    clear()
    yield
    clear()


def complete(services: Services, series: str, minutes_ago: float, pair: str = "BTC/USDT") -> None:
    owner_execute(
        services,
        "INSERT INTO market_data_status (exchange, symbol, series, newest_at, last_success_at)"
        " VALUES ('binance', :p, :s, clock_timestamp(),"
        " clock_timestamp() - make_interval(secs => :m * 60))",
        p=pair,
        s=series,
        m=minutes_ago,
    )


def gap(services: Services, start: str, missing: int, closed: bool = False) -> None:
    owner_execute(
        services,
        "INSERT INTO market_data_gaps"
        " (exchange, symbol, series, gap_start, gap_end, missing, closed_at)"
        " VALUES ('binance', 'BTC/USDT', '1m', CAST(:a AS timestamptz),"
        " CAST(:a AS timestamptz) + make_interval(mins => :n - 1), :n,"
        " CASE WHEN :c THEN clock_timestamp() END)",
        a=start,
        n=missing,
        c=closed,
    )


def read(auth: AuthClient, services: Services) -> tuple[dict[str, bool], dict[str, Any]]:
    auth.sign_in(seed_user(services))
    response = auth.client.get(PATH)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["late_after_seconds"] == 300
    lines = {f"{s['symbol']} {s['series']}": s for one in body["services"] for s in one["series"]}
    assert len(lines) == 24  # three pairs, each with six candle sizes, order books and trades
    return {one["name"]: one["running"] for one in body["services"]}, lines


def test_a_service_that_never_ran_is_not_running(auth: AuthClient, services: Services) -> None:
    running, lines = read(auth, services)
    assert running == {"candles": False, "recorder": False}
    assert {line["state"] for line in lines.values()} == {"not_running"}
    assert {line["last_complete_at"] for line in lines.values()} == {None}


def test_current_late_and_never_filled(auth: AuthClient, services: Services) -> None:
    complete(services, "1m", 1)
    complete(services, "5m", 6)
    running, lines = read(auth, services)
    assert running == {"candles": True, "recorder": False}
    assert lines["BTC/USDT 1m"]["state"] == "current"
    assert lines["BTC/USDT 5m"]["state"] == "late"
    assert lines["BTC/USDT 5m"]["last_complete_at"] is not None
    assert lines["ETH/USDT 1m"]["state"] == "never"
    assert lines["BTC/USDT trades"]["state"] == "not_running"


def test_a_stopped_service_is_seen_after_five_minutes(auth: AuthClient, services: Services) -> None:
    for series in CANDLES:
        complete(services, series, 5.5)
    complete(services, "book", 4)
    running, lines = read(auth, services)
    assert running == {"candles": False, "recorder": True}
    assert {lines[f"BTC/USDT {series}"]["state"] for series in CANDLES} == {"not_running"}
    assert lines["BTC/USDT 1m"]["last_complete_at"] is not None  # what is known is still said


def test_a_time_in_the_future_is_not_current(auth: AuthClient, services: Services) -> None:
    complete(services, "1m", -10)
    running, lines = read(auth, services)
    assert running["candles"] is False and lines["BTC/USDT 1m"]["state"] == "not_running"


def test_open_gaps_are_added_up_and_filled_ones_are_left_out(
    auth: AuthClient, services: Services
) -> None:
    complete(services, "1m", 1)
    gap(services, "2026-12-01T00:00:00+00:00", 3)
    gap(services, "2026-12-02T00:00:00+00:00", 4)
    gap(services, "2026-12-03T00:00:00+00:00", 9, closed=True)
    _, lines = read(auth, services)
    found = lines["BTC/USDT 1m"]["gaps"]
    assert (found["count"], found["missing"]) == (2, 7)
    assert datetime.fromisoformat(found["first"]).isoformat() == "2026-12-01T00:00:00+00:00"
    assert datetime.fromisoformat(found["last"]).isoformat() == "2026-12-02T00:03:00+00:00"
    assert lines["BTC/USDT 5m"]["gaps"] is None


def test_no_answer_from_the_database_is_503_and_never_current(
    auth: AuthClient, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth.sign_in(seed_user(services))
    execute = AsyncConnection.execute

    async def down(self: AsyncConnection, statement: Any, *args: Any, **kwargs: Any) -> Any:
        if "market_data_status" in str(statement):
            raise OperationalError("SELECT", {}, Exception("connection to db-host refused"))
        return await execute(self, statement, *args, **kwargs)

    monkeypatch.setattr(AsyncConnection, "execute", down)
    response = auth.client.get(PATH)
    assert (response.status_code, response.json()["code"]) == (503, "unavailable")
    assert "db-host" not in response.text


def test_nobody_reads_it_without_a_session(auth: AuthClient) -> None:
    assert auth.client.get(PATH).status_code == 401
