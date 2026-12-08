"""Reading order intents from a synthetic Freqtrade export (S3-02). No real result is committed."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest.intents import REQUIRED_FIELDS, IntentFormatError, from_freqtrade

FIXTURE = (Path(__file__).parent / "fixtures" / "freqtrade_result.json").read_text(encoding="utf-8")


def export(*trades: dict[str, Any], name: str = "S") -> str:
    return json.dumps({"strategy": {name: {"trades": list(trades)}}})


def trade(**overrides: Any) -> dict[str, Any]:
    base = json.loads(FIXTURE)["strategy"]["SyntheticStrategy"]["trades"][1]
    base.update(overrides)
    return dict(base)


def test_the_fixture_reads_as_exact_decimals() -> None:
    first, second = from_freqtrade(FIXTURE)
    assert first.pair == "BTC/USDT" and first.id == 0
    assert first.entry_price == Decimal("100.12") and first.quantity == Decimal("0.123456789")
    assert first.stop == Decimal("98.0") and first.exit_price == Decimal("103.5")
    assert first.entry_time == datetime(2026, 1, 1, 0, 5, tzinfo=UTC)
    assert first.entry_type == "limit" and first.exit_type == "limit"
    assert second.exit_type == "stop" and second.exit_reason == "stop_loss"
    assert second.quantity == Decimal("2.5") and second.entry_price == Decimal(50)
    for intent in (first, second):
        for value in (intent.entry_price, intent.quantity, intent.exit_price):
            assert isinstance(value, Decimal)


def test_numbers_never_pass_through_float() -> None:
    # 0.1 + 0.2 style values stay exactly as written in the JSON text.
    (intent,) = from_freqtrade(export(trade(open_rate=0.30000000000000004, amount=0.1)))
    assert intent.entry_price == Decimal("0.30000000000000004")
    assert intent.quantity == Decimal("0.1")


def test_order_types_come_from_the_strategy_config() -> None:
    (intent,) = from_freqtrade(
        export(trade(exit_reason="exit_signal")), entry_type="market", exit_type="market"
    )
    assert intent.entry_type == "market" and intent.exit_type == "market"


def test_a_missing_stop_is_none() -> None:
    (intent,) = from_freqtrade(export(trade(stop_loss_abs=None)))
    assert intent.stop is None


@pytest.mark.parametrize("field", REQUIRED_FIELDS)
def test_every_required_field_is_named_when_missing(field: str) -> None:
    broken = trade()
    del broken[field]
    with pytest.raises(IntentFormatError, match=repr(field)):
        from_freqtrade(export(broken))


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"is_short": True}, "short trades are refused"),
        ({"open_rate": "abc"}, "open_rate"),
        ({"open_rate": True}, "open_rate"),
        ({"amount": 0}, "amount"),
        ({"amount": -1}, "amount"),
        ({"close_rate": [1]}, "close_rate"),
        ({"open_date": "yesterday"}, "open_date"),
        ({"open_date": "2026-01-01 00:00:00"}, "time zone"),
        ({"exit_reason": ""}, "exit_reason"),
        ({"pair": "BTCUSDT"}, "pair"),
        ({"open_rate": "NaN"}, "open_rate"),
    ],
)
def test_bad_fields_are_refused_with_their_name(overrides: dict[str, Any], match: str) -> None:
    with pytest.raises(IntentFormatError, match=match):
        from_freqtrade(export(trade(**overrides)))


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "{}",
        json.dumps({"strategy": {}}),
        json.dumps({"strategy": {"A": {"trades": []}, "B": {"trades": []}}}),
        json.dumps({"strategy": {"S": {"trades": "x"}}}),
        json.dumps({"strategy": {"S": {"trades": [1]}}}),
        json.dumps({"strategy": {"S": {}}}),
    ],
)
def test_bad_shapes_are_refused_and_nothing_partial_returns(raw: str) -> None:
    with pytest.raises(IntentFormatError):
        from_freqtrade(raw)


def test_a_named_strategy_is_selected() -> None:
    raw = json.dumps({"strategy": {"A": {"trades": [trade()]}, "B": {"trades": []}}})
    assert len(from_freqtrade(raw, strategy="A")) == 1
    assert from_freqtrade(raw, strategy="B") == []
    with pytest.raises(IntentFormatError):
        from_freqtrade(raw, strategy="C")


def test_one_bad_trade_refuses_the_whole_export() -> None:
    with pytest.raises(IntentFormatError, match="trade 1"):
        from_freqtrade(export(trade(), trade(is_short=True)))
