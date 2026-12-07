"""Property tests for the fill rules (S3-02): never better than the limit or the stop; rounding
never adds quantity; the same inputs give the same bytes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from backtest.costs import NoCost
from backtest.fills import Candle, Fill, simulate, to_json
from backtest.intents import Intent
from hypothesis import given, settings
from hypothesis import strategies as st

from tradecore.money import SymbolRules

D = Decimal

T0 = datetime(2026, 1, 1, tzinfo=UTC)
TF = timedelta(minutes=5)
RULES = SymbolRules(
    "BTC/USDT", tick_size=D("0.01"), step_size=D("0.001"), min_qty=D("0.001"), min_notional=D("1")
)

cents = st.integers(min_value=5_000, max_value=20_000).map(lambda n: D(n) / 100)


@st.composite
def candle_series(draw: st.DrawFn, length: int = 8) -> list[Candle]:
    series = []
    for i in range(length):
        a, b, c, d = (draw(cents) for _ in range(4))
        low, high = min(a, b, c, d), max(a, b, c, d)
        series.append(
            Candle(
                T0 + i * TF,
                b if low <= b <= high else low,
                high,
                low,
                c if low <= c <= high else high,
            )
        )
    return series


@st.composite
def intents(draw: st.DrawFn) -> Intent:
    entry = draw(cents)
    return Intent(
        id=0,
        pair="BTC/USDT",
        entry_time=T0,
        entry_type=draw(st.sampled_from(["limit", "market"])),
        entry_price=entry,
        quantity=draw(st.integers(min_value=10, max_value=5_000).map(lambda n: D(n) / 1000)),
        stop=draw(st.none() | cents.filter(lambda s: s < entry)),
        exit_time=T0 + draw(st.integers(min_value=1, max_value=6)) * TF,
        exit_type=draw(st.sampled_from(["limit", "market"])),
        exit_price=draw(cents),
        exit_reason="roi",
    )


def run(series: list[Candle], intent: Intent, window: int) -> list[Fill]:
    return simulate(
        [intent],
        {"BTC/USDT": series},
        {"BTC/USDT": RULES},
        NoCost(),
        timeframe=TF,
        entry_window=window,
    )


@settings(max_examples=300, deadline=None)
@given(candle_series(), intents(), st.integers(min_value=1, max_value=3))
def test_never_better_than_the_market_allowed(
    series: list[Candle], intent: Intent, window: int
) -> None:
    (fill,) = run(series, intent, window)
    by_time = {c.open_time: c for c in series}
    assert fill.quantity <= intent.quantity  # rounding never adds quantity
    if fill.entry_price is None:
        return
    assert fill.entry_time is not None
    entered = by_time[fill.entry_time]
    assert fill.entry_time > intent.entry_time  # never on Freqtrade's own entry candle
    if intent.entry_type == "limit":
        assert fill.entry_price >= intent.entry_price  # a buy never fills below its limit
        assert entered.low <= fill.entry_price - RULES.tick_size  # it traded through
    else:
        assert fill.entry_price >= entered.open
    if fill.exit_price is None:
        return
    assert fill.exit_time is not None
    exited = by_time[fill.exit_time]
    assert entered.low <= exited.high  # sanity: real candles
    if fill.exit_kind == "stop":
        assert intent.stop is not None
        assert fill.exit_price <= intent.stop  # a stop never fills above the stop
        assert fill.exit_price <= exited.open or exited.open > intent.stop
    elif fill.exit_kind == "limit":
        assert fill.exit_price <= intent.exit_price  # a sell never fills above its target
        assert exited.high >= fill.exit_price + RULES.tick_size
        assert fill.exit_time > intent.exit_time
    else:
        assert fill.exit_price <= exited.open


@settings(max_examples=100, deadline=None)
@given(candle_series(), intents())
def test_the_same_inputs_give_the_same_bytes(series: list[Candle], intent: Intent) -> None:
    assert to_json(run(series, intent, 2)) == to_json(run(list(series), intent, 2))
