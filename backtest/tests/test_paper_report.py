"""S6-09 Part A: the weekly paper report from a trade export (synthetic fixtures only)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

import pytest
from backtest import paper_report as module
from backtest.paper_compare import SUMMARY_VERSION, Summary, Tolerances
from backtest.paper_report import (
    ExportError,
    Inputs,
    ReportError,
    build,
    parse_export,
    to_json,
    to_markdown,
    utc_time,
)

D = Decimal
START = datetime(2027, 1, 4, tzinfo=UTC)
END = datetime(2027, 1, 11, tzinfo=UTC)

TRADES: list[dict[str, str]] = [
    {
        "pair": "BTC/USDT",
        "side": "long",
        "open_time": "2027-01-04T10:00:00Z",
        "close_time": "2027-01-04T14:00:00Z",
        "quantity": "0.002",
        "open_price": "42000",
        "close_price": "42500",
        "fee": "0.17",
        "label": "simulated",
    },
    {
        "pair": "ETH/USDT",
        "side": "long",
        "open_time": "2027-01-05T09:00:00+00:00",
        "close_time": "2027-01-06T09:00:00+00:00",
        "quantity": "0.1",
        "open_price": "2200",
        "close_price": "2150",
        "fee": "0.087",
        "label": "simulated",
    },
    {
        "pair": "BNB/USDT",
        "side": "long",
        "open_time": "2027-01-07T00:00:00Z",
        "close_time": "2027-01-07T12:00:00Z",
        "quantity": "1",
        "open_price": "300",
        "close_price": "312",
        "fee": "0.12",
        "label": "simulated",
    },
]

TOL = Tolerances(
    net_return=D("0.30"),
    trade_count=D("0"),
    total_fees=D("0.30"),
    expectancy=D("0.30"),
    win_rate=D("0.30"),
    slippage_ratio=D("2"),
)
BACKTEST = Summary(
    start=START,
    end=END,
    start_balance=D("1000"),
    net_pnl=D("7"),
    trade_count=3,
    total_fees=D("0.4"),
    expectancy=D("2.5"),
    win_rate=D("0.5"),
    slippage=None,
)


def q(numerator: str | int, denominator: str | int) -> Decimal:
    """A quotient at ``tradecore.metrics``' precision (34 digits)."""
    with localcontext() as ctx:
        ctx.prec = 34
        return D(numerator) / D(denominator)


def lines(rows: list[dict[str, Any]]) -> list[str]:
    return [json.dumps(row) for row in rows]


def inputs(rows: list[dict[str, Any]] = TRADES, **overrides: Any) -> Inputs:
    values: dict[str, Any] = {
        "trades": parse_export(lines(rows), START, END),
        "start": START,
        "end": END,
        "start_balance": D("1000"),
        "unhandled_errors": 0,
        "backtest": BACKTEST,
        "backtest_name": "run-a",
        "tolerances": TOL,
        "paper_slippage": None,
    }
    values.update(overrides)
    return Inputs(**values)


def test_the_known_answer_report() -> None:
    report = build(inputs())
    metrics = {name: item["value"] for name, item in report["metrics"].items()}
    # 0.83 - 5.087 + 11.88 (each: (close - open) * quantity - fee)
    assert metrics["net_pnl"] == "7.623"
    assert metrics["total_fees"] == "0.377"
    assert metrics["trade_count"] == "3"
    assert metrics["expectancy"] == "2.541"
    assert D(metrics["win_rate"]) == q(2, 3)
    assert D(metrics["profit_factor"]) == q("12.710", "5.0870")
    # Daily realised equity: 1000, 1000.83, 1000.83, 995.743, then 1007.623 to the end.
    assert D(metrics["max_drawdown"]) == q("5.087", "1000.83")
    assert D(metrics["exposure"]) == q(40, 168)  # 4 h + 24 h + 12 h of 7 days
    assert all(item["label"] == "SIMULATED" for item in report["metrics"].values())
    assert report["trades"] == {"value": "3", "label": "SIMULATED"}
    assert report["start_balance"] == {"value": "1000", "label": "SIMULATED"}
    assert report["unhandled_errors"] == {
        "count": "0",
        "target": "0",
        "status": "met",
        "label": "SIMULATED",
    }
    comparison = report["comparison"]
    assert comparison["backtest"] == "run-a"
    statuses = {name: item["status"] for name, item in comparison["metrics"].items()}
    assert statuses == {
        "net_return": "met",  # 0.007623 vs 0.007: deviation 0.089
        "trade_count": "met",  # 3 vs 3, tolerance 0
        "total_fees": "met",  # 0.377 vs 0.4: deviation 0.0575
        "expectancy": "met",  # 2.541 vs 2.5
        "win_rate": "not_met",  # 0.667 vs 0.5: deviation 0.333 > 0.30
        "slippage": "unavailable",  # no observed or modelled slippage given
    }
    assert comparison["overall"] == "not_met"


