"""TD-76 (#463): a run passes over exactly the candles Binance never had, and over nothing else.

The times are the real ones of 24 March 2023; every price is made up.
"""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest import daily_pause, halts, run, walkforward_run
from backtest import walkforward as wf
from backtest.candles import GapError, load_candles
from backtest.costs import CostBreakdown, FillContext
from backtest.fills import Candle, Fill, simulate
from backtest.intents import Intent
from backtest.minutes import MINUTE, Minutes
from backtest.report import account
from backtest.store import LocalStore
from backtest_synthetic import BASE, calibration_toml, export, minutes_of, trade

from tradecore.money import SymbolRules

D = Decimal
PAIR = "BTC/USDT"
HOUR = timedelta(hours=1)
HALT = datetime(2023, 3, 24, 13, tzinfo=UTC)  # the hour Binance never traded
START, END = HALT - 84 * HOUR, HALT + 84 * HOUR  # seven days
CLOSED = halts.closed_times([PAIR], "1h", START, END)
RULES = {PAIR: SymbolRules(PAIR, D("0.01"), D("0.001"), D("0.001"), D(5))}


def hours(changes: dict[int, str] | None = None, price: str = "100") -> list[Candle]:
    """Hourly candles without the halted one; ``changes``: a new price from HALT + n hours on."""
    out, now = [], D(price)
    for n in range(-84, 84):
        now = D((changes or {}).get(n, now))
        if n:
            out.append(Candle(HALT + n * HOUR, now, now, now, now, D(60)))
    return out


def asked(hour: int, leave: int, *, stop: str = "50", kind: Any = "market") -> Intent:
    """An entry Freqtrade made at HALT + ``hour`` and left at HALT + ``leave``."""
    enter, out = HALT + hour * HOUR, HALT + leave * HOUR
    return Intent(1, PAIR, enter, kind, D(100), D(1), D(stop), out, "market", D(1), "x")


class Free:
    name = "free"

    def costs(self, fill: FillContext) -> CostBreakdown | None:
        return CostBreakdown.of(D(0), D(0), D(0))


def refill(
    intent: Intent,
    candles: Sequence[Candle],
    closed: halts.Closed = CLOSED,
    window: int = 1,
) -> Fill:
    fills = simulate(
        [intent], {PAIR: candles}, RULES, Free(), timeframe=HOUR, entry_window=window, closed=closed
    )
    return fills[0]


# The list and the loader --------------------------------------------------------------------------


def test_the_list_names_one_halt_and_nothing_else() -> None:
    named = {(e.pair, e.timeframe, e.first, e.last, len(e.times)) for e in halts.NEVER_TRADED}
    assert named == {
        (pair, *what)
        for pair in ("BTC/USDT", "ETH/USDT", "BNB/USDT")
        for what in (
            ("1h", HALT, HALT, 1),
            ("1m", HALT - 20 * MINUTE, HALT + 59 * MINUTE, 80),
        )
    }
    assert all("data-api.binance.vision" in e.source for e in halts.NEVER_TRADED)


class Cursor:
    def __init__(self, rows: dict[str, list[Candle]]) -> None:
        self.rows, self.pair = rows, ""

    def __enter__(self) -> Cursor:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: dict[str, Any]) -> None:
        self.pair = params["pair"]

    def fetchall(self) -> list[tuple[Any, ...]]:
        return [
            (c.open_time, c.open, c.high, c.low, c.close, c.volume) for c in self.rows[self.pair]
        ]


class Database:
    def __init__(self, rows: dict[str, list[Candle]]) -> None:
        self.rows = rows

    def cursor(self) -> Cursor:
        return Cursor(self.rows)


