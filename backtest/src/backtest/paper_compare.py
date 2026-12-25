"""Paper versus backtest over one window, against tolerances the caller supplies (S7-01 Part A).

Part A is the comparison tool only. It produces no gate verdict (G3 is the owner's), runs no
backtest and re-fits nothing (both are Part B, after the S6-09 paper run).

Each side is a :class:`Summary` of one result set over one window. The paper side normally comes
from ``tradecore.metrics`` over the paper trades (:meth:`Summary.from_metrics`); the backtest side
from an S3-04 report's metrics at 1x costs (:meth:`Summary.from_report`). The metrics themselves
are never recomputed here.

What is compared, and how (``deviation`` is what the tolerance bounds; equal to the tolerance is
met):

- ``net_return``, ``trade_count``, ``total_fees``, ``expectancy`` (mean net P&L per trade) and
  ``win_rate`` (with the others, never alone): the relative deviation ``|paper - backtest| /
  |backtest|``. A backtest value of zero, or a metric either side cannot compute, is
  ``unavailable``: never met, never guessed.
- ``slippage``: the ratio ``observed / modelled`` of the paper run's observed slippage to the
  backtest model's, in the same unit (for example basis points). Either side missing, or a model
  slippage of zero, is ``unavailable``.

The tolerances are **required, with no default** (:class:`Tolerances`): O11 is still the owner's
decision, and the proposal (net return within 30%, slippage within 2x) is not built in.

Money is ``Decimal`` throughout; a float anywhere is refused (NEW-6). The two windows must be
identical. The JSON output has sorted keys and no clock, so the same inputs give the same bytes.

Command line (output only under ``backtest/.private/``, git-ignored, A32)::

    uv run python -m backtest.paper_compare --paper paper.json --backtest report.json \\
        --name week-01 --tol-net-return 0.30 --tol-trade-count 0.30 --tol-total-fees 0.30 \\
        --tol-expectancy 0.30 --tol-win-rate 0.30 --tol-slippage-ratio 2

``--paper`` is a summary file (:data:`SUMMARY_VERSION`, the fields of :class:`Summary` as strings);
``--backtest`` is an S3-04 report (``report_version`` ``s3-04/v2``) or a summary file. A report with
an order left out because it could not be charged (``no_data``) is refused, with the count. A
summary file has no such count: whoever writes one from a backtest must have checked it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from datetime import datetime
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any, Final, Literal

from backtest.g1 import uncharged
from backtest.report import REPORT_VERSION  # v1 charged slippage by candle size: refused
from tradecore.metrics import Metrics
from tradecore.money import MoneyError, to_decimal

__all__ = [
    "COMPARISON_VERSION",
    "LABEL",
    "PRIVATE_DIR",
    "SUMMARY_VERSION",
    "Comparison",
    "ComparisonError",
    "MetricComparison",
    "Summary",
    "Tolerances",
    "backtest_side",
    "compare",
    "load_json",
    "main",
    "to_json",
    "to_markdown",
]

COMPARISON_VERSION: Final = "s7-01a/v1"
SUMMARY_VERSION: Final = "result-summary/v1"
LABEL: Final = "simulated"  # both sides are simulated (A40): a backtest and a dry-run paper run
PRIVATE_DIR: Final = Path(__file__).resolve().parents[2] / ".private"
PRECISION: Final = 34
_NAME: Final = re.compile(r"\A[a-z0-9][a-z0-9._-]{0,63}\Z")

Status = Literal["met", "not_met", "unavailable"]
_NULLABLE: Final = frozenset({"expectancy", "win_rate", "slippage"})
RELATIVE: Final = ("net_return", "trade_count", "total_fees", "expectancy", "win_rate")


class ComparisonError(ValueError):
    """Inputs that cannot be compared honestly (a named reason; nothing is written)."""


def _decimal(value: object, name: str) -> Decimal:
    try:
        return to_decimal(value, name=name)  # type: ignore[arg-type]
    except MoneyError as exc:
        raise ComparisonError(str(exc)) from None


def _optional(value: object, name: str) -> Decimal | None:
    return None if value is None else _decimal(value, name)


def _aware(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ComparisonError(f"{name} must be timezone-aware")
    return value


@dataclass(frozen=True)
class Tolerances:
    """Every tolerance is required. Relative ones are fractions (0.30 = 30%); slippage a ratio."""

    net_return: Decimal
    trade_count: Decimal
    total_fees: Decimal
    expectancy: Decimal
    win_rate: Decimal
    slippage_ratio: Decimal

    def __post_init__(self) -> None:
        for item in fields(self):
            value = _decimal(getattr(self, item.name), f"tolerance {item.name}")
            if value < 0 or (item.name == "slippage_ratio" and value == 0):
                raise ComparisonError(f"tolerance {item.name} is out of range")
            object.__setattr__(self, item.name, value)


@dataclass(frozen=True)
class Summary:
    """One result set over one window: what the comparison needs, nothing more."""

    start: datetime
    end: datetime
    start_balance: Decimal
    net_pnl: Decimal
    trade_count: int
    total_fees: Decimal
    expectancy: Decimal | None
    win_rate: Decimal | None
    slippage: Decimal | None  # observed (paper) or modelled (backtest); None: not known

    def __post_init__(self) -> None:
        _aware(self.start, "start")
        _aware(self.end, "end")
        if self.end <= self.start:
            raise ComparisonError("the window ends before it starts")
        if _decimal(self.start_balance, "start_balance") <= 0:
            raise ComparisonError("start_balance must be > 0")
        if type(self.trade_count) is not int or self.trade_count < 0:
            raise ComparisonError("trade_count must be a non-negative integer")
        _decimal(self.net_pnl, "net_pnl")
        if _decimal(self.total_fees, "total_fees") < 0:
            raise ComparisonError("total_fees must be >= 0")
        _optional(self.expectancy, "expectancy")
        _optional(self.win_rate, "win_rate")
        if self.slippage is not None and _decimal(self.slippage, "slippage") < 0:
            raise ComparisonError("slippage must be >= 0")

    @classmethod
    def from_metrics(
        cls,
        metrics: Metrics,
        *,
        start: datetime,
        end: datetime,
        start_balance: Decimal,
        slippage: Decimal | None,
    ) -> Summary:
        """From ``tradecore.metrics`` (the paper side, normally)."""
        return cls(
            start=start,
            end=end,
            start_balance=start_balance,
            net_pnl=metrics.net_pnl,
            trade_count=metrics.trade_count,
            total_fees=metrics.total_fees,
            expectancy=metrics.expectancy,
            win_rate=metrics.win_rate,
            slippage=slippage,
        )

    @classmethod
    def from_report(cls, report: Mapping[str, Any], *, slippage: Decimal | None) -> Summary:
        """From an S3-04 report's metrics at 1x costs (the backtest side)."""
        if report.get("report_version") != REPORT_VERSION:
            raise ComparisonError("not an S3-04 report (report_version)")
        if left_out := uncharged(report):
            raise ComparisonError("; ".join(left_out))
        try:
            metrics = report["costs"]["x1"]["metrics"]
            return cls(
                start=_time(report["period"]["start"], "period start"),
                end=_time(report["period"]["end"], "period end"),
                start_balance=_decimal(report["start_balance"]["value"], "start_balance"),
                net_pnl=_decimal(metrics["net_pnl"], "net_pnl"),
                trade_count=metrics["trade_count"],
                total_fees=_decimal(metrics["total_fees"], "total_fees"),
                expectancy=_optional(metrics["expectancy"], "expectancy"),
                win_rate=_optional(metrics["win_rate"], "win_rate"),
                slippage=slippage,
            )
        except (KeyError, TypeError):
            raise ComparisonError("the S3-04 report lacks a required field") from None

    @classmethod
    def from_file_data(cls, data: Mapping[str, Any]) -> Summary:
        """From a summary file (:data:`SUMMARY_VERSION`); every number is a string."""
        if data.get("summary_version") != SUMMARY_VERSION:
            raise ComparisonError("not a result summary (summary_version)")
        expected = {"summary_version", *(item.name for item in fields(cls))}
        if set(data) != expected:
            raise ComparisonError("the summary's fields are not exactly the documented ones")
        for name in (
            "start_balance",
            "net_pnl",
            "total_fees",
            "expectancy",
            "win_rate",
            "slippage",
        ):
            if not (isinstance(data[name], str) or (data[name] is None and name in _NULLABLE)):
                raise ComparisonError(f"{name} must be a decimal string")
        count = data["trade_count"]
        if not isinstance(count, str) or not count.isascii() or not count.isdigit():
            raise ComparisonError("trade_count must be a string of digits")
        return cls(
            start=_time(data["start"], "start"),
            end=_time(data["end"], "end"),
            start_balance=_decimal(data["start_balance"], "start_balance"),
            net_pnl=_decimal(data["net_pnl"], "net_pnl"),
            trade_count=int(count),
            total_fees=_decimal(data["total_fees"], "total_fees"),
            expectancy=_optional(data["expectancy"], "expectancy"),
            win_rate=_optional(data["win_rate"], "win_rate"),
            slippage=_optional(data["slippage"], "slippage"),
        )

    def net_return(self) -> Decimal:
        with localcontext() as ctx:
            ctx.prec = PRECISION
            return self.net_pnl / self.start_balance