def test_unhandled_errors_above_zero_miss_the_target() -> None:
    report = build(inputs(unhandled_errors=2))
    assert report["unhandled_errors"]["status"] == "not_met"
    assert report["unhandled_errors"]["count"] == "2"


def test_an_empty_window_reports_every_metric_unavailable_never_zero() -> None:
    report = build(inputs([]))
    assert {item["label"] for item in report["metrics"].values()} == {"unavailable"}
    assert {item["value"] for item in report["metrics"].values()} == {None}
    assert report["trades"]["value"] == "0"
    assert "| net_pnl | unavailable | unavailable |" in to_markdown(report)


def test_the_same_inputs_give_the_same_bytes() -> None:
    first = to_json(build(inputs()))
    assert first == to_json(build(inputs()))
    assert to_markdown(build(inputs())) == to_markdown(build(inputs()))
    assert b"2027-01-04T00:00:00+00:00" in first
    assert json.loads(first)["label"] == "SIMULATED"


def test_the_markdown_summary_is_labelled() -> None:
    text = to_markdown(build(inputs()))
    assert text.startswith("# Weekly paper report (SIMULATED)")
    assert "(SIMULATED, not a real balance)" in text
    assert "| net_pnl | 7.623 | SIMULATED |" in text
    assert "| slippage | unavailable | unavailable | unavailable | 2 | UNAVAILABLE |" in text
    assert "Unhandled errors: 0 (target 0): **MET**" in text
    assert "never permission for live trading" in text


# Refusals ----------------------------------------------------------------------------------------