def series(
    step: timedelta, missing: Sequence[datetime], start: datetime = START, end: datetime = END
) -> list[Candle]:
    flat = Candle(start, D(100), D(100), D(100), D(100), D(1))
    every = [start + i * step for i in range((end - start) // step)]
    return [replace(flat, open_time=at) for at in every if at not in missing]


@pytest.mark.parametrize("pair", ["BTC/USDT", "ETH/USDT", "BNB/USDT"])
def test_the_named_hour_passes_and_no_candle_is_added(pair: str) -> None:
    held = series(HOUR, [HALT])
    loaded = load_candles(Database({pair: held}), [pair], "1h", START, END)
    assert loaded == {pair: held}
    assert HALT not in {c.open_time for c in loaded[pair]}


@pytest.mark.parametrize(
    ("timeframe", "step", "missing"),
    [
        ("1h", HOUR, [HALT, HALT + HOUR]),  # one candle more, after it
        ("1h", HOUR, [HALT - HOUR, HALT]),  # and before it
        ("1h", HOUR, [HALT + HOUR]),  # another hour
        ("1h", HOUR, [HALT, HALT + 5 * HOUR]),  # the named hour and another one
        ("5m", 5 * MINUTE, [HALT]),  # the same moment at a size that is not named
        ("15m", 15 * MINUTE, [HALT]),
        ("1m", MINUTE, [HALT + i * MINUTE for i in range(-20, 59)]),  # one minute less
    ],
)
def test_any_other_gap_refuses(timeframe: str, step: timedelta, missing: list[datetime]) -> None:
    rows = {PAIR: series(step, missing)}
    with pytest.raises(GapError):
        load_candles(Database(rows), [PAIR], timeframe, START, END)


def test_a_pair_that_is_not_named_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    others = tuple(e for e in halts.NEVER_TRADED if e.pair != PAIR)
    monkeypatch.setattr("backtest.candles.NEVER_TRADED", others)
    with pytest.raises(GapError):
        load_candles(Database({PAIR: series(HOUR, [HALT])}), [PAIR], "1h", START, END)


# The fills ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("hour", "status"),
    [
        (-3, "filled"),  # bought at -2
        (-2, "filled"),  # bought at -1, the last candle before the halt
        (-1, "never_traded"),  # would be bought in the halted hour
        (0, "never_traded"),  # would be bought straight after it
        (1, "never_traded"),  # the signal came from Freqtrade's flat candle
        (2, "filled"),
    ],
)
def test_no_entry_in_the_hour_straight_after_it_or_from_its_candle(hour: int, status: str) -> None:
    fill = refill(asked(hour, 10), hours())
    assert fill.status == status
    if status == "never_traded":
        assert fill.entry_time is None and fill.exit_time is None


def test_a_waiting_limit_order_does_not_survive_the_hour() -> None:
    limit = asked(-3, 10, kind="limit")  # 100: reached only once the price falls after the halt
    assert refill(limit, hours({1: "90"}), window=8).status == "never_traded"
    assert refill(limit, hours({-1: "90"}), window=8).entry_time == HALT - HOUR


@pytest.mark.parametrize(("reopens", "price"), [("80", "80"), ("95", "95"), ("94.99", "94.99")])
def test_a_stop_passed_in_the_hour_is_charged_the_worse_price(reopens: str, price: str) -> None:
    fill = refill(asked(-5, 10, stop="95"), hours({1: reopens}))
    assert (fill.exit_kind, fill.exit_time) == ("stop", HALT + HOUR)
    assert fill.exit_price == D(price) and D(price) <= 95


def test_a_stop_reached_after_a_higher_reopening_fills_at_the_stop() -> None:
    candles = [
        replace(c, open=D(98), low=D(90)) if c.open_time == HALT + HOUR else c for c in hours()
    ]
    fill = refill(asked(-5, 10, stop="95"), candles)
    assert (fill.exit_time, fill.exit_price) == (HALT + HOUR, D(95))


@pytest.mark.parametrize("leave", [-1, 0])
def test_an_exit_asked_for_around_the_hour_fills_at_the_first_price_after_it(leave: int) -> None:
    fill = refill(asked(-5, leave), hours({1: "90"}))
    assert (fill.exit_time, fill.exit_price) == (HALT + HOUR, D(90))


def test_without_the_list_the_same_hour_is_missing_data() -> None:
    held = asked(-5, 10)
    assert refill(held, hours()).status == "filled"
    assert refill(held, hours(), closed={}).status == "no_data"
    other = {PAIR: frozenset({HALT + 5 * HOUR})}
    assert refill(held, hours(), closed=other).status == "no_data"


# The costs: minutes the exchange never had --------------------------------------------------------


def minute(at: datetime, high: str, low: str, volume: str = "5") -> Candle:
    return Candle(at, D(low), D(high), D(low), D(low), D(volume))


def test_the_minutes_after_the_halt_are_charged_on_what_they_did_themselves() -> None:
    first, last = HALT - 20 * MINUTE, HALT + 59 * MINUTE
    calm = [minute(first - i * MINUTE, "100", "100", "0") for i in range(1, 60)]
    wild = [minute(last + i * MINUTE, "104", "94") for i in range(1, 20)]
    reopened = last + MINUTE
    minutes = Minutes.of({PAIR: [*reversed(calm), *wild]})
    unnamed = minutes.opening(PAIR, reopened)
    assert unnamed is not None and unnamed.atr is None  # refused: missing data

    minutes = Minutes.of({PAIR: [*reversed(calm), *wild]})
    minutes.closed = halts.closed_times([PAIR], "1m", START, END)
    for i in (0, 1, 12):  # never watered down by the 13 flat minutes before the halt
        met = minutes.opening(PAIR, reopened + i * MINUTE)
        assert met is not None and met.atr == D(10)
    # An order that waited in an hour with halted minutes: the first minute that reaches it.
    met = minutes.falls_to(PAIR, HALT - HOUR, HALT + 3 * HOUR, D(95))
    assert met is not None and met.at == reopened


# Equity, the daily pause and the walk-forward -----------------------------------------------------


def test_equity_stands_still_in_the_hour() -> None:
    fill = refill(asked(-5, 10), hours({1: "90"}))
    acc = account([fill], {PAIR: hours({1: "90"})}, D(1000), closed_at=CLOSED, step=HOUR)
    assert len(acc.equity) == 168  # every hour of the seven days counts
    assert acc.equity[83:86] == (D(1000), D(1000), D(990))  # -1, the halted hour, +1
    with pytest.raises(ValueError, match="candle size"):
        account([fill], {PAIR: hours()}, D(1000), closed_at=CLOSED)


def test_the_daily_pause_uses_the_last_price_and_does_not_stop_the_day() -> None:
    held = asked(-5, 20)
    late = [replace(asked(n, 20), id=n + 2) for n in (0, 1, 4)]
    intents = [held, *late]
    for reopens, expected in (("100", "filled"), ("70", "daily_pause")):
        candles = {PAIR: hours({1: reopens})}
        fills = simulate(intents, candles, RULES, Free(), timeframe=HOUR, closed=CLOSED)
        after = daily_pause.apply(intents, fills, candles, D(1000), HOUR, closed=CLOSED)
        assert after[0].status == "filled"
        assert after[-1].status == expected  # 3% down after the halt; 0% at the last price
    blind = daily_pause.apply(intents, fills, {PAIR: hours()}, D(1000), HOUR)
    assert blind[1].status == "daily_pause"  # unnamed: a missing price counts as reached


# Both commands ------------------------------------------------------------------------------------


def wave(pair: str) -> list[Candle]:
    """Hourly candles that trade through any limit at the next candle's high, without the hour."""
    base, out = BASE[pair], []
    for i in range((END - START) // HOUR):
        up = base * (1 + D(i % 24) / 1000)
        out.append(Candle(START + i * HOUR, up, up * D("1.002"), up * D("0.998"), up, D(6000)))
    return [c for c in out if c.open_time != HALT]


def seams(tmp_path: Path, made: list[dict[str, Any]], kept: list[bytes]) -> run.Seams:
    data = {pair: wave(pair) for pair in BASE}
    halted = halts.closed_times(list(BASE), "1m", START, END)

    def minutes(pairs: Sequence[str], start: datetime, end: datetime) -> Minutes:
        every = {
            pair: [c for c in split if c.open_time not in halted[pair]]
            for pair in pairs
            for split in [_minutes(data[pair])]
        }
        return Minutes.of(every)

    def record(store: object, js: bytes, md: bytes, row: object, commit: str) -> tuple[str, str]:
        kept.extend((js, md))
        return "a" * 64, "run-1"

    def backtest(workdir: Path, strategy: str, start: datetime, end: datetime) -> str:
        inside = [t for t in made if start <= _at(t["open_date"]) < end - HOUR]
        last = (end - HOUR).isoformat()  # a position still open is closed on the last candle
        cut = [t if _at(t["close_date"]) < end else t | {"close_date": last} for t in inside]
        return export(strategy, cut)

    (tmp_path / "store").mkdir(exist_ok=True)
    return run.Seams(
        load=lambda pairs, tf, start, end: load_candles(Database(data), pairs, tf, start, end),
        minutes=minutes,
        backtest=backtest,
        record=record,
        store=lambda env: LocalStore(tmp_path / "store"),
        out=io.StringIO(),
    )


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text)


def _minutes(candles: Sequence[Candle]) -> list[Candle]:
    at = "x"
    return list(minutes_of({at: candles}, HOUR).load(at, START, END))


def arguments(tmp_path: Path, *extra: str) -> list[str]:
    (tmp_path / "costs.toml").write_text(calibration_toml())
    (tmp_path / "strategy.py").write_text("class TrendEmaRsi: pass\n")
    return [
        *("--strategy", "TrendEmaRsi", "--strategy-file", str(tmp_path / "strategy.py")),
        *(
            "--from",
            START.isoformat(),
            "--to",
            END.isoformat(),
            "--timeframe",
            "1h",
            "--balance",
            "100000",
        ),
        *("--pairs", PAIR, "--calibration", str(tmp_path / "costs.toml"), *extra),
    ]


ENV = {"BACKTEST_CODE_COMMIT": "c" * 40}


def trades(*numbers: tuple[int, int]) -> list[dict[str, Any]]:
    held = {c.open_time: c for c in wave(PAIR)}
    out = []
    for enter, leave in numbers:
        at = HALT + enter * HOUR
        after = held.get(at + HOUR, held[HALT - HOUR])
        out.append(trade(PAIR, at, HALT + leave * HOUR, str(after.high), "1", stop="50000"))
    return out


def test_the_backtest_runs_over_the_hour_and_names_it(tmp_path: Path) -> None:
    kept: list[bytes] = []
    made = trades((-20, -10), (-4, 0), (1, 4), (6, 12))
    assert run.main(arguments(tmp_path), ENV, seams(tmp_path, made, kept)) == 0
    report = json.loads(kept[0])
    for level in report["costs"].values():  # nothing is lost: the exit at the reopening is charged
        assert level["fills_by_status"] == {"filled": 3, "never_traded": 1}
    named = [(e["pair"], e["timeframe"], e["first"], e["candles"]) for e in report["passed_over"]]
    assert named == [
        (PAIR, "1h", "2023-03-24T13:00:00+00:00", 1),
        (PAIR, "1m", "2023-03-24T12:40:00+00:00", 80),
    ]
    text = kept[1].decode()
    assert "Passed over because Binance never traded: BTC/USDT 1h 2023-03-24T13:00" in text
    assert "Freqtrade puts a flat candle" in text


def test_the_walk_forward_runs_over_the_hour_and_names_it(tmp_path: Path) -> None:
    kept: list[bytes] = []
    made = trades((-4, 0), (1, 4), (6, 12))
    command = arguments(
        tmp_path,
        *("--windows", "5", "--in-sample-days", "1", "--out-of-sample-days", "1"),
        *("--warmup-candles", "0", "--grid", "every=1,2", "--seed", "7"),
    )
    assert walkforward_run.main(command, ENV, seams(tmp_path, made, kept)) == 0
    report = json.loads(kept[0])
    assert [e["timeframe"] for e in report["passed_over"]] == ["1h", "1m"]
    assert [w["orders_not_charged"] for w in report["windows"]] == [0] * 5
    assert not any(w["lookahead"] for w in report["windows"])
    assert b"Passed over because Binance never traded: BTC/USDT 1h 2023-03-24T13:00" in kept[1]


@pytest.mark.parametrize("named", [True, False])
def test_the_look_ahead_check_is_not_fooled_by_the_flat_candle(named: bool) -> None:
    """Freqtrade enters on a candle only if there is a next one, and it adds the flat candle only
    where data follows. So cutting the data right after the hour removes one entry."""

    def source(candles: Any, params: Any, start: datetime, end: datetime) -> list[Intent]:
        last = candles[PAIR][-1].open_time
        count = int((last - start) // HOUR)
        times = [start + n * HOUR for n in range(count)]
        return [replace(asked(0, 0), id=i, entry_time=t, exit_time=t) for i, t in enumerate(times)]

    setup = wf.Setup(
        rules=RULES,
        costs={1: Free(), 2: Free()},
        timeframe=HOUR,
        start_balance=D(1000),
        warmup=timedelta(0),
        seed=1,
        closed=CLOSED if named else {},
    )
    start = HALT - 7 * HOUR  # the first cut of 24 hours is at HALT + 1 hour
    candles = {PAIR: hours()}
    full = source({PAIR: hours()[:-60]}, {}, start, start + 24 * HOUR)
    looks = wf._looks_ahead(source, candles, {}, start, start + 24 * HOUR, setup, full)
    assert looks is not named


def test_a_run_without_the_hour_says_none_and_a_4h_run_names_the_minutes_only() -> None:
    later = halts.passed_over([PAIR], "1h", HALT + HOUR, END)
    assert later == [] and halts.passed_over_text({"passed_over": later}).endswith(": none")
    minutes_only = halts.passed_over([PAIR], "4h", START, END)
    assert [e["used_for"] for e in minutes_only] == ["the costs only"]
    assert "flat candle" not in halts.passed_over_text({"passed_over": minutes_only})
