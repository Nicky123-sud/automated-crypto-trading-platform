"""TD-71 (#451): the backtest pauses for the day exactly when the risk engine would.

Every price is made up. The answers are compared with ``riskengine.pipeline`` itself, not with a
second copy of the rule.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from backtest import daily_pause
from backtest.costs import CostBreakdown, FillContext
from backtest.fills import Candle, Fill, simulate
from backtest.intents import Intent
from backtest.report import account
from riskengine import pipeline
from riskengine.daily_loss import DAILY_LOSS_LIMIT, Daily, StartOfDay

from tradecore.dayloss import midnight, trading_day
from tradecore.money import SymbolRules

D = Decimal
PAIR, OTHER = "BTC/USDT", "ETH/USDT"
HOUR = timedelta(hours=1)
T0 = datetime(2026, 1, 1, tzinfo=UTC)
BALANCE = D(10000)
RULES = {p: SymbolRules(p, D("0.01"), D("0.001"), D("0.001"), D(5)) for p in (PAIR, OTHER)}


def at(hour: int) -> datetime:
    return T0 + hour * HOUR


def market(changes: dict[int, str | int], hours: int = 60) -> list[Candle]:
    """Hourly candles that open and close at one price, which changes at the hours named."""
    out, price = [], D(100)
    for hour in range(hours):
        price = D(changes.get(hour, price))
        out.append(Candle(at(hour), price, price, price, price, D(1)))
    return out


def asked(number: int, hour: int, leave: int, pair: str = PAIR, quantity: str = "10") -> Intent:
    """An entry asked for at ``hour``: bought an hour later, sold an hour after ``leave``."""
    return Intent(
        number, pair, at(hour), "market", D(100), D(quantity), D(1), at(leave), "market", D(1), "x"
    )


class Fee:
    def __init__(self, each: str = "0") -> None:
        self.each, self.name = D(each), "fee"

    def costs(self, fill: FillContext) -> CostBreakdown | None:
        return CostBreakdown.of(self.each, D(0), D(0))


def run(
    intents: list[Intent], candles: dict[str, list[Candle]], fee: str = "0"
) -> tuple[list[str], list[Fill]]:
    fills = simulate(intents, candles, RULES, Fee(fee), timeframe=HOUR)
    after = daily_pause.apply(intents, fills, candles, BALANCE, HOUR)
    return [f.status for f in after], after


def engine_pauses(start: Decimal, equity: Decimal | None, moment: datetime) -> bool:
    """The risk engine's own check, given the same two numbers."""
    day = trading_day(moment)
    daily = Daily(day, StartOfDay(start, midnight(day)), paused=False)
    found = pipeline._daily_check(daily, pipeline.Capital(None, equity), DAILY_LOSS_LIMIT)
    assert found is None or (found.pause is not None and found.reasons == ("daily_loss_limit",))
    return found is not None


# 10 coins bought at 100: each point the price falls costs 0.1% of the day's 10,000.
EDGES = [
    ("80.01", False),  # 1.999%
    ("80", True),  # exactly 2%
    ("79.99", True),
    ("120", False),
]


@pytest.mark.parametrize(("price", "paused"), EDGES)
def test_the_edge_with_an_open_position(price: str, paused: bool) -> None:
    candles = {PAIR: market({5: price}), OTHER: market({})}
    statuses, _ = run([asked(1, 1, 50), asked(2, 6, 8, OTHER)], candles)
    assert statuses == ["filled", "daily_pause" if paused else "filled"]
    equity = BALANCE + (D(price) - 100) * 10
    assert engine_pauses(BALANCE, equity, at(6)) is paused


@pytest.mark.parametrize(("price", "paused"), EDGES)
def test_the_edge_with_a_closed_position(price: str, paused: bool) -> None:
    """The money is lost; that the price comes back later changes nothing."""
    candles = {PAIR: market({3: price, 5: 100})}
    statuses, _ = run([asked(1, 1, 3), asked(2, 6, 8)], candles)
    assert statuses == ["filled", "daily_pause" if paused else "filled"]