def with_(index: int, **changes: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [dict(row) for row in TRADES]
    rows[index].update(changes)
    return rows


def without(field: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [dict(row) for row in TRADES]
    del rows[1][field]
    return rows


@pytest.mark.parametrize(
    ("rows", "line", "reason"),
    [
        (with_(1, label="testnet"), 2, "label is not simulated"),
        (with_(1, label="live"), 2, "label is not simulated"),
        (with_(0, pair="SOL/USDT"), 1, "pair is not BTC/USDT, ETH/USDT or BNB/USDT"),
        (with_(0, side="short"), 1, "side is not long"),
        (without("fee"), 2, "missing field fee"),
        (without("label"), 2, "missing field label"),
        (with_(2, extra="x"), 3, "unknown field"),
        (with_(0, quantity=0.002), 1, "a JSON number is refused; use a string"),
        (with_(0, quantity=2), 1, "quantity is not a decimal string"),
        (with_(0, quantity="abc"), 1, "quantity is not a decimal number"),
        (with_(0, quantity="0"), 1, "quantity is out of range"),
        (with_(0, open_price="-1"), 1, "open_price is out of range"),
        (with_(0, fee="-0.01"), 1, "fee is out of range"),
        (with_(0, fee="NaN"), 1, "fee is not a decimal number"),
        (with_(0, open_time="2027-01-04T10:00:00"), 1, "a time is not ISO-8601 in UTC"),
        (with_(0, open_time="2027-01-04T13:00:00+03:00"), 1, "a time is not ISO-8601 in UTC"),
        (with_(0, close_time=1799999999), 1, "a time is not ISO-8601 in UTC"),
        (with_(0, close_time="2027-13-04T10:00:00Z"), 1, "a time is not ISO-8601 in UTC"),
        (with_(0, close_time="2027-01-04T09:00:00Z"), 1, "close_time is before open_time"),
        (with_(0, open_time="2027-01-03T23:59:59Z"), 1, "a time is outside the report window"),
        (with_(2, close_time="2027-01-11T00:00:01Z"), 3, "a time is outside the report window"),
    ],
)
def test_each_refusal_names_the_line_and_the_reason(
    rows: list[dict[str, Any]], line: int, reason: str
) -> None:
    with pytest.raises(ExportError) as raised:
        parse_export(lines(rows), START, END)
    assert (raised.value.line, raised.value.reason) == (line, reason)
    assert str(raised.value) == f"line {line}: {reason}"


@pytest.mark.parametrize(("text", "reason"), [("{nope", "not JSON"), ("[1]", "not a JSON object")])
def test_a_line_that_is_not_a_trade_object_is_refused(text: str, reason: str) -> None:
    with pytest.raises(ExportError, match=reason):
        parse_export([text], START, END)


def test_trades_at_the_window_edges_are_accepted() -> None:
    edge = with_(0, open_time="2027-01-04T00:00:00Z")
    edge[2]["close_time"] = "2027-01-11T00:00:00Z"
    assert len(parse_export(lines(edge), START, END)) == 3


def test_utc_time() -> None:
    assert utc_time("2027-01-04T00:00:00Z") == START
    assert utc_time("2027-01-04T00:00:00+00:00") == START
    assert utc_time("2027-01-04T00:00:00-00:00") is None
    assert utc_time(None) is None


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"end": START}, "window ends before it starts"),
        ({"unhandled_errors": -1}, "non-negative integer"),
        ({"unhandled_errors": True}, "non-negative integer"),
        ({"start_balance": D("1")}, "metrics cannot be computed"),  # equity would go below zero
    ],
)
def test_bad_report_inputs_are_refused(overrides: dict[str, Any], match: str) -> None:
    with pytest.raises(ReportError, match=match):
        build(inputs(**overrides))


# Command line ------------------------------------------------------------------------------------

TOL_ARGS = [
    "--tol-net-return",
    "0.30",
    "--tol-trade-count",
    "0",
    "--tol-total-fees",
    "0.30",
    "--tol-expectancy",
    "0.30",
    "--tol-win-rate",
    "0.30",
    "--tol-slippage-ratio",
    "2",
]


def files(tmp_path: Path, rows: list[dict[str, Any]] = TRADES) -> tuple[Path, Path]:
    trades = tmp_path / "paper.jsonl"
    trades.write_text("".join(line + "\n" for line in lines(rows)), encoding="utf-8")
    backtest = tmp_path / "run-a.json"
    backtest.write_text(
        json.dumps(
            {
                "summary_version": SUMMARY_VERSION,
                "start": START.isoformat(),
                "end": END.isoformat(),
                "start_balance": "1000",
                "net_pnl": "7",
                "trade_count": "3",
                "total_fees": "0.4",
                "expectancy": "2.5",
                "win_rate": "0.5",
                "slippage": None,
            }
        ),
        encoding="utf-8",
    )
    return trades, backtest


def argv(trades: Path, backtest: Path, **changes: str) -> list[str]:
    values = {
        "--trades": str(trades),
        "--backtest": str(backtest),
        "--start": "2027-01-04T00:00:00Z",
        "--end": "2027-01-11T00:00:00Z",
        "--start-balance": "1000",
        "--unhandled-errors": "0",
        "--name": "week-01",
    }
    values.update(changes)
    return [item for pair in values.items() for item in pair] + TOL_ARGS


def test_cli_writes_the_same_report_twice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trades, backtest = files(tmp_path)
    out = tmp_path / "private"
    assert module.main(argv(trades, backtest), out) == 0
    assert "written week-01.json (private, SIMULATED)" in capsys.readouterr().out
    first = (out / "week-01.json").read_bytes()
    assert first == to_json(build(inputs()))
    assert module.main(argv(trades, backtest), out) == 0
    assert (out / "week-01.json").read_bytes() == first
    assert (out / "week-01.md").read_text(encoding="utf-8") == to_markdown(build(inputs()))


