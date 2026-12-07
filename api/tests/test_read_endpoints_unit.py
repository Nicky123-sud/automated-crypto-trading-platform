"""Read endpoints without services (S2-08): source labels, null-not-zero, Decimal parsing, 422s.

The RBAC dependency is replaced by one that places a fixed session on the request, so these tests
exercise the handlers' own rules; the real session path and the database reads are covered by
``api/tests/read/`` against the services in CI.
"""

from __future__ import annotations

import http.client
import json
import re
import uuid
from collections.abc import Iterator
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from tradeapi import freqtrade_client
from tradeapi.account import routes as account_routes
from tradeapi.app import create_app
from tradeapi.freqtrade_client import FreqtradeUnavailable
from tradeapi.rbac import Authz, Declaration
from tradeapi.rbac.deps import _DEPENDENCIES

from .conftest import make_settings

BOUND = uuid.uuid4()
OTHER = uuid.uuid4()
NOW = 1_800_000_000.0
PLACEHOLDER = "placeholder-" + "pw"  # built at runtime: not a credential


def no_numbers(body: Any, numeric: set[str]) -> None:
    """An unavailable answer carries no number: every numeric field is null."""
    if isinstance(body, dict):
        for key, value in body.items():
            if key in numeric:
                assert value is None, (key, value)
            no_numbers(value, numeric)
    elif isinstance(body, list):
        for item in body:
            no_numbers(item, numeric)


class FakeRedis:
    def __init__(self, values: dict[str, str] | None = None, fail: bool = False) -> None:
        self.values = values or {}
        self.fail = fail

    async def get(self, key: str) -> str | None:
        if self.fail:
            raise ConnectionError("redis down")
        return self.values.get(key)


def client_for(account: uuid.UUID, **settings: Any) -> TestClient:
    app = create_app(make_settings(**settings), checks={})
    app.state.clock = lambda: NOW

    def override(declaration: Declaration) -> Any:
        async def fake(request: Request) -> Authz:
            authz = Authz(
                declaration,
                user_id=uuid.uuid4(),
                context="viewer",
                active_account_id=account,
                account_role="viewer",
            )
            request.state.authz = authz
            return authz

        return fake

    for declaration in (Declaration.SESSION, Declaration.ACCOUNT_VIEWER):
        app.dependency_overrides[_DEPENDENCIES[declaration]] = override(declaration)
    return TestClient(app, base_url="https://testserver")


@pytest.fixture
def bot(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    answers: dict[str, Any] = {}

    async def fake_get_json(settings: Any, path: str) -> Any:
        answer = answers.get(path.split("?", maxsplit=1)[0])
        if isinstance(answer, Exception):
            raise answer
        if answer is None:
            raise FreqtradeUnavailable("bot unreachable")
        return json.loads(json.dumps(answer), parse_float=Decimal)

    monkeypatch.setattr(account_routes, "get_json", fake_get_json)
    yield answers


BALANCE = {
    "currencies": [
        {"currency": "USDT", "free": 950.123456789, "used": 0, "balance": 950.123456789},
        {"currency": "BTC", "free": 0.001, "used": 0.0005, "balance": 0.0015},
    ],
    "total": 1000.5,
    "stake": "USDT",
    "starting_capital": 1000,
}
PORTFOLIO_NUMBERS = {"free", "used", "total", "total_in_stake"}
METRIC_NUMBERS = {
    "trade_count",
    "net_pnl",
    "total_fees",
    "win_rate",
    "profit_factor",
    "max_drawdown",
    "sharpe",
}


# Portfolio ----------------------------------------------------------------------------------------


def test_an_unbound_account_gets_no_numbers(bot: dict[str, Any]) -> None:
    bot["balance"] = BALANCE  # the bot would answer, but it is not this account's bot
    with client_for(
        OTHER, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND), FREQTRADE_API_URL="http://bot:8080"
    ) as client:
        body = client.get("/api/v1/portfolio").json()
    assert body["source"] == "unavailable" and body["reason"] == "no simulated account bound"
    assert body["balances"] == []
    no_numbers(body, PORTFOLIO_NUMBERS)


