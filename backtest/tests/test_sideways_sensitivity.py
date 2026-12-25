"""#223 Part C: the sideways-rule sensitivity study, on synthetic closes only."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest import g1, regime
from backtest import sideways_sensitivity as study
from backtest.report import REPORT_VERSION

D = Decimal
START = date(2022, 1, 1)


def series(values: list[Decimal], start: date = START) -> list[tuple[date, Decimal]]:
    return [(start + timedelta(days=i), v) for i, v in enumerate(values)]


def flat(n: int, value: str = "100") -> list[Decimal]:
    return [D(value)] * n


def rising(n: int, step: str = "0.01") -> list[Decimal]:
    value, out = D(100), []
    for _ in range(n):
        out.append(value)
        value *= D(1) + D(step)
    return out


# The owner brief's nine cases (#223), by number, for the proposed rule (60 days, 20%); the
# situations with no single run count (5, 8, 9) have their own tests below.

KNOWN: list[tuple[str, list[tuple[date, Decimal]], int, Decimal, int]] = [
    (
        "brief 1: exactly N days at exactly the band edge: one run",
        series([D(100) if i % 2 else D(120) for i in range(60)]),
        60,
        D("0.20"),
        1,
    ),
    ("brief 2: N-1 days within the band: no run", series(flat(59)), 60, D("0.20"), 0),
    (
        "brief 3: one close 0.0001% beyond the band: no run",
        series([D(100)] * 59 + [D("120.00012")]),
        60,
        D("0.20"),
        0,
    ),
    (
        "brief 4: two separate qualifying stretches count 2 (greedy, no overlap)",
        series(flat(60) + rising(60, "0.02") + flat(60, "400")),
        60,
        D("0.20"),
        2,
    ),
    (
        "brief 6: a missing day inside the window: no run across the gap",
        [(START + timedelta(days=i), D(100)) for i in range(61) if i != 30],
        60,
        D("0.20"),
        0,
    ),
    (
        "brief 7: a zero close never qualifies",
        series([D(100)] * 30 + [D(0)] + [D(100)] * 29),
        60,
        D("0.20"),
        0,
    ),
    (
        "brief 7: a negative close never qualifies",
        series([D(100)] * 30 + [D(-1)] + [D(100)] * 29),
        60,
        D("0.20"),
        0,
    ),
    ("extra: a steady 1% daily trend", series(rising(60)), 60, D("0.20"), 0),
    ("extra: 120 flat days at 60d", series(flat(120)), 60, D("0.20"), 2),
    ("extra: 120 flat days at 30d", series(flat(120)), 30, D("0.20"), 4),
]


@pytest.mark.parametrize(
    ("name", "closes", "days", "band", "runs"), KNOWN, ids=[k[0] for k in KNOWN]
)
def test_known_answers(
    name: str, closes: list[tuple[date, Decimal]], days: int, band: Decimal, runs: int
) -> None:
    assert g1.sideways_runs(closes, days=days, band=band) == runs, name


def test_the_defaults_are_the_proposed_rule_and_unchanged() -> None:
    assert (60, D("0.20"), "proposed") == (
        g1.SIDEWAYS_DAYS,
        g1.SIDEWAYS_BAND,
        g1.SIDEWAYS_RULE_STATUS,
    )
    closes = series([D(100) if i % 2 else D(120) for i in range(130)])
    assert g1.sideways_runs(closes) == g1.sideways_runs(closes, days=60, band=D("0.20"))
    assert regime.classify(closes) == regime.classify(closes, days=60, band=D("0.20"))


# Grid edges ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("days", study.DAYS_GRID)
def test_each_window_length_edge(days: int) -> None:
    assert g1.sideways_runs(series(flat(days)), days=days, band=D("0.10")) == 1
    assert g1.sideways_runs(series(flat(days - 1)), days=days, band=D("0.10")) == 0


@pytest.mark.parametrize("band", study.BAND_GRID)
def test_each_band_edge(band: Decimal) -> None:
    at_edge = [D(100) if i % 2 else D(100) * (D(1) + band) for i in range(30)]
    over = [D(100) if i % 2 else D(100) * (D(1) + band) + D("0.0001") for i in range(30)]
    assert g1.sideways_runs(series(at_edge), days=30, band=band) == 1
    assert g1.sideways_runs(series(over), days=30, band=band) == 0


# Properties ---------------------------------------------------------------------------------------


def random_walk(seed: int, n: int = 400) -> list[tuple[date, Decimal]]:
    rng = random.Random(seed)  # noqa: S311 - a reproducible test series, not a secret
    value, out = D(100), []
    for _ in range(n):
        value *= D(1) + D(rng.randint(-30, 30)) / D(1000)
        out.append(value)
    return series(out)


@pytest.mark.parametrize("seed", range(8))
def test_monotonic_a_wider_band_or_a_shorter_window_never_reduces_the_runs(seed: int) -> None:
    closes = random_walk(seed)
    for days in study.DAYS_GRID:
        counts = [g1.sideways_runs(closes, days=days, band=b) for b in study.BAND_GRID]
        assert counts == sorted(counts), (days, counts)
    for band in study.BAND_GRID:
        counts = [g1.sideways_runs(closes, days=d, band=band) for d in study.DAYS_GRID]
        assert counts == sorted(counts, reverse=True), (band, counts)


def _floats(value: Any) -> list[Any]:
    if isinstance(value, float):
        return [value]
    if isinstance(value, dict):
        return [f for v in value.values() for f in _floats(v)]
    if isinstance(value, list | tuple):
        return [f for v in value for f in _floats(v)]
    return []


def test_the_analysis_is_deterministic_and_has_no_float() -> None:
    closes = {"BTC/USDT": random_walk(1, 1200), "ETH/USDT": random_walk(2, 1200)}
    periods = [study.Period(START, START + timedelta(days=1100))]
    first = study.analyse(closes, periods)
    assert first == study.analyse(closes, periods)
    assert _floats(first) == []
    assert len(first["cells"]) == len(study.DAYS_GRID) * len(study.BAND_GRID)
    assert first["comparative"].startswith("skipped")
    assert first["rule_in_force"] == {"days": 60, "band": "0.20", "status": "proposed"}


def test_label_shares_add_up_and_are_strings() -> None:
    labels = ["sideways", "trend", "trend", "unknown"]
    shares = study.label_shares(labels)
    assert shares == {
        "trend": "0.5000",
        "range": "0.0000",
        "sideways": "0.2500",
        "unknown": "0.2500",
    }


def test_regime_stats_known_answer() -> None:
    by_day = {START: "trend", START + timedelta(days=1): "sideways"}
    trades = [
        {"entry_day": START.isoformat(), "r": "2", "return_pct": "1"},
        {"entry_day": START.isoformat(), "r": "-1", "return_pct": "-0.5"},
        {"entry_day": (START + timedelta(days=1)).isoformat(), "r": "-1", "return_pct": "-1"},
        {"entry_day": "2030-01-01", "r": "1", "return_pct": "1"},  # no label: unknown
    ]
    stats = study.regime_stats(trades, by_day)
    assert stats["trend"] == {
        "count": "2",
        "win_rate": "0.5000",
        "expectancy_r": "0.5000",
        "drawdown_metric": "sequential per-regime trade drawdown",
        "max_drawdown_pct": "0.5000",
    }
    assert stats["sideways"]["count"] == "1" and stats["sideways"]["win_rate"] == "0.0000"
    assert stats["unknown"]["count"] == "1"
    assert stats["range"] == {
        "count": "0",
        "win_rate": "n/a",
        "expectancy_r": "n/a",
        "drawdown_metric": "sequential per-regime trade drawdown",
        "max_drawdown_pct": "0.0000",
    }


def test_criterion_1_follows_the_cell() -> None:
    """A history whose only quiet stretch is 45 days: criterion 1 passes at 45 days, not at 60."""
    values = rising(500, "0.003") + flat(45, "500") + rising(700, "0.003")
    closes = series(values)
    period = study.Period(START, START + timedelta(days=len(values)))
    passed_45 = g1.data_coverage(period.start, period.end, closes, days=45, band=D("0.10"))[0]
    passed_60 = g1.data_coverage(period.start, period.end, closes, days=60, band=D("0.10"))[0]
    assert (passed_45, passed_60) == (True, False)


# The output never goes into the repository --------------------------------------------------------


REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("inside", [REPO, REPO / "results", REPO / "backtest" / "out"])
def test_an_output_path_inside_the_repository_is_refused(inside: Path) -> None:
    with pytest.raises(study.OutsideRepositoryError):
        study.require_outside(inside, REPO)


def test_the_cli_refuses_the_repository_and_writes_nothing(tmp_path: Path) -> None:
    (tmp_path / "BTC_USDT.csv").write_text("day,close\n2022-01-01,100\n", encoding="utf-8")
    target = REPO / "sensitivity-out-should-not-exist"
    assert study.main(["--closes", str(tmp_path), "--out", str(target)]) == 2
    assert not target.exists()


def test_the_cli_writes_json_and_csv_outside(tmp_path: Path) -> None:
    closes_dir, out = tmp_path / "closes", tmp_path / "out"
    closes_dir.mkdir()
    rows = "\n".join(f"{d.isoformat()},{c}" for d, c in series(flat(130)))
    (closes_dir / "BTC_USDT.csv").write_text("day,close\n" + rows + "\n", encoding="utf-8")
    period = f"{START.isoformat()}:{(START + timedelta(days=130)).isoformat()}"
    assert study.main(["--closes", str(closes_dir), "--out", str(out), "--period", period]) == 0
    result = json.loads((out / "sideways_sensitivity.json").read_text(encoding="utf-8"))
    assert len(result["cells"]) == 25
    assert (
        (out / "sideways_sensitivity.csv").read_text(encoding="utf-8").startswith("days,band,pair")
    )


# Comparative and helpers --------------------------------------------------------------------------


def _report(start: date, end: date) -> dict[str, Any]:
    """An S3-04-shaped report whose metrics pass every G1 criterion but the data one."""
    metrics = dict.fromkeys(g1.METRICS, "1") | {
        "net_pnl": "500",
        "profit_factor": "1.5",
        "max_drawdown": "0.05",
        "trade_count": 150,
    }
    return {
        "report_version": REPORT_VERSION,
        "period": {
            "start": f"{start.isoformat()}T00:00:00+00:00",
            "end": f"{end.isoformat()}T00:00:00+00:00",
        },
        "costs": {
            "x1": {"fills_by_status": {"filled": 150}, "metrics": metrics},
            "x2": {"fills_by_status": {"filled": 150}, "metrics": metrics | {"net_pnl": "10"}},
        },
    }


def test_a_candidates_g1_verdict_follows_the_cell() -> None:
    """Only a 45-day quiet stretch: the candidate passes G1 at 45 days and fails at 60."""
    start = date(2021, 6, 1)
    values = rising(300, "0.003") + flat(45, "300") + rising(900, "0.003")
    closes = {"BTC/USDT": series(values, start)}
    end = start + timedelta(days=len(values))
    trades = [{"entry_day": (start + timedelta(days=344)).isoformat(), "r": "1", "return_pct": "1"}]
    result = study.analyse(
        closes,
        [study.Period(start, end)],
        [{"name": "c1", "report": _report(start, end), "trades": trades}],
    )
    by_cell = {(c["days"], c["band"]): c["comparative"]["c1"] for c in result["cells"]}
    assert by_cell[(45, "0.10")]["g1_verdict"] == "pass"
    assert by_cell[(60, "0.10")]["g1_verdict"] == "fail"
    assert by_cell[(45, "0.10")]["by_regime"]["sideways"]["count"] == "1"
    assert result["comparative"] == "included"


def test_a_candidate_report_of_an_older_version_is_refused() -> None:
    old = _report(START, START + timedelta(days=60)) | {"report_version": "s3-04/v1"}
    closes = {"BTC/USDT": series(flat(60, "300"), START)}
    with pytest.raises(ValueError, match="a report must be s3-04/v2"):
        study.analyse(
            closes,
            [study.Period(START, START + timedelta(days=60))],
            [{"name": "c1", "report": old, "trades": []}],
        )


def test_cell_and_period_keys() -> None:
    assert study.Cell(60, D("0.20")).key() == "60d_0.20"
    assert study.Period(START, START + timedelta(days=1)).key() == "2022-01-01..2022-01-02"


def test_the_repository_root_is_found_upwards_and_is_none_outside(tmp_path: Path) -> None:
    assert study._repository_root(tmp_path) is None
    assert study._repository_root(REPO / "backtest" / "src") == REPO
    (tmp_path / "clone" / ".git").mkdir(parents=True)
    assert study._repository_root(tmp_path / "clone" / "deep" / "er") == tmp_path / "clone"


def test_brief_2_fails_g1_data_with_the_sideways_reason() -> None:
    start = date(2020, 1, 1)
    end = date(2024, 1, 1)
    closes = [
        (start + timedelta(days=i), D(100) * D("1.01") ** i) for i in range((end - start).days)
    ]
    ok, reasons = g1.data_coverage(start, end, closes)
    assert not ok
    assert any(r.startswith("data: no sideways period (60 days within a 20% band") for r in reasons)


def test_brief_5_a_window_crossing_the_period_start_or_end_is_not_counted() -> None:
    """The only flat stretch straddles the period boundary; data_coverage counts only closes
    inside the period, so no run is found and coverage fails with the sideways reason."""
    start, end = date(2020, 1, 1), date(2024, 1, 1)
    inside = [
        (start + timedelta(days=i), D(100) * (D("1.01") ** (i % 50)))
        for i in range((end - start).days)
    ]
    # 30 flat days before the start and 30 flat at the start: 60 flat in a row, crossing it
    crossing = [(start - timedelta(days=30 - i), D(100)) for i in range(30)]
    flat_at_start = [(start + timedelta(days=i), D(100)) for i in range(30)]
    closes = crossing + flat_at_start + inside[30:]
    ok, reasons = g1.data_coverage(start, end, closes)
    assert not ok
    assert any("missing or out of the period" in r for r in reasons)  # outside days refused
    in_period = [(d, c) for d, c in closes if start <= d < end]
    assert g1.sideways_runs(in_period) == 0  # the crossing window is never a run


def test_brief_7_a_zero_close_never_counts_in_data_coverage() -> None:
    start, end = date(2020, 1, 1), date(2024, 1, 1)
    closes = [(start + timedelta(days=i), D(0)) for i in range((end - start).days)]
    ok, reasons = g1.data_coverage(start, end, closes)
    assert not ok and any(r.startswith("data: no sideways period") for r in reasons)


def test_brief_8_the_day_a_window_first_qualifies_is_sideways_the_day_before_is_not() -> None:
    closes = series(rising(10, "0.05") + flat(60, "200"))
    first = 10 + 60 - 1  # the 60th flat day: the first full window
    assert regime.classify_at(closes, first) == "sideways"
    assert regime.classify_at(closes, first - 1) != "sideways"


def test_brief_9_the_reason_names_the_rule_and_counts_only() -> None:
    start, end = date(2020, 1, 1), date(2024, 1, 1)
    closes = [
        (start + timedelta(days=i), D("123.4567") * D("1.01") ** i)
        for i in range((end - start).days)
    ]
    _, reasons = g1.data_coverage(start, end, closes)
    text = " ".join(reasons)
    assert "123.4567" not in text and "1.01" not in text  # no close, no metric
    assert "60 days within a 20% band" in text  # the rule, by its numbers


def test_candidates_refuse_json_numbers_and_keep_strings_exact() -> None:
    good = (
        '[{"name": "c", "report": {}, "trades": [{"entry_day": "2022-01-03",'
        ' "r": "1.5", "return_pct": "2.25"}, {"entry_day": "2022-01-04", "r": null,'
        ' "return_pct": "-1"}]}]'
    )
    loaded = study.load_candidates(good)
    assert loaded[0]["trades"][0]["r"] == "1.5" and loaded[0]["trades"][1]["r"] is None
    for bad in (
        good.replace('"r": "1.5"', '"r": 1.5'),
        good.replace('"return_pct": "2.25"', '"return_pct": 2.25'),
        good.replace('"return_pct": "-1"', '"return_pct": -1'),
        good.replace('"report": {}', '"report": {"sharpe": 1.2}'),  # a number anywhere
    ):
        with pytest.raises(ValueError, match="string"):
            study.load_candidates(bad)


def test_regime_stats_takes_trades_in_entry_day_order_and_names_the_metric() -> None:
    days = [date(2022, 1, 3), date(2022, 1, 4), date(2022, 1, 5)]
    labels = dict.fromkeys(days, "trend")
    t1 = {"entry_day": "2022-01-03", "r": "-1", "return_pct": "-10"}
    t2 = {"entry_day": "2022-01-04", "r": "5", "return_pct": "100"}
    t3 = {"entry_day": "2022-01-05", "r": "-2", "return_pct": "-40"}
    # In entry-day order: 0.9, 1.8 (peak), 1.08: 40% down. In the order given (t2, t3, t1) it
    # would be 2.0, 1.2, 1.08: 46% down. The entry day decides, not the order given.
    stats = study.regime_stats([t2, t3, t1], labels)
    assert stats["trend"]["max_drawdown_pct"] == str(D("40").quantize(study.SHARE_PLACES))
    assert stats["trend"]["drawdown_metric"] == "sequential per-regime trade drawdown"


def test_regime_stats_says_r_unavailable_and_never_derives_it() -> None:
    labels = {date(2022, 1, 3): "trend"}
    stats = study.regime_stats([{"entry_day": "2022-01-03", "r": None, "return_pct": "1"}], labels)
    assert stats["trend"]["count"] == "1"
    assert stats["trend"]["expectancy_r"] == "R unavailable"
    assert stats["trend"]["win_rate"] == "R unavailable"
