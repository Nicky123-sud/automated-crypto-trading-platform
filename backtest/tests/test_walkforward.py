"""Walk-forward (S3-05): windows, no leakage, the look-ahead check, the peeking dummy, reports.

Every candle and source here is synthetic (Decimal, no float); nothing comes from a real run (A32).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise

import pytest
from backtest import verdict, walkforward
from backtest.costs import CostBreakdown, FillContext, NoCost
from backtest.fills import Candle
from backtest.intents import Intent
from backtest.report import NoCostError
from backtest.walkforward import Grid, LeakageError, Params, Setup, Window

from tradecore.money import SymbolRules

D = Decimal
PAIR = "BTC/USDT"
T0 = datetime(2026, 1, 1, tzinfo=UTC)
TF = timedelta(hours=1)
RULES = {PAIR: SymbolRules(PAIR, D("0.01"), D("0.001"), D("0.001"), D("5"))}
QUANTITY = D("0.1")


@dataclass(frozen=True)
class FlatCosts:
    """A test cost model: a flat fee on the notional, doubled at 2x."""

    rate: Decimal
    multiplier: int

    @property
    def name(self) -> str:
        return f"flat-{self.rate}-x{self.multiplier}"

    def costs(self, fill: FillContext) -> CostBreakdown | None:
        fee = fill.price * fill.quantity * self.rate * self.multiplier
        return CostBreakdown.of(fee, D(0), D(0))


COSTS = {1: FlatCosts(D("0.001"), 1), 2: FlatCosts(D("0.001"), 2)}


def setup(**changes: object) -> Setup:
    values: dict[str, object] = {
        "rules": RULES,
        "costs": COSTS,
        "timeframe": TF,
        "start_balance": D(1000),
        "warmup": 5 * TF,
        "seed": 11,
        "resamples": 200,
    }
    values.update(changes)
    return Setup(**values)  # type: ignore[arg-type]


def market(closes: Sequence[Decimal]) -> dict[str, list[Candle]]:
    out = []
    previous = closes[0]
    for i, close in enumerate(closes):
        high, low = max(previous, close) + 1, min(previous, close) - 1
        out.append(Candle(T0 + i * TF, previous, high, low, close, D(100)))
        previous = close
    return {PAIR: out}


@dataclass(frozen=True)
class CostsWithAGap(FlatCosts):
    """No cost inputs for fills in ``[gap, until)``: such an order is ``no_data``."""

    gap: datetime = T0
    until: datetime = T0

    def costs(self, fill: FillContext) -> CostBreakdown | None:
        return None if self.gap <= fill.at < self.until else super().costs(fill)


RISING = market([D(1000 + 5 * i) for i in range(150)])
PERIODS = walkforward.windows(T0 + 5 * TF, T0 + 150 * TF, count=5, is_len=40 * TF, oos_len=20 * TF)


def intent(number: int, entry: Candle, exit_: Candle) -> Intent:
    return Intent(
        id=number,
        pair=PAIR,
        entry_time=entry.open_time,
        entry_type="market",
        entry_price=entry.close,
        quantity=QUANTITY,
        stop=entry.close / 2,
        exit_time=exit_.open_time,
        exit_type="market",
        exit_price=exit_.close,
        exit_reason="exit_signal",
    )


def momentum(
    candles: Mapping[str, Sequence[Candle]], params: Params, start: datetime, end: datetime
) -> list[Intent]:
    """Causal: at candle t, enter if its close is above the close ``lookback`` candles earlier;
    exit ``hold`` candles later, or on the last candle handed."""
    series = candles[PAIR]
    lookback, hold = int(params["lookback"]), int(params["hold"])
    out: list[Intent] = []
    t = lookback
    while t < len(series) - 1:
        if series[t].open_time >= start and series[t].close > series[t - lookback].close:
            u = min(t + hold, len(series) - 1)
            out.append(intent(len(out), series[t], series[u]))
            t = u
        else:
            t += 1
    return out


def peeker(
    candles: Mapping[str, Sequence[Candle]], params: Params, start: datetime, end: datetime
) -> list[Intent]:
    """The future-peeking dummy: enters at candle t whenever the close ``h`` candles **later**
    is higher, and exits then. It would be a perfect strategy if the future were known."""
    series = candles[PAIR]
    h = int(params["h"])
    return [
        intent(t, series[t], series[t + h])
        for t in range(len(series) - h)
        if series[t].open_time >= start and series[t + h].close > series[t].close
    ]


def never(
    candles: Mapping[str, Sequence[Candle]], params: Params, start: datetime, end: datetime
) -> list[Intent]:
    return []


@dataclass
class Recorder:
    """Wraps a source and records, for every call, its period and the last candle it was given."""

    inner: walkforward.Source
    calls: list[tuple[datetime, datetime, datetime]] = field(default_factory=list)

    def __call__(
        self,
        candles: Mapping[str, Sequence[Candle]],
        params: Params,
        start: datetime,
        end: datetime,
    ) -> Sequence[Intent]:
        last = max(c.open_time for series in candles.values() for c in series)
        self.calls.append((start, end, last))
        return self.inner(candles, params, start, end)


MOMENTUM_GRID = Grid.of({"lookback": [1, 2, 3], "hold": [2, 3]})


# Windows -----------------------------------------------------------------------------------------


def test_windows_roll_by_one_out_of_sample_length_without_overlap() -> None:
    assert len(PERIODS) == 5
    for w in PERIODS:
        assert w.is_end - w.is_start == 40 * TF
        assert w.oos_start == w.is_end  # out of sample starts where in sample ends
        assert w.oos_end - w.oos_start == 20 * TF
    for a, b in pairwise(PERIODS):
        assert b.oos_start == a.oos_end  # contiguous, never overlapping
        assert b.is_start == a.is_start + 20 * TF


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"count": 4}, "at least 5 windows"),
        ({"is_len": timedelta(0)}, "positive"),
        ({"oos_len": -TF}, "positive"),
        ({"count": 50}, "do not fit"),
    ],
)
def test_windows_refuse_what_g2_cannot_use(kwargs: dict[str, object], message: str) -> None:
    values: dict[str, object] = {"count": 5, "is_len": 40 * TF, "oos_len": 20 * TF}
    values.update(kwargs)
    with pytest.raises(ValueError, match=message):
        walkforward.windows(T0, T0 + 150 * TF, **values)  # type: ignore[arg-type]


def test_windows_refuse_naive_times() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        walkforward.windows(
            datetime(2026, 1, 1),  # noqa: DTZ001 - the naive time is the point of the test
            T0 + 150 * TF,
            count=5,
            is_len=TF,
            oos_len=TF,
        )


def test_run_refuses_too_few_or_overlapping_windows() -> None:
    with pytest.raises(ValueError, match="at least 5"):
        walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS[:4], setup())
    overlapping = (*PERIODS[:4], Window(4, PERIODS[3].is_start, PERIODS[3].is_end, *_oos(3)))
    with pytest.raises(ValueError, match="out-of-sample periods overlap"):
        walkforward.run(momentum, MOMENTUM_GRID, RISING, overlapping, setup())
    w = PERIODS[4]
    inside = (*PERIODS[:4], Window(4, w.is_start, w.oos_start + TF, w.oos_start, w.oos_end))
    with pytest.raises(ValueError, match="in-sample and out-of-sample overlap"):
        walkforward.run(momentum, MOMENTUM_GRID, RISING, inside, setup())


def _oos(index: int) -> tuple[datetime, datetime]:
    return PERIODS[index].oos_start, PERIODS[index].oos_end


# The grid and the setup -------------------------------------------------------------------------


def test_grid_variants_are_every_combination_in_a_fixed_order() -> None:
    variants = MOMENTUM_GRID.variants()
    assert len(variants) == 6
    assert variants[0] == {"lookback": 1, "hold": 2}
    assert variants[-1] == {"lookback": 3, "hold": 3}
    assert MOMENTUM_GRID.step_of("lookback", 3) == 2


@pytest.mark.parametrize(
    ("params", "error", "message"),
    [
        ({}, ValueError, "at least one"),
        ({"a": [1], "b": [1], "c": [1], "d": [1]}, ValueError, "at most 3"),
        ({"a": []}, ValueError, "no values"),
        ({"a": [2, 1]}, ValueError, "strictly increasing"),
        ({"a": [1, 1]}, ValueError, "strictly increasing"),
        ({"a": [0.5]}, TypeError, "no float"),
        ({"a": [True]}, TypeError, "no float"),
    ],
)
def test_grid_refuses_what_the_ticket_forbids(
    params: dict[str, list[object]], error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message):
        Grid.of(params)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "error", "message"),
    [
        ({"costs": {1: COSTS[1]}}, ValueError, "1x and the 2x"),
        ({"costs": {1: NoCost(), 2: COSTS[2]}}, NoCostError, "NoCost"),
        ({"start_balance": D(0)}, ValueError, "positive"),
        ({"warmup": -TF}, ValueError, "warmup"),
        ({"timeframe": timedelta(0)}, ValueError, "timeframe"),
        ({"lookahead_cuts": 0}, ValueError, "look-ahead cut"),
    ],
)
def test_setup_refuses_bad_values(
    changes: dict[str, object], error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message):
        setup(**changes)


# No leakage --------------------------------------------------------------------------------------


def test_a_source_is_never_handed_a_candle_at_or_after_its_period_end() -> None:
    recorder = Recorder(momentum)
    walkforward.run(recorder, MOMENTUM_GRID, RISING, PERIODS, setup())
    assert recorder.calls
    for start, end, last in recorder.calls:
        assert last < end
        assert last >= start - 5 * TF
    for w in PERIODS:
        in_sample = [
            last for start, end, last in recorder.calls if (start, end) == (w.is_start, w.is_end)
        ]
        # Six variants per window; none of those calls saw an out-of-sample candle.
        assert len(in_sample) == 6
        assert all(last < w.oos_start for last in in_sample)


def test_an_intent_at_or_after_the_period_end_is_refused() -> None:
    def late(
        candles: Mapping[str, Sequence[Candle]], params: Params, start: datetime, end: datetime
    ) -> list[Intent]:
        last = candles[PAIR][-1]
        beyond = Candle(end, last.close, last.high, last.low, last.close, D(100))
        return [intent(0, last, beyond)]

    with pytest.raises(LeakageError, match="at or after the period's end"):
        walkforward.run(late, Grid.of({"x": [1]}), RISING, PERIODS, setup())


def test_entries_during_the_warmup_are_dropped() -> None:
    def early(
        candles: Mapping[str, Sequence[Candle]], params: Params, start: datetime, end: datetime
    ) -> list[Intent]:
        series = candles[PAIR]
        return [intent(0, series[0], series[1]), intent(1, series[6], series[8])]

    w = PERIODS[0]
    kept = walkforward._intents(early, RISING, {}, w.oos_start, w.oos_end, 5 * TF)
    assert [i.id for i in kept] == [1]


# The look-ahead check and the future-peeking dummy -----------------------------------------------


def test_the_future_peeking_dummy_scores_badly_out_of_sample() -> None:
    result = walkforward.run(peeker, Grid.of({"h": [4]}), RISING, PERIODS, setup())
    # It would look perfect: every raw out-of-sample window made money ...
    assert all(r.levels[1].change > 0 for r in result.windows)
    # ... but every window is caught looking ahead, so every one is void.
    assert all(r.lookahead for r in result.windows)
    for level in (1, 2):
        assert result.combined[level].profitable_windows == 0
        assert result.combined[level].drawdowns is None
        assert result.combined[level].deflated is None
    g2 = verdict.g2(result)
    assert g2["verdict"] == "fail"
    assert any("looked ahead in 5 out-of-sample window(s)" in r for r in g2["reasons"])


def test_a_causal_strategy_is_not_flagged_by_the_lookahead_check() -> None:
    result = walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS, setup(lookahead_cuts=4))
    assert not any(r.lookahead for r in result.windows)


def test_a_source_that_fails_on_a_shortened_period_is_flagged() -> None:
    calls: list[datetime] = []

    def fragile(
        candles: Mapping[str, Sequence[Candle]], params: Params, start: datetime, end: datetime
    ) -> list[Intent]:
        calls.append(end)
        series = candles[PAIR]
        if end in {w.oos_end for w in PERIODS} or end in {w.is_end for w in PERIODS}:
            return momentum(candles, {"lookback": 1, "hold": 2}, start, end)
        # On a shortened period it claims an exit at the period's end: impossible without peeking.
        beyond = Candle(end, series[-1].close, series[-1].high, series[-1].low, series[-1].close)
        return [intent(0, series[-1], beyond)]

    result = walkforward.run(fragile, Grid.of({"x": [1]}), RISING, PERIODS, setup())
    assert all(r.lookahead for r in result.windows)


# The whole run -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("gap", "window"),
    [
        ((PERIODS[0].is_start, PERIODS[1].is_start), 0),  # seen by the choice of variant only
        ((PERIODS[4].oos_start, PERIODS[4].oos_end), 4),  # out of sample only
    ],
)
def test_orders_that_could_not_be_charged_fail_g2(
    gap: tuple[datetime, datetime], window: int
) -> None:
    costs = {m: CostsWithAGap(D("0.001"), m, *gap) for m in (1, 2)}
    result = walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS, setup(costs=costs))
    assert [r.window.index for r in result.windows if r.lost] == [window]
    decision = verdict.g2(result)
    assert decision["verdict"] == "fail"
    assert [k for k, met in decision["criteria"]["x1"].items() if not met] == [
        "every_order_charged"
    ]
    built = walkforward.report(result, decision)
    assert built["windows"][window]["orders_not_charged"] == result.windows[window].lost > 0


def test_a_steady_causal_edge_passes_g2() -> None:
    result = walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS, setup())
    assert result.trials == 30  # every variant of every window, counted automatically
    assert len(result.trial_sharpes) == 30
    assert result.jumps == ()
    for level in (1, 2):
        combined = result.combined[level]
        assert combined.profitable_windows == 5
        assert combined.deflated is not None
        assert combined.deflated.trials == 30
        assert combined.drawdowns is not None
        assert combined.drawdowns.value == 0  # every trade won
    g2 = verdict.g2(result)
    assert g2["verdict"] == "pass", g2["reasons"]
    assert g2["reasons"] == []


def test_a_falling_market_fails_g2_and_says_why() -> None:
    falling = market([D(2000 - 5 * i) for i in range(150)])
    result = walkforward.run(momentum, MOMENTUM_GRID, falling, PERIODS, setup())
    g2 = verdict.g2(result)
    assert g2["verdict"] == "fail"
    assert g2["criteria"]["x1"]["profitable_windows"] is False


def test_a_strategy_that_never_trades_fails_g2() -> None:
    result = walkforward.run(never, Grid.of({"x": [1, 2]}), RISING, PERIODS, setup())
    assert result.trials == 10
    g2 = verdict.g2(result)
    assert g2["verdict"] == "fail"
    assert any("no out-of-sample trade" in r for r in g2["reasons"])


def test_doubled_costs_alone_can_fail_g2() -> None:
    # A one-candle hold of 0.1 BTC gains 0.3 when the price rises 3 a candle: more than a 1x round
    # trip (0.1% a side, about 0.2), less than a 2x one (about 0.4).
    slow = market([D(1000 + 3 * i) for i in range(150)])
    result = walkforward.run(
        momentum, Grid.of({"lookback": [1], "hold": [1]}), slow, PERIODS, setup()
    )
    g2 = verdict.g2(result)
    assert g2["criteria"]["x1"]["profitable_windows"] is True
    assert g2["criteria"]["x2"]["profitable_windows"] is False
    assert g2["verdict"] == "fail"


def test_stability_flags_a_jump_of_more_than_one_grid_step() -> None:
    grid = Grid.of({"lookback": [1, 2, 3, 4]})

    def at(index: int, lookback: int) -> walkforward.WindowResult:
        return walkforward.WindowResult(
            PERIODS[index], {"lookback": lookback}, D(0), 4, {}, False, 0
        )

    results = [at(0, 1), at(1, 2), at(2, 4), at(3, 4), at(4, 1)]
    jumps = walkforward._jumps(grid, results)
    assert jumps == (
        walkforward.Jump(window=2, param="lookback", steps=2),
        walkforward.Jump(window=4, param="lookback", steps=3),
    )


def test_the_same_inputs_give_the_same_report_bytes() -> None:
    first = walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS, setup())
    second = walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS, setup())
    one = walkforward.to_json(walkforward.report(first, verdict.g2(first)))
    two = walkforward.to_json(walkforward.report(second, verdict.g2(second)))
    assert one == two


def test_the_report_is_private_and_the_summary_is_redacted() -> None:
    result = walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS, setup())
    g2 = verdict.g2(result)
    full = walkforward.report(result, g2)
    assert full["report_version"] == "s3-05/v5"
    assert full["start_balance"]["label"].startswith("simulated")
    assert full["trials"] == 30
    assert [w["params"] for w in full["windows"]] == [{"lookback": "1", "hold": "3"}] * 5
    assert full["combined"]["x2"]["monte_carlo"]["seed"] == 11
    assert full["combined"]["x1"]["deflated_sharpe"]["trials"] == 30
    assert full["verdict"]["verdict"] == "pass"
    redacted = walkforward.summary(g2)
    assert redacted == {"verdict": "pass", "reasons": []}
    text = walkforward.to_json(redacted).decode()
    assert "lookback" not in text and "hold" not in text and "1000" not in text


def test_the_report_shows_what_could_not_be_computed() -> None:
    result = walkforward.run(never, Grid.of({"x": [1]}), RISING, PERIODS, setup())
    full = walkforward.report(result, verdict.g2(result))
    assert full["combined"]["x1"]["deflated_sharpe"] is None
    assert full["combined"]["x2"]["monte_carlo"] is None
    assert full["verdict"]["verdict"] == "fail"


# Each pair by itself (ADR-013) and the edge before costs (S4-28) ----------------------------------

OTHER = "ETH/USDT"


def test_each_pair_is_seen_alone_and_together_they_are_the_whole() -> None:
    falling = market([D(2000 - 5 * i) for i in range(150)])[PAIR]
    both = {PAIR: RISING[PAIR], OTHER: falling}

    def hold(
        candles: Mapping[str, Sequence[Candle]], params: Params, start: datetime, end: datetime
    ) -> list[Intent]:
        """Always in the market, whatever the price does."""
        out: list[Intent] = []
        for pair, series in candles.items():
            inside = [c for c in series if c.open_time >= start]
            for i in range(0, len(inside) - 1, 10):
                last = inside[min(i + 9, len(inside) - 1)]
                out.append(replace(intent(len(out), inside[i], last), pair=pair))
        return out

    rules = {pair: replace(RULES[PAIR], symbol=pair) for pair in both}
    whole = walkforward.run(hold, Grid.of({"x": [1, 2]}), both, PERIODS, setup(rules=rules))
    assert set(whole.by_pair) == {PAIR, OTHER}
    up, down = whole.by_pair[PAIR], whole.by_pair[OTHER]
    for i, seen in enumerate(whole.windows):
        for m in (1, 2):
            parts = [part.windows[i].levels[m] for part in (up, down)]
            assert parts[0].change + parts[1].change == seen.levels[m].change
            assert sorted(parts[0].pnls + parts[1].pnls) == sorted(seen.levels[m].pnls)
            assert {t.pair for t in parts[0].trades} == {PAIR}
            assert parts[0].still_open + parts[1].still_open == seen.levels[m].still_open
        assert seen.params == up.windows[i].params == down.windows[i].params
    found = verdict.g2_by_pair(whole, verdict.g2(whole))
    assert found[OTHER]["criteria"]["x1"]["profitable_windows"] is False
    assert found[PAIR]["criteria"]["x1"]["profitable_windows"] is True
    built = walkforward.report(whole, verdict.g2(whole), found)
    assert built["by_pair"][OTHER]["verdict"]["own_verdict"] == "fail"
    assert built["by_pair"][PAIR]["changes"]["x1"] == [
        format(w.levels[1].change, "f") for w in up.windows
    ]


def test_with_one_pair_the_pair_is_the_whole_run() -> None:
    whole = walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS, setup())
    alone = whole.by_pair[PAIR]
    assert alone.combined == whole.combined and alone.trial_sharpes == whole.trial_sharpes
    assert [replace(w, by_pair={}) for w in whole.windows] == list(alone.windows)


def test_a_trade_still_open_at_the_end_is_counted_and_not_in_the_average() -> None:
    def to_the_end(
        candles: Mapping[str, Sequence[Candle]], params: Params, start: datetime, end: datetime
    ) -> list[Intent]:
        inside = [c for c in candles[PAIR] if c.open_time >= start]
        # The exit on the last candle would fill on the next one, which the period does not have.
        return [intent(0, inside[0], inside[3]), intent(1, inside[5], inside[-1])]

    whole = walkforward.run(to_the_end, Grid.of({"x": [1]}), RISING, PERIODS, setup())
    built = walkforward.report(whole, verdict.g2(whole))
    for window in built["windows"]:
        assert window["costs"]["x1"]["open_at_end"] == 1
        assert len(window["costs"]["x1"]["trades"]) == 1
    assert built["edge_before_costs"]["trades"] == len(PERIODS)


def test_the_edge_is_the_plain_average_before_every_cost() -> None:
    whole = walkforward.run(momentum, MOMENTUM_GRID, RISING, PERIODS, setup())
    trades = [t for w in whole.windows for t in w.levels[1].trades]
    assert len(trades) == sum(len(w.levels[1].pnls) for w in whole.windows)
    for t in trades:
        assert t.net_pnl < t.bought * t.before_costs  # the costs are taken from the second only
    edge = walkforward.edge_before_costs(whole)
    assert edge == sum((t.before_costs for t in trades), D(0)) / len(trades)
    dearer = walkforward.run(
        momentum,
        MOMENTUM_GRID,
        RISING,
        PERIODS,
        setup(costs={m: FlatCosts(D("0.0011"), m) for m in (1, 2)}),
    )
    assert walkforward.edge_before_costs(dearer) == edge
    nothing = walkforward.run(never, Grid.of({"x": [1, 2]}), RISING, PERIODS, setup())
    assert walkforward.edge_before_costs(nothing) is None
    built = walkforward.report(nothing, verdict.g2(nothing))
    assert built["edge_before_costs"] == {"average": None, "trades": 0}
