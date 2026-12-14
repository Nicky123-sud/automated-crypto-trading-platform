"""#223 Part C: the sideways-rule sensitivity study, on synthetic closes only."""

from __future__ import annotations

import json
import random
import subprocess
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest import g1, regime
from backtest import sideways_sensitivity as study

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


# Known answers (the batch asked for the owner brief's nine cases; the brief is not in the
# repository, so these nine cover the same situations and are named for review) -----------------

KNOWN: list[tuple[str, list[tuple[date, Decimal]], int, Decimal, int]] = [
    ("1 flat 60 days", series(flat(60)), 60, D("0.20"), 1),
    (
        "2 swing exactly at the band edge",
        series([D(100) if i % 2 else D(120) for i in range(60)]),
        60,
        D("0.20"),
        1,
    ),
    (
        "3 swing just over the band",
        series([D(100) if i % 2 else D("120.01") for i in range(60)]),
        60,
        D("0.20"),
        0,
    ),
    ("4 one day short", series(flat(59)), 60, D("0.20"), 0),
    ("5 steady 1% daily trend", series(rising(60)), 60, D("0.20"), 0),
    (
        "6 a missing day inside the window",
        [(START + timedelta(days=i), D(100)) for i in range(61) if i != 30],
        60,
        D("0.20"),
        0,
    ),
    (
        "7 two flats around a trend",
        series(flat(60) + rising(60, "0.02") + flat(60, "400")),
        60,
        D("0.20"),
        2,
    ),
    ("8 120 flat days at 60d", series(flat(120)), 60, D("0.20"), 2),
    ("9 120 flat days at 30d", series(flat(120)), 30, D("0.20"), 4),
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
        "max_drawdown_pct": "0.5000",
    }
    assert stats["sideways"]["count"] == "1" and stats["sideways"]["win_rate"] == "0.0000"
    assert stats["unknown"]["count"] == "1"
    assert stats["range"] == {
        "count": "0",
        "win_rate": "n/a",
        "expectancy_r": "n/a",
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
        "period": {
            "start": f"{start.isoformat()}T00:00:00+00:00",
            "end": f"{end.isoformat()}T00:00:00+00:00",
        },
        "costs": {"x1": {"metrics": metrics}, "x2": {"metrics": metrics | {"net_pnl": "10"}}},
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


def test_cell_and_period_keys() -> None:
    assert study.Cell(60, D("0.20")).key() == "60d_0.20"
    assert study.Period(START, START + timedelta(days=1)).key() == "2022-01-01..2022-01-02"


def test_the_repository_root_is_none_outside_git_or_without_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert study._repository_root(tmp_path) is None

    def no_git(*_: object, **__: object) -> None:
        raise OSError("git not installed")

    monkeypatch.setattr(subprocess, "run", no_git)
    assert study._repository_root(tmp_path) is None