def test_midnight_ends_the_pause_and_starts_a_new_count() -> None:
    candles = {PAIR: market({5: 80})}
    # Down 2% from hour 5 with the position open. 23:00 is still that day; 24:00 is the next one.
    others = [asked(n, hour, hour + 1, OTHER) for n, hour in ((2, 6), (3, 23), (4, 24), (5, 30))]
    candles[OTHER] = market({})
    statuses, _ = run([asked(1, 1, 50), *others], candles)
    assert statuses == ["filled", "daily_pause", "daily_pause", "filled", "filled"]
    assert engine_pauses(D(9800), D(9800), at(24)) is False


def test_the_next_day_counts_from_its_own_midnight() -> None:
    """9,900 at midnight: 2% of that is 198, so 9,702 pauses and 9,703 does not."""
    for price, paused in (("70.2", True), ("70.3", False)):
        candles = {PAIR: market({5: 90, 26: price}), OTHER: market({})}
        statuses, _ = run([asked(1, 1, 50), asked(2, 27, 28, OTHER)], candles)
        assert statuses == ["filled", "daily_pause" if paused else "filled"]
        equity = BALANCE + (D(price) - 100) * 10
        assert engine_pauses(D(9900), equity, at(27)) is paused


def test_once_paused_a_recovery_does_not_end_the_day() -> None:
    candles = {PAIR: market({5: 80, 8: 110}), OTHER: market({})}
    first = [asked(1, 1, 50), asked(2, 6, 7, OTHER), asked(3, 10, 11, OTHER)]
    assert run(first, candles)[0] == ["filled", "daily_pause", "daily_pause"]
    # Nobody asked while it was down, so nobody was told to stop: the risk engine measures when
    # it is asked.
    assert run([first[0], first[2]], candles)[0] == ["filled", "filled"]


def test_an_exit_is_never_touched_and_a_refused_entry_counts_nowhere() -> None:
    candles = {PAIR: market({5: 80}), OTHER: market({8: 1})}
    intents = [asked(1, 1, 20), asked(2, 6, 9, OTHER)]
    _, fills = run(intents, candles)
    assert fills[0].exit_price == 80
    refused = fills[1]
    assert (refused.entry_time, refused.exit_time, refused.entry_price) == (None, None, None)
    assert refused.reason == "the 2% daily loss limit was reached"
    result = account(fills, candles, BALANCE)
    assert result.equity[-1] == 9800  # not the 99% that the refused trade would have lost
    assert result.counts == {"daily_pause": 1, "filled": 1}


def test_costs_are_part_of_the_loss() -> None:
    candles = {PAIR: market({5: "80.5"}), OTHER: market({})}
    intents = [asked(1, 1, 50), asked(2, 6, 8, OTHER)]
    assert run(intents, candles, fee="4.9")[0][1] == "filled"
    assert run(intents, candles, fee="5")[0][1] == "daily_pause"
    # Once sold, both orders are paid.
    intents = [asked(1, 1, 5), asked(2, 9, 11, OTHER)]
    assert run(intents, candles, fee="2.49")[0][1] == "filled"
    assert run(intents, candles, fee="2.5")[0][1] == "daily_pause"


def test_the_candle_of_the_entry_gives_away_nothing_about_its_future() -> None:
    """The crash inside the candle at 6:00 comes after the question at 6:00."""
    steady = market({})
    crash = Candle(at(6), D(100), D(100), D(20), D(20), D(1))
    candles = {PAIR: [*steady[:6], crash, *steady[7:]], OTHER: steady}
    stop = Intent(
        1, PAIR, at(1), "market", D(100), D(10), D(50), at(50), "market", D(1), "x"
    )  # the stop at 50 is hit in that candle
    statuses, fills = run([stop, asked(2, 6, 8, OTHER), asked(3, 7, 9, OTHER)], candles)
    assert fills[0].exit_time == at(6)
    assert statuses == ["filled", "filled", "daily_pause"]


def test_between_two_known_prices_the_lower_one_counts() -> None:
    base = market({})
    for close, opened in ((D(80), D(100)), (D(100), D(80))):
        before = Candle(at(5), D(100), D(100), D(80), close, D(1))
        now = Candle(at(6), opened, D(100), D(80), D(100), D(1))
        candles = {PAIR: [*base[:5], before, now, *base[7:]], OTHER: base}
        assert run([asked(1, 1, 50), asked(2, 6, 8, OTHER)], candles)[0][1] == "daily_pause"