def test_no_binding_at_all_is_unavailable(bot: dict[str, Any]) -> None:
    with client_for(BOUND) as client:
        body = client.get("/api/v1/portfolio").json()
    assert body["source"] == "unavailable"
    no_numbers(body, PORTFOLIO_NUMBERS)


def test_the_bound_account_gets_simulated_exact_strings(bot: dict[str, Any]) -> None:
    bot["balance"] = BALANCE
    with client_for(
        BOUND, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND), FREQTRADE_API_URL="http://bot:8080"
    ) as client:
        body = client.get("/api/v1/portfolio").json()
    assert body["source"] == "simulated" and body["stake_currency"] == "USDT"
    assert body["total_in_stake"] == "1000.5"
    assert body["balances"][0] == {
        "asset": "USDT",
        "free": "950.123456789",
        "used": "0",
        "total": "950.123456789",
    }


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (FreqtradeUnavailable("bot answered HTTP 401"), "bot answered HTTP 401"),
        (None, "bot unreachable"),
        ({"currencies": [{"currency": "USDT"}]}, "bot answered unexpected data"),
        ({"currencies": [], "total": True, "stake": "USDT"}, "bot answered unexpected data"),
    ],
)
def test_a_failing_bot_is_unavailable_with_null_numbers(
    bot: dict[str, Any], answer: Any, reason: str
) -> None:
    if answer is not None:
        bot["balance"] = answer
    with client_for(
        BOUND, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND), FREQTRADE_API_URL="http://bot:8080"
    ) as client:
        body = client.get("/api/v1/portfolio").json()
    assert body["source"] == "unavailable" and body["reason"] == reason
    no_numbers(body, PORTFOLIO_NUMBERS)


# Metrics ----------------------------------------------------------------------------------------


def trade(open_rate: float, close_rate: float, profit: float, day: int) -> dict[str, Any]:
    return {
        "is_open": False,
        "amount": 1,
        "open_rate": open_rate,
        "close_rate": close_rate,
        "fee_open": 0.001,
        "fee_close": 0.001,
        "close_profit_abs": profit,
        "open_date": f"2026-01-0{day} 00:00:00+00:00",
        "close_date": f"2026-01-0{day} 01:00:00+00:00",
    }


def test_metrics_for_the_bound_bot_are_simulated(bot: dict[str, Any]) -> None:
    bot["balance"] = BALANCE
    bot["trades"] = {
        "trades": [
            trade(100, 110, 9.79, 1),
            trade(110, 105, -5.215, 2),
            {"is_open": True, "close_date": None},
        ]
    }
    with client_for(
        BOUND, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND), FREQTRADE_API_URL="http://bot:8080"
    ) as client:
        body = client.get("/api/v1/metrics?scope=simulated").json()
    assert body["source"] == "simulated" and body["trade_count"] == 2
    assert body["net_pnl"] == "4.575" and "closed trade" in body["basis"]


@pytest.mark.parametrize("trades", [[], [{"is_open": True, "close_date": None}]])
def test_no_closed_trades_is_unavailable_not_zero(bot: dict[str, Any], trades: list[Any]) -> None:
    bot["balance"] = BALANCE
    bot["trades"] = {"trades": trades}
    with client_for(
        BOUND, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND), FREQTRADE_API_URL="http://bot:8080"
    ) as client:
        body = client.get("/api/v1/metrics").json()
    assert body["source"] == "unavailable" and body["reason"] == "no closed trades yet"
    no_numbers(body, METRIC_NUMBERS)


