"""TD-46 (#353): the same order in the same market costs the same on every timeframe."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest.candles import TIMEFRAMES
from backtest.costs import RealisticCosts, SlippageParams, SpreadTable, load_fee_table
from backtest.fills import Candle, Fill, atr_at, simulate
from backtest.intents import Intent
from backtest.minutes import MINUTE, Minutes, MinutesUnreadableError, from_database
from backtest.report import account, verdict

from tradecore.money import SymbolRules

D = Decimal
PAIR = "BTC/USDT"
DAY = datetime(2026, 1, 1, tzinfo=UTC)
FEES = load_fee_table(Path(__file__).resolve().parents[1] / "fees" / "binance_spot_v1.toml")
SPREADS = SpreadTable({PAIR: {h: D(h + 1) / 100_000 for h in range(24)}})  # each hour differs
RULES = {PAIR: SymbolRules(PAIR, D("0.01"), D("0.001"), D("0.001"), D("1"))}
DAYS = 4


def one_minute() -> list[Candle]:
    """Four days around 1000: every minute's range and volume differ, and the price never leaves
    990 to 1010 except where a test moves it."""
    out = []
    for i in range(DAYS * 1440):
        mid = D(1000) + D(i * 7 % 11 - 5) / 10
        spread = D(1) + D(i % 13) / 10
        out.append(
            Candle(DAY + i * MINUTE, mid, mid + spread, mid - spread, mid, D(5 + i * 5 % 17))
        )
    return out


def together(minutes: Sequence[Candle], step: timedelta) -> list[Candle]:
    """The same market in longer candles."""
    size = step // MINUTE
    groups = [minutes[i : i + size] for i in range(0, len(minutes), size)]
    return [
        Candle(
            g[0].open_time,
            g[0].open,
            max(c.high for c in g),
            min(c.low for c in g),
            g[-1].close,
            sum((c.volume or D(0) for c in g), D(0)),
        )
        for g in groups
    ]


def fill(
    minutes: Sequence[Candle],
    step: timedelta,
    *,
    alpha: str = "0.7",
    entered: datetime = DAY + timedelta(days=1),
    known: Minutes | None = None,
    **order: Any,
) -> Fill:
    """One order that fills in the candle opening at ``entered``."""
    intent = Intent(
        id=0,
        pair=PAIR,
        entry_time=entered - step,
        entry_type="market",
        entry_price=D(1000),
        quantity=D("0.5"),
        stop=None,
        exit_time=DAY + timedelta(days=3) - step,
        exit_type="market",
        exit_price=D(1000),
        exit_reason="exit_signal",
    )
    model = RealisticCosts(FEES, SPREADS, SlippageParams(D("0.5"), D(alpha), "synthetic"))
    (made,) = simulate(
        [replace(intent, **order)],
        {PAIR: together(minutes, step)},
        RULES,
        model,
        timeframe=step,
        minutes=known or Minutes.of({PAIR: minutes}),
    )
    return made


@pytest.mark.parametrize("alpha", ["0.3", "0.7", "1.0"])
def test_a_market_order_costs_the_same_on_every_timeframe(alpha: str) -> None:
    fills = {name: fill(one_minute(), step, alpha=alpha) for name, step in TIMEFRAMES.items()}
    assert {f.status for f in fills.values()} == {"filled"}
    assert len({f.entry_costs for f in fills.values()}) == 1, fills
    assert len({f.exit_costs for f in fills.values()}) == 1, fills
    assert fills["4h"].entry_costs.slippage > 0


def test_a_limit_and_a_stop_cost_the_same_on_every_timeframe() -> None:
    """Both are reached in the middle of the longer candles, at one known minute."""
    data = one_minute()
    day2, day3 = 1440 + 13 * 60 + 47, 2 * 1440 + 9 * 60 + 23
    data[day2] = replace(data[day2], low=D(900), volume=D(31))
    data[day3] = replace(data[day3], low=D(800), volume=D(29))
    limit: dict[str, Any] = {"entry_type": "limit", "entry_price": D(950), "stop": D(850)}
    for name, step in TIMEFRAMES.items():
        at = data[day2].open_time
        opened = DAY + ((at - DAY) // step) * step
        made = fill(data, step, entered=opened, **limit)
        assert (made.status, made.exit_kind) == ("filled", "stop"), name
        if name == "1m":
            first = made
        assert made.entry_costs == first.entry_costs, name
        assert made.exit_costs == first.exit_costs, name
    # The spread is the one of the minute's own hour (13h and 9h), not of the candle's first.
    assert first.entry_costs.half_spread == D(950) * D("0.5") * D(14) / 100_000
    assert first.exit_costs.half_spread == D(850) * D("0.5") * D(10) / 100_000


def test_a_limit_sell_is_charged_in_the_minute_that_trades_through_it() -> None:
    data = one_minute()
    hit = 3 * 1440 + 17 * 60 + 5
    data[hit] = replace(data[hit], high=D(1100), volume=D(37))
    data[hit - 30] = replace(data[hit - 30], high=D(1050))  # a mere touch does not fill
    order: dict[str, Any] = {"exit_type": "limit", "exit_price": D(1050)}
    made = [fill(data, step, **order) for step in TIMEFRAMES.values()]
    assert {f.exit_kind for f in made} == {"limit"}
    assert len({f.exit_costs for f in made}) == 1
    assert made[0].exit_costs.half_spread == D(1050) * D("0.5") * D(18) / 100_000


@pytest.mark.parametrize("gone", [0, 5, 14])
def test_a_missing_minute_refuses_the_fill(gone: int) -> None:
    """The fill's own minute, or one its ATR needs: never a zero cost, never a guess."""
    data = one_minute()
    entry = DAY + timedelta(days=1)
    kept = Minutes.of({PAIR: [c for c in data if c.open_time != entry - gone * MINUTE]})
    made = fill(data, TIMEFRAMES["4h"], known=kept)
    assert (made.status, made.reason) == ("no_data", "cost inputs missing at entry")