def test_cli_passes_both_slippages_to_the_comparison(tmp_path: Path) -> None:
    trades, _ = files(tmp_path)
    report = tmp_path / "s304.json"
    report.write_text(
        json.dumps(
            {
                "report_version": "s3-04/v2",
                "period": {"start": START.isoformat(), "end": END.isoformat()},
                "start_balance": {"value": "1000", "label": "simulated"},
                "costs": {
                    "x2": {"fills_by_status": {"filled": 3}, "metrics": {}},
                    "x1": {
                        "fills_by_status": {"filled": 3},
                        "metrics": {
                            "net_pnl": "7",
                            "trade_count": 3,
                            "total_fees": "0.4",
                            "expectancy": "2.5",
                            "win_rate": "0.5",
                        },
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "out"
    args = [*argv(trades, report), "--paper-slippage", "3", "--backtest-slippage", "2"]
    assert module.main(args, out) == 0
    slippage = json.loads((out / "week-01.json").read_bytes())["comparison"]["metrics"]["slippage"]
    assert (slippage["deviation"], slippage["status"]) == ("1.5", "met")


@pytest.mark.parametrize(
    ("changes", "rows", "match"),
    [
        ({"--name": "Week 1"}, None, "--name must match"),
        ({"--start": "2027-01-04T00:00:00"}, None, "ISO-8601 in UTC"),
        ({"--start-balance": "0"}, None, "--start-balance must be > 0"),
        ({"--start-balance": "x"}, None, "not a number"),
        ({"--unhandled-errors": "-1"}, None, "non-negative integer"),
        ({"--unhandled-errors": "1.0"}, None, "non-negative integer"),
        ({}, with_(1, label="live"), "line 2: label is not simulated"),
        ({"--end": "2027-01-12T00:00:00Z"}, None, "windows differ"),
    ],
)
def test_cli_refusals_write_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, str],
    rows: list[dict[str, Any]] | None,
    match: str,
) -> None:
    trades, backtest = files(tmp_path, rows if rows is not None else TRADES)
    out = tmp_path / "out"
    assert module.main(argv(trades, backtest, **changes), out) == 2
    assert match in capsys.readouterr().err
    assert not out.exists()


def test_cli_refuses_an_unreadable_or_incomplete_export(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trades, backtest = files(tmp_path)
    out = tmp_path / "out"
    assert module.main(argv(tmp_path / "missing.jsonl", backtest), out) == 2
    assert "cannot read the trade export (FileNotFoundError)" in capsys.readouterr().err
    trades.write_text(lines(TRADES)[0], encoding="utf-8")
    assert module.main(argv(trades, backtest), out) == 2
    assert "last line is incomplete" in capsys.readouterr().err
    assert not out.exists()


def test_cli_accepts_an_empty_export(tmp_path: Path) -> None:
    trades, backtest = files(tmp_path, [])
    assert trades.read_text(encoding="utf-8") == ""
    out = tmp_path / "out"
    assert module.main(argv(trades, backtest), out) == 0
    report = json.loads((out / "week-01.json").read_bytes())
    assert report["trades"]["value"] == "0"


def test_the_window_points_cover_a_window_that_starts_mid_day() -> None:
    start = datetime(2027, 1, 4, 12, tzinfo=UTC)
    end = start + timedelta(days=1)
    rows = with_(0, open_time="2027-01-04T12:00:00Z", close_time="2027-01-04T14:00:00Z")[:1]
    report = build(
        inputs(
            rows=[],
            trades=parse_export(lines(rows), start, end),
            start=start,
            end=end,
            backtest=Summary(
                start=start,
                end=end,
                start_balance=D("1000"),
                net_pnl=D("1"),
                trade_count=1,
                total_fees=D("0.17"),
                expectancy=D("1"),
                win_rate=D("1"),
                slippage=None,
            ),
        )
    )
    assert report["metrics"]["net_pnl"]["value"] == "0.830"  # 85.000 - 84.000 - 0.17