def test_metrics_unbound_or_broken_are_unavailable(bot: dict[str, Any]) -> None:
    with client_for(OTHER, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND)) as client:
        assert client.get("/api/v1/metrics").json()["reason"] == "no simulated account bound"
    bot["balance"] = BALANCE
    bot["trades"] = {"trades": [{"is_open": False, "close_date": "x"}]}
    with client_for(BOUND, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND)) as client:
        body = client.get("/api/v1/metrics").json()
    assert body["reason"] == "bot answered unexpected data"
    no_numbers(body, METRIC_NUMBERS)
    with client_for(BOUND, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND)) as client:
        bot.clear()
        assert client.get("/api/v1/metrics").json()["reason"] == "bot unreachable"


@pytest.mark.parametrize("scope", ["live", "testnet", "dry-run", ""])
def test_other_metric_scopes_are_422(scope: str) -> None:
    with client_for(BOUND) as client:
        assert client.get(f"/api/v1/metrics?scope={scope}").status_code == 422


# Prices and candles validation --------------------------------------------------------------------


def price(symbol: str, exchange_ts: str) -> str:
    return json.dumps(
        {
            "symbol": symbol,
            "bid": "1.50",
            "ask": "1.51",
            "last": "1.505",
            "exchange_ts": exchange_ts,
            "received_ts": exchange_ts,
            "source": "public",
        }
    )


def test_prices_label_each_pair_and_never_invent_one() -> None:
    fresh = "2027-01-15T08:00:00+00:00"  # = NOW
    old = "2027-01-15T07:59:00+00:00"
    redis = FakeRedis(
        {
            "prices:last:BTCUSDT": price("BTC/USDT", fresh),
            "prices:last:ETHUSDT": price("ETH/USDT", old),
        }
    )
    with client_for(BOUND) as client:
        client.app.state.auth = SimpleNamespace(redis=redis)  # type: ignore[attr-defined]
        body = client.get("/api/v1/prices").json()
    by = {p["symbol"]: p for p in body["prices"]}
    assert by["BTC/USDT"]["source"] == "live" and by["BTC/USDT"]["stale"] is False
    assert by["BTC/USDT"]["bid"] == "1.50"
    assert by["ETH/USDT"]["stale"] is True
    assert by["BNB/USDT"]["source"] == "unavailable" and by["BNB/USDT"]["bid"] is None


@pytest.mark.parametrize("redis", [FakeRedis(fail=True), None])
def test_without_redis_every_price_is_unavailable(redis: FakeRedis | None) -> None:
    with client_for(BOUND) as client:
        client.app.state.auth = None if redis is None else SimpleNamespace(redis=redis)  # type: ignore[attr-defined]
        body = client.get("/api/v1/prices").json()
    assert {p["source"] for p in body["prices"]} == {"unavailable"}
    assert all(p["bid"] is None and p["last"] is None for p in body["prices"])


@pytest.mark.parametrize(
    "query",
    [
        "symbol=SOL/USDT&timeframe=1h&from=2026-01-01T00:00:00Z&to=2026-01-02T00:00:00Z",
        "symbol=BTC/USDT&timeframe=15m&from=2026-01-01T00:00:00Z&to=2026-01-02T00:00:00Z",
        "symbol=BTC/USDT&timeframe=1h&from=2026-01-02T00:00:00Z&to=2026-01-01T00:00:00Z",
        "symbol=BTC/USDT&timeframe=1h&from=2026-01-01T00:00:00&to=2026-01-02T00:00:00",
        "symbol=BTC/USDT&timeframe=1h",
    ],
)
def test_candle_requests_are_validated(query: str) -> None:
    with client_for(BOUND) as client:
        assert client.get(f"/api/v1/candles?{query}").status_code == 422


# The Freqtrade client -----------------------------------------------------------------------------


