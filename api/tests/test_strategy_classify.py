"""S3-09a: validation, canonical hash and the risk-increase classification table (no services)."""

from __future__ import annotations

import hashlib
from decimal import Decimal

import pytest

from tradeapi.strategies.classify import (
    RISK_LIMIT_KEYS,
    TIMEFRAMES,
    ConfigContent,
    ConfigError,
    config_hash,
    content,
    risk_increasing,
)

BASE = content(["BTC/USDT", "ETH/USDT"], "0.25", {"stop_distance": "0.02", "ema_fast": "12"})


def changed(**kwargs: object) -> ConfigContent:
    pairs = kwargs.get("pairs", list(BASE.pairs))
    allocation = kwargs.get("allocation", "0.25")
    params = kwargs.get("params", {"stop_distance": "0.02", "ema_fast": "12"})
    return content(pairs, allocation, params)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("proposal", "expected"),
    [
        (changed(), False),  # identical
        (changed(pairs=["BTC/USDT"]), False),  # a pair removed
        (changed(pairs=["BTC/USDT", "ETH/USDT", "BNB/USDT"]), True),  # a pair added
        (changed(allocation="0.20"), False),  # smaller allocation
        (changed(allocation="0.30"), True),  # larger allocation
        (changed(params={"stop_distance": "0.01", "ema_fast": "12"}), False),  # narrower stop
        (changed(params={"stop_distance": "0.03", "ema_fast": "12"}), True),  # wider stop
        (changed(params={"stop_distance": "0.02", "ema_fast": "13"}), True),  # any other change
        (changed(params={"stop_distance": "0.02"}), True),  # a parameter removed
        (changed(params={"stop_distance": "0.02", "ema_fast": "12", "new": "1"}), True),  # added
        (changed(allocation="0.250"), False),  # the same value in another notation
    ],
)
def test_the_classification_table(proposal: ConfigContent, expected: bool) -> None:
    assert risk_increasing(proposal, BASE) is expected


def test_going_from_cash_to_any_configuration_is_an_increase() -> None:
    assert risk_increasing(BASE, None) is True


@pytest.mark.parametrize(
    ("pairs", "allocation", "params", "message"),
    [
        ([], "0.1", {}, "at least one pair"),
        (["DOGE/USDT"], "0.1", {}, "not approved"),
        (["BTC/USDT", "BTC/USDT"], "0.1", {}, "twice"),
        (["BTC/USDT"], 0.1, {}, "Decimal string"),  # a JSON number is refused
        (["BTC/USDT"], "1e-1", {}, "Decimal string"),
        (["BTC/USDT"], "0", {}, "above 0"),
        (["BTC/USDT"], "1.01", {}, "at most 1"),
        (["BTC/USDT"], "0.1", {"Bad-Key": "1"}, "snake_case"),
        (["BTC/USDT"], "0.1", {"stop_distance": "0"}, "stop_distance"),
        (["BTC/USDT"], "0.1", {"x": 1}, "Decimal string"),
        (["BTC/USDT"], "0.1", {f"p{i}": "1" for i in range(41)}, "at most 40"),
    ],
)
def test_invalid_proposals_are_refused(
    pairs: list[str], allocation: object, params: dict[str, object], message: str
) -> None:
    with pytest.raises(ConfigError, match=message):
        content(pairs, allocation, params)


@pytest.mark.parametrize("key", sorted(RISK_LIMIT_KEYS))
def test_risk_limits_are_never_configured_here(key: str) -> None:
    with pytest.raises(ConfigError, match="risk limit"):
        content(["BTC/USDT"], "0.1", {key: "0.01"})


def test_the_hash_is_canonical_and_binds_every_field() -> None:
    same = content(["ETH/USDT", "BTC/USDT"], "0.250", {"ema_fast": "12.0", "stop_distance": "0.02"})
    assert config_hash("ema_rsi_trend", same) == config_hash("ema_rsi_trend", BASE)
    assert config_hash("other", BASE) != config_hash("ema_rsi_trend", BASE)
    assert config_hash("ema_rsi_trend", changed(allocation="0.26")) != config_hash(
        "ema_rsi_trend", BASE
    )
    assert len(config_hash("ema_rsi_trend", BASE)) == 64


def test_content_is_decimal() -> None:
    assert BASE.allocation == Decimal("0.25")
    assert BASE.params["stop_distance"] == Decimal("0.02")
    assert BASE.pairs == ("BTC/USDT", "ETH/USDT")


def test_the_candle_size_is_one_of_five_and_part_of_the_hash() -> None:
    sizes = {t: content(["BTC/USDT"], "0.1", {}, t) for t in TIMEFRAMES}
    assert TIMEFRAMES == ("5m", "15m", "1h", "4h", "1d")
    assert len({config_hash("s", c) for c in sizes.values()}) == len(TIMEFRAMES)
    for wrong in ("1m", "60m", "", "1H"):
        with pytest.raises(ConfigError, match="timeframe"):
            content(["BTC/USDT"], "0.1", {}, wrong)


def test_a_configuration_from_before_candle_sizes_keeps_its_hash_and_is_read_as_5m() -> None:
    old = content(["BTC/USDT"], "0.1", {})
    assert old.candle_size == "5m"
    # The hash as it was computed before TD-49 (and is stored with those approvals).
    canonical = '{"allocation":"0.1","pairs":["BTC/USDT"],"params":{},"strategy":"s"}'
    assert config_hash("s", old) == hashlib.sha256(canonical.encode()).hexdigest()
    named = content(["BTC/USDT"], "0.1", {}, "5m")
    assert config_hash("s", named) != config_hash("s", old)
    assert risk_increasing(named, old) is False
    assert risk_increasing(content(["BTC/USDT"], "0.1", {}, "1h"), old) is True
    assert risk_increasing(old, content(["BTC/USDT"], "0.1", {}, "1h")) is True
