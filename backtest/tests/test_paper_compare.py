"""S7-01 Part A: the paper-versus-backtest comparison, on synthetic results only (known answers)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest import paper_compare as module
from backtest.paper_compare import (
    SUMMARY_VERSION,
    ComparisonError,
    Summary,
    Tolerances,
    compare,
    to_data,
    to_json,
    to_markdown,
)

from tradecore.metrics import Trade, compute_metrics

START = datetime(2027, 1, 4, tzinfo=UTC)
END = START + timedelta(days=7)
D = Decimal

TOL = Tolerances(
    net_return=D("0.30"),
    trade_count=D("0.30"),
    total_fees=D("0.30"),
    expectancy=D("0.30"),
    win_rate=D("0.30"),
    slippage_ratio=D("2"),
)


def summary(**overrides: Any) -> Summary:
    values: dict[str, Any] = {
        "start": START,
        "end": END,
        "start_balance": D("1000"),
        "net_pnl": D("100"),
        "trade_count": 10,
        "total_fees": D("4"),
        "expectancy": D("10"),
        "win_rate": D("0.4"),
        "slippage": D("1.5"),
    }
    values.update(overrides)
    return Summary(**values)


PAPER = summary(
    net_pnl=D("110"),
    trade_count=13,
    total_fees=D("6"),
    expectancy=None,
    win_rate=D("0.5"),
    slippage=D("3"),
)
BACKTEST = summary()


def test_the_known_answer() -> None:
    result = compare(PAPER, BACKTEST, TOL)
    by_name = {m.name: m for m in result.metrics}
    assert [m.name for m in result.metrics] == [
        "net_return",
        "trade_count",
        "total_fees",
        "expectancy",
        "win_rate",
        "slippage",
    ]
    assert (by_name["net_return"].paper, by_name["net_return"].backtest) == (D("0.11"), D("0.1"))
    assert by_name["net_return"].deviation == D("0.1")
    assert by_name["net_return"].status == "met"
    assert by_name["trade_count"].deviation == D("0.3")  # equal to the tolerance: met
    assert by_name["trade_count"].status == "met"
    assert by_name["total_fees"].deviation == D("0.5")
    assert by_name["total_fees"].status == "not_met"
    assert by_name["expectancy"].status == "unavailable"
    assert by_name["expectancy"].deviation is None
    assert by_name["win_rate"].deviation == D("0.25")
    assert by_name["win_rate"].status == "met"
    assert by_name["slippage"].deviation == D("2")  # observed 3 over modelled 1.5
    assert by_name["slippage"].status == "met"
    assert result.overall == "not_met"


@pytest.mark.parametrize(
    ("paper_fees", "status"),
    [(D("5.2"), "met"), (D("5.200000001"), "not_met"), (D("2.8"), "met"), (D("2.79"), "not_met")],
)
def test_a_tolerance_at_just_inside_and_just_outside(paper_fees: Decimal, status: str) -> None:
    result = compare(summary(total_fees=paper_fees), BACKTEST, TOL)
    assert {m.name: m.status for m in result.metrics}["total_fees"] == status


def test_slippage_just_over_the_ratio_is_not_met() -> None:
    result = compare(summary(slippage=D("3.0000001")), BACKTEST, TOL)
    assert result.metrics[-1].status == "not_met"


def test_all_met_and_incomplete_overall() -> None:
    assert compare(BACKTEST, BACKTEST, TOL).overall == "met"
    assert compare(summary(slippage=None), BACKTEST, TOL).overall == "incomplete"


@pytest.mark.parametrize(
    "backtest",
    [
        summary(net_pnl=D("0")),
        summary(trade_count=0),
        summary(total_fees=D("0")),
        summary(expectancy=None),
        summary(win_rate=D("0")),
        summary(slippage=D("0")),
        summary(slippage=None),
    ],
)
def test_a_zero_or_missing_backtest_value_is_unavailable_never_met(backtest: Summary) -> None:
    statuses = [m.status for m in compare(BACKTEST, backtest, TOL).metrics]
    assert statuses.count("unavailable") == 1
    assert "not_met" not in statuses
    assert compare(BACKTEST, backtest, TOL).overall == "incomplete"


def test_the_paper_side_comes_from_tradecore_metrics() -> None:
    trades = [
        Trade(START, START + timedelta(hours=1), D("100"), D("130"), D("0.2"), D("29.8")),
        Trade(START, START + timedelta(hours=2), D("100"), D("90"), D("0.2"), D("-10.2")),
    ]
    metrics = compute_metrics(
        equity=[D("1000"), D("1019.6")],
        trades=trades,
        periods_per_year=52,
        period_start=START,
        period_end=END,
    )
    paper = Summary.from_metrics(
        metrics, start=START, end=END, start_balance=D("1000"), slippage=None
    )
    assert (paper.net_pnl, paper.trade_count, paper.total_fees) == (D("19.6"), 2, D("0.4"))
    assert (paper.expectancy, paper.win_rate) == (D("9.8"), D("0.5"))


# Refusals ----------------------------------------------------------------------------------------


def test_the_windows_must_be_identical() -> None:
    with pytest.raises(ComparisonError, match="windows differ"):
        compare(summary(end=END + timedelta(seconds=1)), BACKTEST, TOL)


def test_tolerances_have_no_default() -> None:
    with pytest.raises(TypeError):
        Tolerances()  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("field", "value", "match"),
    [
        ("net_return", 0.3, "must be Decimal"),
        ("trade_count", D("-0.1"), "out of range"),
        ("slippage_ratio", D("0"), "out of range"),
        ("win_rate", D("NaN"), "finite"),
    ],
)
def test_a_bad_tolerance_is_refused(field: str, value: object, match: str) -> None:
    values = {name: D("0.3") for name in Tolerances.__dataclass_fields__}
    values[field] = value  # type: ignore[assignment]
    with pytest.raises(ComparisonError, match=match):
        Tolerances(**values)


def test_tolerance_strings_become_decimals() -> None:
    tol = Tolerances(**dict.fromkeys(Tolerances.__dataclass_fields__, "0.25"))  # type: ignore[arg-type]
    assert tol.net_return == D("0.25")


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"net_pnl": 100.0}, "must be Decimal"),
        ({"start": datetime(2027, 1, 4)}, "timezone-aware"),  # noqa: DTZ001
        ({"end": START}, "ends before it starts"),
        ({"start_balance": D("0")}, "start_balance must be > 0"),
        ({"trade_count": -1}, "non-negative integer"),
        ({"trade_count": True}, "non-negative integer"),
        ({"total_fees": D("-1")}, "total_fees must be >= 0"),
        ({"slippage": D("-1")}, "slippage must be >= 0"),
        ({"expectancy": 1.5}, "must be Decimal"),
    ],
)
def test_a_bad_summary_is_refused(overrides: dict[str, Any], match: str) -> None:
    with pytest.raises(ComparisonError, match=match):
        summary(**overrides)


# Reports and files -------------------------------------------------------------------------------


def report(**metric_overrides: Any) -> dict[str, Any]:
    metrics = {
        "net_pnl": "100",
        "trade_count": 10,
        "total_fees": "4",
        "expectancy": "10",
        "win_rate": "0.4",
    }
    metrics.update(metric_overrides)
    return {
        "report_version": "s3-04/v2",
        "period": {"start": START.isoformat(), "end": END.isoformat()},
        "start_balance": {"value": "1000", "label": "simulated (dry-run); not a real balance"},
        "costs": {
            "x1": {"fills_by_status": {"filled": 10}, "metrics": metrics},
            "x2": {"fills_by_status": {"filled": 10}, "metrics": {}},
        },
    }


def test_the_backtest_side_reads_an_s3_04_report_at_1x() -> None:
    assert Summary.from_report(report(), slippage=D("1.5")) == BACKTEST
    assert Summary.from_report(report(expectancy=None), slippage=None).expectancy is None


@pytest.mark.parametrize(
    ("data", "match"),
    [
        ({**report(), "report_version": "other"}, "not an S3-04 report"),
        ({k: v for k, v in report().items() if k != "period"}, "lacks a required field"),
        ({**report(), "period": {"start": 1, "end": END.isoformat()}}, "ISO-8601 string"),
        ({**report(), "period": {"start": "yesterday", "end": END.isoformat()}}, "not an ISO"),
        (report(net_pnl=100.5), "must be Decimal"),
    ],
)
def test_a_bad_report_is_refused(data: dict[str, Any], match: str) -> None:
    with pytest.raises(ComparisonError, match=match):
        Summary.from_report(data, slippage=None)


@pytest.mark.parametrize("level", ["x1", "x2"])
def test_a_report_with_an_order_left_out_is_refused(level: str) -> None:
    data = report()
    data["costs"][level]["fills_by_status"] = {"filled": 10, "no_data": 7}
    with pytest.raises(ComparisonError, match="7 left out because the inputs of their costs"):
        Summary.from_report(data, slippage=None)
    del data["costs"][level]["fills_by_status"]
    with pytest.raises(ComparisonError, match="fills by status are not reported"):
        Summary.from_report(data, slippage=None)


def summary_file(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "summary_version": SUMMARY_VERSION,
        "start": START.isoformat(),
        "end": END.isoformat(),
        "start_balance": "1000",
        "net_pnl": "110",
        "trade_count": "13",
        "total_fees": "6",
        "expectancy": None,
        "win_rate": "0.5",
        "slippage": "3",
    }
    data.update(overrides)
    return data


def test_a_summary_file_round_trips() -> None:
    assert Summary.from_file_data(summary_file()) == PAPER


@pytest.mark.parametrize(
    ("data", "match"),
    [
        (summary_file(summary_version="v0"), "not a result summary"),
        ({**summary_file(), "extra": "1"}, "exactly the documented ones"),
        (summary_file(net_pnl=110), "net_pnl must be a decimal string"),
        (summary_file(start_balance=None), "start_balance must be a decimal string"),
        (summary_file(trade_count=13), "trade_count must be a string of digits"),
        (summary_file(trade_count="1.5"), "trade_count must be a string of digits"),
        (summary_file(trade_count="١٣"), "trade_count must be a string of digits"),
    ],
)
def test_a_bad_summary_file_is_refused(data: dict[str, Any], match: str) -> None:
    with pytest.raises(ComparisonError, match=match):
        Summary.from_file_data(data)


def test_the_output_is_labelled_and_deterministic() -> None:
    result = compare(PAPER, BACKTEST, TOL)
    first = to_json(result, backtest_name="run-a")
    assert first == to_json(compare(PAPER, BACKTEST, TOL), backtest_name="run-a")
    data = json.loads(first)
    assert data["label"] == "simulated"
    assert all(m["label"] == "simulated" for m in data["metrics"].values())
    assert data["metrics"]["expectancy"] == {
        "paper": None,
        "backtest": "10",
        "deviation": None,
        "tolerance": "0.30",
        "status": "unavailable",
        "label": "simulated",
    }
    assert to_data(result, backtest_name="run-a")["overall"] == "not_met"
    markdown = to_markdown(result, backtest_name="run-a")
    assert "SIMULATED" in markdown
    assert "| expectancy | unavailable | 10 | unavailable | 0.30 | UNAVAILABLE |" in markdown
    assert "| total_fees | 6 | 4 | 0.5 | 0.30 | NOT_MET |" in markdown


# Command line ------------------------------------------------------------------------------------

TOL_ARGS = [
    "--tol-net-return",
    "0.30",
    "--tol-trade-count",
    "0.30",
    "--tol-total-fees",
    "0.30",
    "--tol-expectancy",
    "0.30",
    "--tol-win-rate",
    "0.30",
    "--tol-slippage-ratio",
    "2",
]


def write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_cli_writes_json_and_markdown_privately(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paper = write(tmp_path / "paper.json", summary_file())
    backtest = write(tmp_path / "run-a.json", report())
    out = tmp_path / "private"
    argv = [
        "--paper",
        str(paper),
        "--backtest",
        str(backtest),
        "--backtest-slippage",
        "1.5",
        "--name",
        "week-01",
        *TOL_ARGS,
    ]
    assert module.main(argv, out) == 0
    assert "written week-01.json (private, simulated)" in capsys.readouterr().out
    first = (out / "week-01.json").read_bytes()
    assert first == to_json(compare(PAPER, BACKTEST, TOL), backtest_name="run-a")
    assert (out / "week-01.md").read_text(encoding="utf-8").startswith("# Paper versus backtest")
    assert module.main(argv, out) == 0
    assert (out / "week-01.json").read_bytes() == first


def test_cli_accepts_a_summary_file_as_the_backtest(tmp_path: Path) -> None:
    paper = write(tmp_path / "paper.json", summary_file())
    backtest = write(tmp_path / "bt.json", summary_file(net_pnl="100"))
    argv = ["--paper", str(paper), "--backtest", str(backtest), "--name", "w", *TOL_ARGS]
    assert module.main(argv, tmp_path / "out") == 0


@pytest.mark.parametrize(
    ("extra", "files", "match"),
    [
        (["--name", "Bad Name"], None, "--name must match"),
        (["--name", "w", "--backtest-slippage", "1"], "summary", "S3-04 report only"),
        (["--name", "w"], "float", "fraction or exponent is refused"),
        (["--name", "w"], "array", "not a JSON object"),
        (["--name", "w"], "garbage", "is not JSON"),
        (["--name", "w"], "missing", "cannot read"),
        (["--name", "w"], "window", "windows differ"),
    ],
)
def test_cli_refusals_write_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    extra: list[str],
    files: str | None,
    match: str,
) -> None:
    paper = write(tmp_path / "paper.json", summary_file())
    backtest = tmp_path / "bt.json"
    if files == "summary":
        write(backtest, summary_file())
    elif files == "float":
        backtest.write_text('{"report_version": "s3-04/v2", "x": 1.5}', encoding="utf-8")
    elif files == "array":
        write(backtest, [1, 2])
    elif files == "garbage":
        backtest.write_text("{nope", encoding="utf-8")
    elif files == "window":
        write(backtest, summary_file(end=(END + timedelta(days=1)).isoformat()))
    elif files is None:
        write(backtest, report())
    out = tmp_path / "out"
    argv = ["--paper", str(paper), "--backtest", str(backtest), *extra, *TOL_ARGS]
    assert module.main(argv, out) == 2
    assert match in capsys.readouterr().err
    assert not out.exists() or not any(out.iterdir())


def test_cli_without_a_tolerance_stops(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as raised:
        module.main(["--paper", "p", "--backtest", "b", "--name", "w"], tmp_path)
    assert raised.value.code == 2


def test_a_bad_tolerance_value_on_the_command_line_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paper = write(tmp_path / "paper.json", summary_file())
    argv = ["--paper", str(paper), "--backtest", str(paper), "--name", "w", *TOL_ARGS]
    argv[argv.index("--tol-win-rate") + 1] = "abc"
    assert module.main(argv, tmp_path / "out") == 2
    assert "not a number" in capsys.readouterr().err


def test_the_private_directory_is_git_ignored() -> None:
    assert module.PRIVATE_DIR.parts[-2:] == ("backtest", ".private")
    ignore = (module.PRIVATE_DIR.parents[1] / ".gitignore").read_text(encoding="utf-8")
    assert "backtest/.private/" in ignore.splitlines()


def test_replace_keeps_validation() -> None:
    with pytest.raises(ComparisonError):
        replace(BACKTEST, start_balance=D("-1"))