class FakeConnection:
    """Stands in for http.client.HTTP(S)Connection; records what was asked."""

    seen: ClassVar[dict[str, Any]] = {}
    outcome: ClassVar[Any] = (200, b"{}")

    def __init__(self, host: str, port: int | None, timeout: int) -> None:
        FakeConnection.seen = {"host": host, "port": port, "timeout": timeout}

    def request(self, method: str, url: str, headers: dict[str, str]) -> None:
        FakeConnection.seen.update(method=method, url=url, headers=headers)
        if isinstance(FakeConnection.outcome, Exception):
            raise FakeConnection.outcome

    def getresponse(self) -> Any:
        status, body = FakeConnection.outcome
        return SimpleNamespace(status=status, read=lambda: body)

    def close(self) -> None:
        return None


@pytest.fixture
def fake_http(monkeypatch: pytest.MonkeyPatch) -> type[FakeConnection]:
    monkeypatch.setattr(http.client, "HTTPConnection", FakeConnection)
    monkeypatch.setattr(http.client, "HTTPSConnection", FakeConnection)
    return FakeConnection


def test_the_client_parses_numbers_as_decimal_and_sends_basic_auth(
    fake_http: type[FakeConnection],
) -> None:
    fake_http.outcome = (200, b'{"total": 0.1, "n": 3}')
    settings = make_settings(
        FREQTRADE_API_URL="http://bot:8080/",
        FREQTRADE_API_USERNAME="u",
        FREQTRADE_API_PASSWORD=PLACEHOLDER,
    )
    data = freqtrade_client._request(settings, "balance")
    assert data == {"total": Decimal("0.1"), "n": 3} and isinstance(data["total"], Decimal)
    seen = fake_http.seen
    assert (seen["host"], seen["port"], seen["timeout"]) == ("bot", 8080, 2)
    assert seen["method"] == "GET" and seen["url"] == "/api/v1/balance"
    assert seen["headers"]["Authorization"].startswith("Basic ")


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        ((401, b"no"), "bot answered HTTP 401"),
        ((500, b"oops"), "bot answered HTTP 500"),
        (ConnectionRefusedError(), "bot unreachable"),
        (TimeoutError(), "bot unreachable"),
        (http.client.RemoteDisconnected("closed"), "bot unreachable"),
        ((200, b"not json"), "bot answered invalid JSON"),
    ],
)
def test_client_failures_have_fixed_reasons_without_credentials(
    fake_http: type[FakeConnection], outcome: Any, reason: str
) -> None:
    fake_http.outcome = outcome
    settings = make_settings(FREQTRADE_API_URL="https://bot", FREQTRADE_API_PASSWORD=PLACEHOLDER)
    with pytest.raises(FreqtradeUnavailable) as raised:
        freqtrade_client._request(settings, "balance")
    assert raised.value.reason == reason and PLACEHOLDER not in str(raised.value)


def test_an_unconfigured_bot_is_unavailable() -> None:
    with pytest.raises(FreqtradeUnavailable, match="not configured"):
        freqtrade_client._request(make_settings(), "balance")


@pytest.mark.parametrize("url", ["ftp://bot", "http://user:pw@bot:8080", "bot:8080"])
def test_bad_bot_urls_are_refused_in_settings(url: str) -> None:
    with pytest.raises(ValueError):
        make_settings(FREQTRADE_API_URL=url)


def test_no_value_in_an_unavailable_response_looks_like_a_number(bot: dict[str, Any]) -> None:
    """A40: with the backend returning nothing, no number appears in any read endpoint."""
    with client_for(BOUND, FREQTRADE_DRYRUN_ACCOUNT_ID=str(BOUND)) as client:
        client.app.state.auth = None  # type: ignore[attr-defined]
        for path in ("/api/v1/portfolio", "/api/v1/metrics", "/api/v1/prices"):
            body = client.get(path).json()
            values = json.dumps({k: v for k, v in body.items() if k != "as_of"})
            stripped = re.sub(
                r'"(as_of|exchange_ts|scope|basis|reason|source|symbol|stake_currency)"'
                r': "[^"]*"',
                "",
                values,
            )
            assert not re.search(r":\s*-?\d", stripped), (path, body)