def test_a_price_that_is_missing_pauses_like_unknown_equity() -> None:
    whole = market({})
    intents = [asked(1, 1, 50), asked(2, 6, 8, OTHER), asked(3, 27, 28, OTHER)]
    fills = simulate(intents, {PAIR: whole, OTHER: whole}, RULES, Fee(), timeframe=HOUR)
    holes = {PAIR: [c for c in whole if c.open_time != at(6)], OTHER: whole}
    after = daily_pause.apply(intents, fills, holes, BALANCE, HOUR)
    assert [f.status for f in after] == ["filled", "daily_pause", "filled"]
    assert engine_pauses(BALANCE, None, at(6)) is True
    no_midnight = {PAIR: [c for c in whole if c.open_time != at(24)], OTHER: whole}
    after = daily_pause.apply(intents, fills, no_midnight, BALANCE, HOUR)
    assert [f.status for f in after] == ["filled", "filled", "daily_pause"]


def test_an_entry_that_never_filled_cannot_lose_anything() -> None:
    candles = {PAIR: market({5: 1}), OTHER: market({})}
    never = Intent(1, PAIR, at(1), "limit", D(50), D(100), D(1), at(9), "market", D(1), "x")
    assert run([never, asked(2, 6, 8, OTHER)], candles)[0] == ["not_filled", "filled"]


def test_the_order_of_the_list_does_not_matter_and_each_intent_keeps_its_place() -> None:
    candles = {PAIR: market({5: 80}), OTHER: market({})}
    late, early = asked(2, 6, 8, OTHER), asked(1, 1, 50)
    assert run([late, early], candles)[0] == ["daily_pause", "filled"]
    with pytest.raises(ValueError, match="same order"):
        daily_pause.apply([late], [], candles, BALANCE, HOUR)


def test_many_made_up_days_agree_with_the_risk_engine() -> None:
    """Equity rebuilt from nothing at every question, and judged by the risk engine itself."""
    seen: set[bool] = set()
    for seed in range(150):

        def number(i: int, below: int, seed: int = seed) -> int:
            return ((seed * 7919 + i) * 1_103_515_245 + 12_345) % 2_147_483_648 // 1_000 % below

        prices = {p: [100 + number(i + 500 * k, 13) - 6 for i in range(80)] for k, p in RULES_KEYS}
        candles = {
            p: [Candle(at(i), D(v), D(v), D(v), D(v), D(1)) for i, v in enumerate(row)]
            for p, row in prices.items()
        }
        intents = []
        for i in range(24):
            hour = i * 3
            pair = PAIR if i % 2 else OTHER
            leave = hour + 1 + number(i + 900, 5)
            intents.append(asked(i, hour, leave, pair, quantity=str(5 + number(i + 950, 30))))
        fills = simulate(intents, candles, RULES, Fee("1"), timeframe=HOUR)
        result = daily_pause.apply(intents, fills, candles, BALANCE, HOUR)

        kept: list[Fill] = []
        paused_day = None
        for intent, fill, after in zip(intents, fills, result, strict=True):
            moment = intent.entry_time
            start = midnight(trading_day(moment))
            now, opening = (_equity(kept, prices, m) for m in (moment, start))
            if paused_day != trading_day(moment) and engine_pauses(opening, now, moment):
                paused_day = trading_day(moment)
            expected = paused_day == trading_day(moment)
            assert (after.status == "daily_pause") is expected, (seed, intent.id)
            seen.add(expected)
            if not expected:
                kept.append(fill)
    assert seen == {True, False}


RULES_KEYS = list(enumerate(RULES))


def _equity(kept: list[Fill], prices: dict[str, list[int]], moment: datetime) -> Decimal:
    """The balance, and each kept trade as it stood at ``moment``."""
    hour = (moment - T0) // HOUR
    value = BALANCE
    for fill in kept:
        assert fill.entry_time is not None and fill.entry_price is not None
        if fill.entry_time >= moment:
            continue
        if fill.exit_time is not None and fill.exit_time < moment and fill.exit_price is not None:
            value += (fill.exit_price - fill.entry_price) * fill.quantity - 2
        else:
            price = min(prices[fill.pair][hour - 1], prices[fill.pair][hour])
            value += (price - fill.entry_price) * fill.quantity - 1
    return value


def test_the_limit_is_the_approved_one_and_the_same() -> None:
    assert daily_pause.DAILY_LOSS_LIMIT == D("0.02") == DAILY_LOSS_LIMIT
