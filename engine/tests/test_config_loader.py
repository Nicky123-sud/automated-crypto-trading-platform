"""S3-09a: the engine loader's validation, without a database (the database tests, with a
frozen clock, are in ``db/tests/test_config_loader_db.py``, run by CI's database job)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from engine.config_loader import EffectiveConfig, _parse, effective_configs

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def test_now_must_be_aware() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        effective_configs(object(), uuid.uuid4(), datetime(2026, 1, 1))  # noqa: DTZ001


@pytest.mark.parametrize(
    "row",
    [
        ("i", "s", 1, ["DOGE/USDT"], "0.1", {}, NOW),
        ("i", "s", 1, [], "0.1", {}, NOW),
        ("i", "s", 1, ["BTC/USDT"], "1.5", {}, NOW),
        ("i", "s", 1, ["BTC/USDT"], "0.1", {"x": 1}, NOW),  # a number, not a Decimal string
        ("i", "s", 1, ["BTC/USDT"], "0.1", {"x": "abc"}, NOW),
    ],
)
def test_an_invalid_row_is_never_run(row: tuple[Any, ...]) -> None:
    assert _parse(row) is None


def test_a_valid_row_parses_to_decimal() -> None:
    parsed = _parse(("i", "s", 2, ["BTC/USDT"], Decimal("0.25"), {"stop_distance": "0.02"}, NOW))
    assert isinstance(parsed, EffectiveConfig)
    assert parsed.allocation == Decimal("0.25") and parsed.params == {
        "stop_distance": Decimal("0.02")
    }