def _time(value: object, name: str) -> datetime:
    if not isinstance(value, str):
        raise ComparisonError(f"{name} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise ComparisonError(f"{name} is not an ISO-8601 time") from None
    return _aware(parsed, name)


@dataclass(frozen=True)
class MetricComparison:
    name: str
    paper: Decimal | None
    backtest: Decimal | None
    deviation: Decimal | None  # relative deviation, or the slippage ratio
    tolerance: Decimal
    status: Status


@dataclass(frozen=True)
class Comparison:
    start: datetime
    end: datetime
    metrics: tuple[MetricComparison, ...]

    @property
    def overall(self) -> Literal["met", "not_met", "incomplete"]:
        """``not_met`` if any tolerance fails; else ``incomplete`` if any is unavailable."""
        statuses = {m.status for m in self.metrics}
        if "not_met" in statuses:
            return "not_met"
        return "incomplete" if "unavailable" in statuses else "met"


def _relative(
    name: str, paper: Decimal | None, backtest: Decimal | None, tolerance: Decimal
) -> MetricComparison:
    if paper is None or backtest is None or backtest == 0:
        return MetricComparison(name, paper, backtest, None, tolerance, "unavailable")
    with localcontext() as ctx:
        ctx.prec = PRECISION
        deviation = abs(paper - backtest) / abs(backtest)
    return MetricComparison(
        name, paper, backtest, deviation, tolerance, "met" if deviation <= tolerance else "not_met"
    )


def _ratio(
    observed: Decimal | None, modelled: Decimal | None, tolerance: Decimal
) -> MetricComparison:
    if observed is None or modelled is None or modelled == 0:
        return MetricComparison("slippage", observed, modelled, None, tolerance, "unavailable")
    with localcontext() as ctx:
        ctx.prec = PRECISION
        ratio = observed / modelled
    status: Status = "met" if ratio <= tolerance else "not_met"
    return MetricComparison("slippage", observed, modelled, ratio, tolerance, status)


def compare(paper: Summary, backtest: Summary, tolerances: Tolerances) -> Comparison:
    """Every metric against its tolerance. The windows must be the same instants."""
    if paper.start != backtest.start or paper.end != backtest.end:
        raise ComparisonError("the paper and backtest windows differ")
    values: dict[str, tuple[Decimal | None, Decimal | None]] = {
        "net_return": (paper.net_return(), backtest.net_return()),
        "trade_count": (Decimal(paper.trade_count), Decimal(backtest.trade_count)),
        "total_fees": (paper.total_fees, backtest.total_fees),
        "expectancy": (paper.expectancy, backtest.expectancy),
        "win_rate": (paper.win_rate, backtest.win_rate),
    }
    rows = [_relative(name, *values[name], getattr(tolerances, name)) for name in RELATIVE]
    rows.append(_ratio(paper.slippage, backtest.slippage, tolerances.slippage_ratio))
    return Comparison(paper.start, paper.end, tuple(rows))


# Output ------------------------------------------------------------------------------------------


def _text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def to_data(comparison: Comparison, *, backtest_name: str) -> dict[str, Any]:
    """Plain data: Decimal strings, no clock. Every value carries the ``simulated`` label."""
    return {
        "comparison_version": COMPARISON_VERSION,
        "label": LABEL,
        "backtest": backtest_name,
        "window": {"start": comparison.start.isoformat(), "end": comparison.end.isoformat()},
        "overall": comparison.overall,
        "metrics": {
            m.name: {
                "paper": _text(m.paper),
                "backtest": _text(m.backtest),
                "deviation": _text(m.deviation),
                "tolerance": _text(m.tolerance),
                "status": m.status,
                "label": LABEL,
            }
            for m in comparison.metrics
        },
        "note": "not a gate assessment; G3 is the owner's decision",
    }


def to_json(comparison: Comparison, *, backtest_name: str) -> bytes:
    data = to_data(comparison, backtest_name=backtest_name)
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"


def to_markdown(comparison: Comparison, *, backtest_name: str) -> str:
    lines = [
        f"# Paper versus backtest ({LABEL.upper()})",
        "",
        f"- Window: {comparison.start.isoformat()} to {comparison.end.isoformat()}",
        f"- Backtest: `{backtest_name}`",
        f"- Overall: **{comparison.overall}** (not a gate assessment; G3 is the owner's decision)",
        "",
        "| Metric | Paper | Backtest | Deviation | Tolerance | Status |",
        "|---|---|---|---|---|---|",
    ]
    for m in comparison.metrics:
        cells = [_text(v) or "unavailable" for v in (m.paper, m.backtest, m.deviation)]
        lines.append(
            f"| {m.name} | {' | '.join(cells)} | {_text(m.tolerance)} | {m.status.upper()} |"
        )
    return "\n".join(lines) + "\n"


# Command line ------------------------------------------------------------------------------------


def load_json(path: Path) -> Mapping[str, Any]:
    """A JSON object from ``path``; a float anywhere in it is refused (NEW-6)."""

    def no_floats(raw: str) -> Decimal:
        raise ComparisonError("a JSON number with a fraction or exponent is refused; use a string")

    try:
        data = json.loads(path.read_text(encoding="utf-8"), parse_float=no_floats)
    except (OSError, UnicodeDecodeError) as exc:
        raise ComparisonError(f"cannot read {path.name} ({type(exc).__name__})") from None
    except json.JSONDecodeError:
        raise ComparisonError(f"{path.name} is not JSON") from None
    if not isinstance(data, dict):
        raise ComparisonError(f"{path.name} is not a JSON object")
    return data


def backtest_side(data: Mapping[str, Any], slippage: Decimal | None) -> Summary:
    """An S3-04 report (with the model's slippage) or a summary file, as a :class:`Summary`."""
    if "report_version" in data:
        return Summary.from_report(data, slippage=slippage)
    summary = Summary.from_file_data(data)
    if slippage is not None:
        raise ComparisonError("--backtest-slippage applies to an S3-04 report only")
    return summary


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m backtest.paper_compare",
        description="Compare a paper run with a backtest over the same window (S7-01 Part A).",
    )
    parser.add_argument("--paper", type=Path, required=True)
    parser.add_argument("--backtest", type=Path, required=True)
    parser.add_argument("--name", required=True, help="output name: [a-z0-9._-], up to 64")
    parser.add_argument("--backtest-slippage", help="the model's slippage, for an S3-04 report")
    for name in (*RELATIVE, "slippage_ratio"):
        parser.add_argument(f"--tol-{name.replace('_', '-')}", dest=name, required=True)
    return parser


