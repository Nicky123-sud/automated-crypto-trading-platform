"""S5-03 (#76): hand-built price paths, the costs, and training data kept apart from the test."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from backtest.costs import (
    CostBreakdown,
    FeeTable,
    FillContext,
    NoCost,
    RealisticCosts,
    SlippageParams,
    SpreadTable,
)
from backtest.fills import Candle
from backtest.minutes import Minutes
from made_up import MINUTE, START, D, noise
from ml.labels import Label, Signal, divide, triple_barrier

from tradecore.money import MoneyError, SymbolRules

PAIR = "BTC/USDT"
HOUR = timedelta(hours=1)
RULES = {PAIR: SymbolRules(PAIR, D("0.01"), D("0.001"), D("0.001"), D(5))}
Path4 = tuple[int | str, int | str, int | str, int | str]  # open, high, low, close
QUIET: Path4 = (100, 101, 99, 100)
HOLD = 4


@dataclass(frozen=True)
class Flat:
    """The same charge for every order."""

    each: Decimal
    name: str = "flat"

    def costs(self, fill: FillContext) -> CostBreakdown | None:
        return CostBreakdown.of(self.each, D(0), D(0))


CHEAP = Flat(D("0.1"))


def path(*rows: Path4, start: datetime = START) -> list[Candle]:
    """Hourly candles after a decision at ``start``; the entry fills in the first one."""
    return [
        Candle(start + (i + 1) * HOUR, D(o), D(h), D(low), D(c), D(1))
        for i, (o, h, low, c) in enumerate(rows)
    ]


def signal(**changes: object) -> Signal:
    base = Signal(1, PAIR, START, "market", D(100), D(1), D(90), D(110))
    return replace(base, **changes)  # type: ignore[arg-type]


def label(
    *rows: Path4, costs: Flat = CHEAP, hold: int = HOLD, window: int = 1, **changes: object
) -> Label:
    (found,) = triple_barrier(
        [signal(**changes)],
        {PAIR: path(*rows)},
        RULES,
        costs,
        timeframe=HOUR,
        max_hold=hold,
        entry_window=window,
    )
    return found


# The entry fills at the open of the first candle, at 100. The time limit is the open of the fifth.
UP: Path4 = (100, "110.01", 99, 108)
DOWN: Path4 = (100, 101, 90, 95)


@pytest.mark.parametrize(
    ("rows", "value", "touched", "hour", "net"),
    [
        pytest.param([QUIET, UP, *[QUIET] * 3], 1, "target", 2, "9.8", id="target"),
        pytest.param([QUIET, DOWN, *[QUIET] * 3], -1, "stop", 2, "-10.2", id="stop"),
        pytest.param([DOWN, UP, *[QUIET] * 3], -1, "stop", 1, "-10.2", id="stop at once"),
        pytest.param([QUIET, DOWN, UP, *[QUIET] * 2], -1, "stop", 2, "-10.2", id="stop, then up"),
        pytest.param([QUIET, UP, DOWN, *[QUIET] * 2], 1, "target", 2, "9.8", id="up, then stop"),
        pytest.param(
            [QUIET, (100, 111, 89, 100), *[QUIET] * 3], -1, "stop", 2, "-10.2", id="both in one"
        ),
        pytest.param(
            [QUIET, (85, 86, 80, 85), *[QUIET] * 3], -1, "stop", 2, "-15.2", id="gap below"
        ),
        pytest.param([QUIET] * 4 + [(103, 104, 102, 103)], 0, "time", 5, "2.8", id="time, up"),
        pytest.param([QUIET] * 4 + [(97, 98, 96, 97)], 0, "time", 5, "-3.2", id="time, down"),
        pytest.param([QUIET] * 4 + [UP], 0, "time", 5, "-0.2", id="target after the limit"),
        pytest.param([UP, *[QUIET] * 4], 0, "time", 5, "-0.2", id="target in the entry candle"),
        pytest.param(
            [QUIET, (100, 110, 99, 105), *[QUIET] * 3], 0, "time", 5, "-0.2", id="only touched"
        ),
        # As backtest.fills has it: the stop wins any candle it is in, also the last one.
        pytest.param([QUIET] * 4 + [DOWN], -1, "stop", 5, "-10.2", id="stop in the last candle"),
    ],
)
def test_each_way_a_trade_can_end(
    rows: Sequence[Path4], value: int, touched: str, hour: int, net: str
) -> None:
    found = label(*rows)
    assert (found.value, found.touched, found.net) == (value, touched, D(net))
    assert found.touched_at == START + hour * HOUR
    assert found.known_from == START + 6 * HOUR  # the end of the time limit's candle
    assert found.reason is None


def test_a_target_that_does_not_pay_its_costs_is_not_a_win() -> None:
    rows = [QUIET, UP, *[QUIET] * 3]
    exactly = label(*rows, costs=Flat(D(5)))
    assert (exactly.value, exactly.touched, exactly.net) == (0, "target", D(0))
    assert label(*rows, costs=Flat(D("4.99"))).value == 1


def test_the_stop_is_the_signals_own() -> None:
    rows = [QUIET, (100, 101, 95, 100), UP, *[QUIET] * 2]
    assert label(*rows).value == 1
    assert label(*rows, stop=D(95)).value == -1


def test_a_later_entry_moves_the_whole_window() -> None:
    rows: list[Path4] = [QUIET, (99, 100, "97.99", 99), QUIET, QUIET, QUIET, (99, 99, 98, 98)]
    found = label(*rows, window=2, entry_type="limit", entry_price=D(98))
    assert (found.value, found.touched, found.touched_at) == (0, "time", START + 6 * HOUR)
    assert found.known_from == START + 7 * HOUR


# No label ------------------------------------------------------------------------------------


@pytest.mark.parametrize("present", range(1, 5))
def test_a_window_that_is_not_complete_gives_no_label(present: int) -> None:
    """Also when the target or the stop was already touched."""
    for touch in (UP, DOWN, QUIET):
        found = label(*[QUIET, touch, QUIET, QUIET][:present])
        assert (found.value, found.reason) == (None, "the window is not complete")
        assert found.known_from is None


def test_a_missing_candle_gives_no_label_unless_the_trade_was_over() -> None:
    def without(hour: int, *rows: Path4) -> Label:
        kept = [c for c in path(*rows) if c.open_time != START + hour * HOUR]
        return triple_barrier(
            [signal()], {PAIR: kept}, RULES, CHEAP, timeframe=HOUR, max_hold=HOLD
        )[0]

    for hour in range(1, 6):
        found = without(hour, *[QUIET] * 6)
        assert found.value is None
        assert found.reason
    assert without(3, QUIET, UP, *[QUIET] * 4).value == 1
    assert without(2, QUIET, UP, *[QUIET] * 4).value is None


def test_an_entry_that_never_filled_or_is_too_small_gives_no_label() -> None:
    never = label(*[QUIET] * 6, entry_type="limit", entry_price=D(95))
    assert (never.value, never.reason) == (None, "entry not filled")
    small = label(*[QUIET] * 6, quantity=D("0.001"))
    assert small.value is None
    assert "minimum" in str(small.reason)


def test_an_unknown_pair_gives_no_label() -> None:
    for candles, rules in (({}, RULES), ({PAIR: []}, RULES), ({PAIR: path(*[QUIET] * 6)}, {})):
        (found,) = triple_barrier(
            [signal()],
            candles,
            rules,
            CHEAP,
            timeframe=HOUR,
            max_hold=HOLD,
        )
        assert (found.value, found.reason) == (None, "no candles or rules for the pair")


def test_the_real_cost_model_is_used_and_missing_inputs_give_no_label() -> None:
    costs = RealisticCosts(
        FeeTable("binance_spot_v1", D("0.001"), D("0.002"), "made up", "", ""),
        SpreadTable({PAIR: {0: D("0.0005")}}),
        SlippageParams(D(1), D(1), "made-up"),
    )
    one_minute = [
        Candle(START - HOUR + i * MINUTE, D(100), D(101), D(99), D(100), D(1000))
        for i in range(9 * 60)
    ]

    def run(minutes: list[Candle], second: Path4 = QUIET) -> Label:
        return triple_barrier(
            [signal()],
            {PAIR: path(QUIET, second, *[QUIET] * 4)},
            RULES,
            costs,
            timeframe=HOUR,
            max_hold=HOLD,
            minutes=Minutes.of({PAIR: minutes}),
        )[0]

    # Two orders of 1 at 100: 0.2 fee, 0.05 half spread and 2 * 1/1000 slippage each.
    assert run(one_minute).net == D("-0.504")
    at_entry = [c for c in one_minute if c.open_time != START + HOUR]
    at_exit = [c for c in one_minute if c.open_time != START + 5 * HOUR]
    assert run(at_entry).reason == "cost inputs missing at entry"
    assert run(at_exit).reason == "cost inputs missing at exit"
    assert run(at_exit).value is None

    # The same when the target or the stop was touched: never a "time" instead, and no zero.
    touch = START + 2 * HOUR + 30 * MINUTE
    others = [c for c in one_minute if c.open_time != touch]
    for second, high, low, value in ((UP, 111, 99, 1), (DOWN, 101, 89, -1)):
        minute = Candle(touch, D(100), D(high), D(low), D(100), D(1000))
        assert run([*others, minute], second).value == value
        no_volume = [*others, replace(minute, volume=None)]
        for missing in (others, no_volume):
            found = run(missing, second)
            assert (found.value, found.touched, found.net) == (None, None, None)
            assert found.reason == "cost inputs missing at exit"


def test_what_is_refused() -> None:
    def run(costs: Flat | NoCost = CHEAP, hold: int = HOLD) -> list[Label]:
        return triple_barrier([], {}, {}, costs, timeframe=HOUR, max_hold=hold)

    assert run() == []
    with pytest.raises(ValueError, match="without costs"):
        run(NoCost())
    with pytest.raises(ValueError, match="at least two"):
        run(hold=1)
    with pytest.raises(ValueError, match="time zone"):
        signal(decided_at=datetime(2024, 1, 1))  # noqa: DTZ001 - refused
    for wrong in ({"stop": D(100)}, {"target": D(100)}, {"stop": D(0)}):
        with pytest.raises(MoneyError, match="below the entry"):
            signal(**wrong)


# Against a second, plain version of the rules, on many made-up markets --------------------------


def walk(seed: int, hours: int) -> list[Candle]:
    price, out = 100, []
    for i in range(hours):
        close = price + noise(seed * 1_000 + i, 13) - 6
        high = max(price, close) + noise(seed * 1_000 + i + 400, 4)
        low = min(price, close) - noise(seed * 1_000 + i + 800, 4)
        out.append(Candle(START + (i + 1) * HOUR, D(price), D(high), D(low), D(close), D(1)))
        price = max(60, close + noise(seed * 1_000 + i + 600, 5) - 2)
    return out


def plainly(rows: list[Candle], stop: int, target: int, hold: int) -> tuple[int, str]:
    entry = rows[0].open
    for i, candle in enumerate(rows[: hold + 1]):
        if candle.low <= stop:
            return -1, "stop"
        if i == hold:
            break
        if i > 0 and candle.high > target:
            return (1 if target - entry > D("0.2") else 0), "target"
    return 0, "time"


def test_many_made_up_markets_agree_with_the_rules_written_a_second_time() -> None:
    seen: set[tuple[int, str]] = set()
    for seed in range(400):
        rows = walk(seed, 12)
        stop, target, hold = 90 - noise(seed, 5), 107 + noise(seed + 1, 6), 3 + noise(seed + 2, 6)
        (found,) = triple_barrier(
            [signal(stop=D(stop), target=D(target))],
            {PAIR: rows},
            RULES,
            CHEAP,
            timeframe=HOUR,
            max_hold=hold,
        )
        expected = plainly(rows, stop, target, hold)
        assert (found.value, found.touched) == expected, seed
        seen.add(expected)
        # what comes after the window changes nothing
        assert found.known_from is not None
        known = [c for c in rows if c.open_time < found.known_from]
        assert triple_barrier(
            [signal(stop=D(stop), target=D(target))],
            {PAIR: known},
            RULES,
            CHEAP,
            timeframe=HOUR,
            max_hold=hold,
        ) == [found]
    assert seen == {(1, "target"), (-1, "stop"), (0, "time")}


# Training and test data -------------------------------------------------------------------------


def made(decided: int, hours: int) -> Label:
    """A label decided at an hour and known ``hours`` later."""
    at = START + decided * HOUR
    return Label(decided, at, 0, known_from=at + hours * HOUR)


def test_the_purge_leaves_no_overlap_and_the_embargo_holds() -> None:
    for seed in range(200):
        labels = [made(i, 1 + noise(seed * 100 + i, 9)) for i in range(60)]
        start, end = START + 20 * HOUR, START + 30 * HOUR
        embargo = noise(seed, 6) * HOUR
        training, test = divide(labels, start, end, embargo=embargo)
        assert [t.signal_id for t in test] == list(range(20, 30))
        ends = max(t.known_from for t in test if t.known_from)
        for t in training:
            assert t.known_from is not None
            before, after = t.known_from <= start, t.decided_at >= max(ends, end) + embargo
            assert before or after
        # and nothing was thrown away without need
        left_out = {label.signal_id for label in labels} - {t.signal_id for t in [*training, *test]}
        for label_ in labels:
            if label_.signal_id in left_out:
                assert label_.known_from is not None
                assert label_.known_from > start
                assert label_.decided_at < max(ends, end) + embargo


def test_the_edges_of_the_purge_and_the_embargo() -> None:
    labels = [made(17, 3), made(18, 3), made(20, 1), made(29, 5), made(34, 1), made(36, 1)]
    training, test = divide(labels, START + 20 * HOUR, START + 30 * HOUR, embargo=2 * HOUR)
    # 18 is known at 21, inside the test. 29 is known at 34, so with the embargo 36 is the first.
    assert [t.signal_id for t in training] == [17, 36]
    assert [t.signal_id for t in test] == [20, 29]


def test_a_signal_without_a_label_is_in_neither_part() -> None:
    nothing = Label(5, START + 5 * HOUR, None, "entry not filled")
    training, test = divide([nothing], START, START + 9 * HOUR, embargo=timedelta(0))
    assert training == test == []
    assert divide([nothing], START + 6 * HOUR, START + 9 * HOUR, embargo=HOUR) == ([], [])


@pytest.mark.parametrize(("hours", "embargo"), [(0, HOUR), (5, -HOUR)])
def test_a_window_that_makes_no_sense_is_refused(hours: int, embargo: timedelta) -> None:
    with pytest.raises(ValueError, match="test window"):
        divide([], START, START + hours * HOUR, embargo=embargo)
