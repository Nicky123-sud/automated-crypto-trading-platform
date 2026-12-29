"""The daily loss rule shared by the risk engine and the backtest (TD-71; A5, A44)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from tradecore.dayloss import daily_loss, limit_reached, midnight, trading_day

D = Decimal


@pytest.mark.parametrize(
    ("equity", "reached"), [("9800.01", False), ("9800", True), ("9799.99", True), ("12000", False)]
)
def test_exactly_the_limit_is_reached(equity: str, reached: bool) -> None:
    assert limit_reached(daily_loss(D(10000), D(equity)), D("0.02")) is reached


def test_a_gain_is_a_negative_loss_and_the_start_must_be_positive() -> None:
    assert daily_loss(D(100), D(110)) == D("-0.1")
    with pytest.raises(ValueError, match="positive"):
        daily_loss(D(0), D(1))


def test_the_day_is_the_utc_day() -> None:
    nairobi = timezone(timedelta(hours=3))
    assert trading_day(datetime(2026, 1, 2, 2, 59, tzinfo=nairobi)) == date(2026, 1, 1)
    assert trading_day(datetime(2026, 1, 2, 3, 0, tzinfo=nairobi)) == date(2026, 1, 2)
    assert midnight(date(2026, 1, 2)) == datetime(2026, 1, 2, tzinfo=UTC)
    with pytest.raises(ValueError, match="time zone"):
        trading_day(datetime(2026, 1, 2))  # noqa: DTZ001 - refused