def run(argv: Sequence[str] | None, out_dir: Path = PRIVATE_DIR) -> Path:
    """Parse, compare and write ``<name>.json`` and ``<name>.md``; returns the JSON path."""
    args = _parser().parse_args(argv)
    if not _NAME.match(args.name):
        raise ComparisonError("--name must match [a-z0-9][a-z0-9._-]{0,63}")
    tolerances = Tolerances(
        **{name: _tolerance(args, name) for name in (*RELATIVE, "slippage_ratio")}
    )
    paper = Summary.from_file_data(load_json(args.paper))
    model = None if args.backtest_slippage is None else _decimal(args.backtest_slippage, "slippage")
    backtest = backtest_side(load_json(args.backtest), model)
    comparison = compare(paper, backtest, tolerances)
    backtest_name = args.backtest.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{args.name}.json"
    json_path.write_bytes(to_json(comparison, backtest_name=backtest_name))
    (out_dir / f"{args.name}.md").write_text(
        to_markdown(comparison, backtest_name=backtest_name), encoding="utf-8", newline="\n"
    )
    return json_path


def _tolerance(args: argparse.Namespace, name: str) -> Decimal:
    return _decimal(str(getattr(args, name)), f"tolerance {name}")


def main(argv: Sequence[str] | None = None, out_dir: Path = PRIVATE_DIR) -> int:
    """Exit 0: written. Exit 2: refused (the reason on stderr; nothing written)."""
    try:
        path = run(argv, out_dir)
    except ComparisonError as exc:
        sys.stderr.write(f"paper_compare: refused: {exc}\n")
        return 2
    sys.stdout.write(f"paper_compare: written {path.name} (private, {LABEL})\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