def test_a_minute_missing_before_the_one_that_fills_refuses_too() -> None:
    data = one_minute()
    hit = 1440 + 60
    data[hit] = replace(data[hit], low=D(900))
    kept = Minutes.of({PAIR: [c for i, c in enumerate(data) if i != hit - 20]})
    order: dict[str, Any] = {"entry_type": "limit", "entry_price": D(950)}
    assert fill(data, TIMEFRAMES["4h"], **order).status == "filled"
    assert fill(data, TIMEFRAMES["4h"], known=kept, **order).status == "no_data"


def test_candles_whose_minutes_never_reach_the_price_refuse_the_fill() -> None:
    data = one_minute()
    dipped = [replace(c, low=D(900)) if i == 1440 + 60 else c for i, c in enumerate(data)]
    order: dict[str, Any] = {"entry_type": "limit", "entry_price": D(950)}
    flat = Minutes.of({PAIR: data})  # the 4h candle dips, its own minutes do not
    assert fill(dipped, TIMEFRAMES["4h"], known=flat, **order).status == "no_data"


def test_without_minutes_a_realistic_model_fills_nothing() -> None:
    data = one_minute()
    assert fill(data, TIMEFRAMES["1h"], known=Minutes.of({})).status == "no_data"


def test_no_later_minute_changes_a_cost() -> None:
    data = one_minute()
    entry = DAY + timedelta(days=1)
    before = fill(data, TIMEFRAMES["4h"])
    changed = [
        replace(c, volume=D(999), high=c.high + 50) if c.open_time > entry else c for c in data
    ]
    after = fill(data, TIMEFRAMES["4h"], known=Minutes.of({PAIR: changed}))
    assert after.entry_costs == before.entry_costs
    assert after.exit_costs != before.exit_costs  # the change itself is seen, later


