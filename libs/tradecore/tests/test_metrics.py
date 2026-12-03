"""Known-answer tests. Every expected value below was worked out by hand (shown in comments)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from tradecore.metrics import Trade, compute_metrics
from tradecore.money import MoneyError

T0 = datetime(2026, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
PLACES = Decimal("0.000001")


def q(value: Decimal | None) -> Decimal:
    assert value is not None
    return value.quantize(PLACES)


def trade(start_day: int, days: int, notional: str, fees: str, pnl: str) -> Trade:
    return Trade(
        entry_time=T0 + start_day * DAY,
        exit_time=T0 + (start_day + days) * DAY,
        entry_notional=Decimal(notional),
        exit_notional=Decimal(notional) + Decimal(pnl) + Decimal(fees),
        fees=Decimal(fees),
        net_pnl=Decimal(pnl),
    )


# Reference series: equity 100 -> 110 -> 99 -> 108.9 (returns +10%, -10%, +10%).
EQUITY = [Decimal("100"), Decimal("110"), Decimal("99"), Decimal("108.9")]
# Trades (net of fees): +30, -10, +20, -5. Durations 1+1+2+1 = 5 days in a 10-day period.
TRADES = [
    trade(0, 1, "100", "0.2", "30"),
    trade(2, 1, "100", "0.2", "-10"),
    trade(4, 2, "100", "0.2", "20"),
    trade(7, 1, "100", "0.2", "-5"),
]


def test_trade_metrics() -> None:
    m = compute_metrics(
        equity=EQUITY, trades=TRADES, periods_per_year=1, period_start=T0, period_end=T0 + 10 * DAY
    )
    assert m.net_pnl == Decimal("35")  # 30 - 10 + 20 - 5
    assert m.total_fees == Decimal("0.8")  # 4 x 0.2
    assert m.trade_count == 4
    assert m.win_rate == Decimal("0.5")  # 2 of 4
    assert q(m.profit_factor) == Decimal("3.333333")  # 50 / 15
    assert m.expectancy == Decimal("8.75")  # 35 / 4


def test_curve_metrics() -> None:
    m = compute_metrics(
        equity=EQUITY, trades=TRADES, periods_per_year=1, period_start=T0, period_end=T0 + 10 * DAY
    )
    assert m.max_drawdown == Decimal("0.1")  # 110 -> 99
    assert m.max_drawdown_duration == 2  # 99 and 108.9 both below the 110 peak
    # Sharpe: mean 1/30, sample sd 0.2/sqrt(3) -> sqrt(3)/6 = 0.288675
    assert q(m.sharpe) == Decimal("0.288675")
    # Sortino: downside dev sqrt(0.01/3) -> (1/30) / 0.057735 = 1/sqrt(3) = 0.577350
    assert q(m.sortino) == Decimal("0.577350")
    # CAGR over 3 yearly periods: 1.089^(1/3) - 1 = 0.028828
    assert q(m.cagr) == Decimal("0.028828")
    # Calmar: unrounded CAGR 0.0288276 / 0.1 (1.0288276^3 = 1.0890000)
    assert q(m.calmar) == Decimal("0.288276")
    assert m.exposure == Decimal("0.5")  # 5 of 10 days
    # Turnover: traded notional (4 x 100 entries + exits 130.2, 90.2, 120.2, 95.2 = 435.8)
    # = 835.8, divided by average equity (417.9 / 4 = 104.475) = 8.0
    assert m.turnover == Decimal("8")


def test_annualisation_scales_by_sqrt_of_periods() -> None:
    daily = compute_metrics(
        equity=EQUITY, trades=[], periods_per_year=365, period_start=T0, period_end=T0 + 3 * DAY
    )
    # sqrt(3)/6 x sqrt(365) = 5.5151307
    assert q(daily.sharpe) == Decimal("5.515131")


def test_no_trades() -> None:
    m = compute_metrics(
        equity=[Decimal(100)], trades=[], periods_per_year=365, period_start=T0, period_end=T0 + DAY
    )
    assert m.trade_count == 0
    assert m.net_pnl == 0
    assert m.win_rate is None
    assert m.profit_factor is None
    assert m.expectancy is None
    assert m.sharpe is None
    assert m.sortino is None
    assert m.cagr is None
    assert m.calmar is None
    assert m.max_drawdown == 0
    assert m.exposure == 0


def test_all_wins_and_all_losses() -> None:
    wins = [trade(0, 1, "100", "0", "5"), trade(1, 1, "100", "0", "5")]
    losses = [trade(0, 1, "100", "0", "-5"), trade(1, 1, "100", "0", "-5")]
    rising = [Decimal(100), Decimal(105), Decimal(110)]
    falling = [Decimal(100), Decimal(95), Decimal(90)]
    kwargs = {"periods_per_year": 365, "period_start": T0, "period_end": T0 + 2 * DAY}
    up = compute_metrics(equity=rising, trades=wins, **kwargs)  # type: ignore[arg-type]
    assert up.profit_factor is None  # no losses: undefined, never infinity
    assert up.win_rate == 1
    assert up.sortino is None  # no downside
    assert up.calmar is None  # no drawdown
    down = compute_metrics(equity=falling, trades=losses, **kwargs)  # type: ignore[arg-type]
    assert down.profit_factor == 0
    assert down.win_rate == 0
    assert down.max_drawdown == Decimal("0.1")
    assert down.max_drawdown_duration == 2


def test_flat_curve_has_no_sharpe() -> None:
    m = compute_metrics(
        equity=[Decimal(100)] * 3,
        trades=[],
        periods_per_year=1,
        period_start=T0,
        period_end=T0 + DAY,
    )
    assert m.sharpe is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"equity": []},
        {"equity": [Decimal(100), Decimal(0)]},
        {"periods_per_year": 0},
        {"period_end": T0},
        {"period_start": datetime(2026, 1, 1)},  # noqa: DTZ001 - naive on purpose
    ],
)
def test_invalid_inputs(kwargs: dict[str, object]) -> None:
    base: dict[str, object] = {
        "equity": EQUITY,
        "trades": [],
        "periods_per_year": 1,
        "period_start": T0,
        "period_end": T0 + DAY,
    }
    with pytest.raises(MoneyError):
        compute_metrics(**{**base, **kwargs})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"entry_time": datetime(2026, 1, 1)},  # noqa: DTZ001 - naive on purpose
        {"exit_time": T0 - DAY},
        {"fees": Decimal(-1)},
        {"net_pnl": Decimal("NaN")},
    ],
)
def test_invalid_trade(kwargs: dict[str, object]) -> None:
    base: dict[str, object] = {
        "entry_time": T0,
        "exit_time": T0 + DAY,
        "entry_notional": Decimal(100),
        "exit_notional": Decimal(100),
        "fees": Decimal(0),
        "net_pnl": Decimal(0),
    }
    with pytest.raises(MoneyError):
        Trade(**{**base, **kwargs})  # type: ignore[arg-type]


def test_total_loss_cagr() -> None:
    # Equity cannot reach zero by validation, so CAGR of a near-total loss stays above -1.
    m = compute_metrics(
        equity=[Decimal(100), Decimal("0.01")],
        trades=[],
        periods_per_year=1,
        period_start=T0,
        period_end=T0 + DAY,
    )
    assert q(m.cagr) == Decimal("-0.999900")
