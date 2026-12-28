"""ADR-017: the practice account's exposure and exchange filters, without a database."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from riskengine import practice
from riskengine.contracts import PAIRS, PracticeFill
from riskengine.equity import Balance, Mark

D = Decimal
ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


def books(pending: dict[str, Decimal] | None = None, **held: str) -> practice.Books:
    balances = tuple(Balance(asset, D(v), D(0)) for asset, v in {"USDT": "500", **held}.items())
    return practice.Books(balances, pending or {})


def mark(pair: str, bid: str, age: float = 1) -> dict[str, Mark]:
    return {pair: Mark(pair, D(bid), NOW - timedelta(seconds=age))}


def test_exposure_is_holdings_at_the_bid_plus_pending_entries() -> None:
    found = practice.exposure(
        books({"BTC/USDT": D("100"), "ETH/USDT": D("50")}, BTC="0.01", BNB="0"),
        mark("BTC/USDT", "60000"),
        NOW,
    )
    assert found is not None
    assert found.open_notional == {"BTC/USDT": D("700.00"), "ETH/USDT": D("50")}
    assert found.total() == D("750.00")


def test_a_mark_stored_while_the_request_is_decided_still_counts() -> None:
    found = practice.exposure(books(BTC="0.01"), mark("BTC/USDT", "60000", -5), NOW)
    assert found is not None and found.open_notional == {"BTC/USDT": Decimal("600.00")}


@pytest.mark.parametrize("age", [30.001, -5.001])
def test_a_held_coin_without_a_fresh_mark_makes_exposure_unknown(age: float) -> None:
    assert practice.exposure(books(BTC="0.01"), mark("BTC/USDT", "60000", age), NOW) is None
    assert practice.exposure(books(BTC="0.01"), {}, NOW) is None
    assert practice.exposure(books(BTC="0.01"), mark("BTC/USDT", "60000", 30), NOW) is not None


# What Binance changed after the snapshot of 9 Dec 2026. Add a line with each change of ours.
CHANGED_SINCE = {("BNB/USDT", "tick_size"): D("0.1")}  # seen 28 Dec 2026


def test_the_filters_are_the_exchanges_own() -> None:
    found = practice.load_filters(ROOT / "config" / "practice_filters.toml")
    assert set(found) == set(PAIRS)
    info = ROOT / "backtest" / "markets" / "binance_spot_exchange_info_2026-12-09.json"
    for symbol in json.loads(info.read_text("utf-8"))["symbols"]:
        pair = f"{symbol['baseAsset']}/{symbol['quoteAsset']}"
        rules = found[pair]
        filters = {f["filterType"]: f for f in symbol["filters"]}
        published = {
            "tick_size": D(filters["PRICE_FILTER"]["tickSize"]),
            "step_size": D(filters["LOT_SIZE"]["stepSize"]),
            "min_qty": D(filters["LOT_SIZE"]["minQty"]),
            "min_notional": D(filters["NOTIONAL"]["minNotional"]),
        }
        for name, value in published.items():
            assert getattr(rules, name) == CHANGED_SINCE.get((pair, name), value), (pair, name)


def test_unusable_filters_configure_nothing(tmp_path: Path) -> None:
    good = (ROOT / "config" / "practice_filters.toml").read_text("utf-8")
    bad = tmp_path / "f.toml"
    for text in ("not toml [", good.replace('"5"', "5"), good.split('["BNB/USDT"]')[0]):
        bad.write_text(text, "utf-8")
        assert practice.load_filters(bad) == {}
    bad.write_text(good.replace('min_notional = "5"\n', "", 1), "utf-8")
    assert practice.load_filters(bad) == {}
    assert practice.filters_from_env({}) == {}
    assert practice.filters_from_env({practice.FILTERS_ENV: str(tmp_path / "absent")}) == {}


@pytest.mark.parametrize(
    ("change", "order"),
    [
        ({"quantity": 1}, {}),
        ({"price": "-1"}, {}),
        ({"filled_at": "1766570000"}, {}),
        ({"extra": "x"}, {}),
        ({}, {"side": "short"}),
        ({}, {"symbol": "DOGE/USDT"}),
        ({}, {"order_ref": "a b"}),
        ({}, {"order_type": "oco"}),
        ({}, {"price": None}),
        ({}, {"extra": "x"}),
    ],
)
def test_a_malformed_fill_is_refused(change: dict[str, Any], order: dict[str, Any]) -> None:
    placed = {
        "order_ref": "dry_run_buy_BTC/USDT_1",
        "client_order_id": None,
        "symbol": "BTC/USDT",
        "side": "sell",
        "order_type": "limit",
        "quantity": "1",
        "price": "1",
        "placed_at": "2026-12-24T12:00:00+00:00",
    }
    body: dict[str, Any] = {
        "account_id": "8a0e1a52-4f6c-4b7c-9d33-1d2c3b4a5f60",
        "order": placed,
        "quantity": "1",
        "price": "1",
        "filled_at": "2026-12-24T12:00:00+00:00",
        "reported_at": "2026-12-24T12:00:01+00:00",
    }
    PracticeFill.model_validate(body)
    with pytest.raises(ValueError):
        PracticeFill.model_validate(body | change | {"order": placed | order})