def test_the_atr_is_the_calibrations_own() -> None:
    """14 true ranges ending at the fill's minute, as ``backtest.calibrate`` fits them."""
    data = one_minute()
    found = Minutes.of({PAIR: data}).opening(PAIR, data[40].open_time)
    ranges = [
        max(
            data[i].high - data[i].low,
            abs(data[i].high - data[i - 1].close),
            abs(data[i].low - data[i - 1].close),
        )
        for i in range(27, 41)
    ]
    assert found is not None and found.atr == sum(ranges, D(0)) / 14
    assert found.volume == data[40].volume
    assert atr_at({c.open_time: c for c in data[27:41]}, data[40], MINUTE) is None


def test_the_same_question_is_read_once() -> None:
    data = {c.open_time: c for c in one_minute()}
    reads: list[datetime] = []

    def load(pair: str, start: datetime, end: datetime) -> list[Candle]:
        reads.append(start)
        return [c for t, c in data.items() if start <= t < end]

    minutes = Minutes(load)
    at = DAY + timedelta(hours=5)
    assert minutes.opening(PAIR, at) == minutes.opening(PAIR, at)
    assert reads == [at - 14 * MINUTE]


CRASH = 2 * 1440 + 6 * 60 + 30  # the minute the second trade's stop is hit


@pytest.mark.parametrize("damage", ["none", "the crash", "earlier", "no volume"])
def test_a_loss_that_cannot_be_charged_never_leaves_a_passing_verdict(damage: str) -> None:
    """The review of #357: one win and one stop-loss on complete 4h candles. When the 1-minute
    data around the crash is damaged the loss drops out, and what is left looks profitable."""
    data, step = one_minute(), TIMEFRAMES["4h"]
    data[1440 + 9 * 60] = replace(data[1440 + 9 * 60], high=D(1100))
    data[CRASH] = replace(data[CRASH], low=D(700))
    known = {
        "none": data,
        "the crash": data[:CRASH] + data[CRASH + 1 :],
        "earlier": data[: CRASH - 100] + data[CRASH - 99 :],
        "no volume": [replace(c, volume=D(0)) if i == CRASH else c for i, c in enumerate(data)],
    }[damage]
    day, minutes = timedelta(days=1), Minutes.of({PAIR: known})
    win: dict[str, Any] = {"exit_type": "limit", "exit_price": D(1060)}
    win["exit_time"] = DAY + day + step
    fills = [
        fill(data, step, known=minutes, stop=D(850), **win),
        fill(data, step, known=minutes, stop=D(850), entered=DAY + 2 * day),
    ]
    found = account(fills, {PAIR: together(data, step)}, D(1000))
    net = sum((t.net_pnl for t in found.trades), D(0))
    judged = verdict(net, 30, [D(0)], lost=found.lost)  # as if there were 30 such trades
    if damage == "none":
        assert (len(found.trades), found.lost, net < 0, judged) == (2, 0, True, "fail")
    else:
        assert (len(found.trades), found.lost, net > 0) == (1, 1, True)
        assert judged == "inconclusive"


def test_a_lost_database_connection_is_an_error_not_a_missing_minute() -> None:
    class Rows:
        def __init__(self, name: str | None = None) -> None:
            self.name = name

        def __enter__(self) -> Rows:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def execute(self, *_: object) -> None:
            if self.name is None:
                raise RuntimeError("server closed the connection")

        def __iter__(self) -> Any:
            return iter([(DAY, D(1), D(1), D(1), D(1), D(1))])

    class Connection:
        def cursor(self, name: str | None = None) -> Rows:
            return Rows(name)

        def close(self) -> None:
            return None

    minutes = from_database(Connection(), [PAIR], DAY, DAY + timedelta(days=1))
    with pytest.raises(MinutesUnreadableError, match="RuntimeError"):
        minutes.opening(PAIR, DAY)
