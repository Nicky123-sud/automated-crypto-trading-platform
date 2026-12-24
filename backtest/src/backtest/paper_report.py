"""The weekly paper-trading report, built from a trade-export file (S6-09 Part A, FR-18, NEW-2).

Part A builds the report the S6-09 paper run must produce; it runs nothing. There is no real paper
run yet (Part B, after S6-02 to S6-08), so the tests use synthetic fixtures only.

**Input 1: the paper trade export** (format ``paper-trades/v1``; also in
``docs/research/PAPER_TRADE_EXPORT.md``). UTF-8 JSON lines, one closed round-trip trade per line,
every field required and no other field allowed::

    {"pair": "BTC/USDT", "side": "long", "open_time": "2027-01-04T10:00:00Z",
     "close_time": "2027-01-04T14:00:00Z", "quantity": "0.002", "open_price": "42000.00",
     "close_price": "42500.00", "fee": "0.17", "label": "simulated"}

- ``pair``: BTC/USDT, ETH/USDT or BNB/USDT (A30). ``side``: ``long`` (spot only; no shorts in v1).
- ``open_time``, ``close_time``: ISO-8601 in UTC (``Z`` or ``+00:00``), inside the report window
  (``start <= open_time <= close_time <= end``).
- ``quantity``, ``open_price``, ``close_price`` (> 0) and ``fee`` (>= 0, quote currency, both legs):
  Decimal strings. A JSON number is refused, never converted.
- ``label``: exactly ``simulated`` (A40). Any other label is refused.

A trade's net P&L is ``(close_price - open_price) * quantity - fee``. Any refusal names the line and
the reason (:class:`ExportError`), and no report is written.

**Input 2:** the report window, the simulated starting balance, and the count of unhandled errors
from the run's log summary (target: zero). **Input 3:** the comparison (S7-01 Part A,
:mod:`backtest.paper_compare`) against a named backtest over the same window, with every tolerance
a required argument.

**Output** (only under ``backtest/.private/``, git-ignored, A32): ``<name>.json`` and
``<name>.md``. Metrics come from ``tradecore.metrics`` over a daily equity curve (one point at the
window start and at each UTC day boundary inside it, and the window end). Every value is labelled
``SIMULATED``; a metric that cannot be computed reads ``unavailable``, and a window without trades
reports every metric unavailable rather than zeros. No clock: the same inputs give the same bytes.

    uv run python -m backtest.paper_report --trades paper.jsonl \\
        --start 2027-01-04T00:00:00Z --end 2027-01-11T00:00:00Z --start-balance 1000 \\
        --unhandled-errors 0 --backtest <run>.json --name week-01 --tol-net-return ... (all six)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from backtest.paper_compare import (
    PRIVATE_DIR,
    RELATIVE,
    ComparisonError,
    Summary,
    Tolerances,
    backtest_side,
    compare,
    load_json,
    to_data,
)
from tradecore.metrics import Metrics, Trade, compute_metrics
from tradecore.money import MoneyError, to_decimal

__all__ = [
    "EXPORT_FORMAT",
    "LABEL",
    "REPORT_VERSION",
    "ExportError",
    "PaperTrade",
    "ReportError",
    "build",
    "main",
    "parse_export",
    "to_json",
    "to_markdown",
]

EXPORT_FORMAT: Final = "paper-trades/v1"
REPORT_VERSION: Final = "s6-09a/v1"
LABEL: Final = "SIMULATED"
UNAVAILABLE: Final = "unavailable"
EXPORT_LABEL: Final = "simulated"
PAIRS: Final = frozenset({"BTC/USDT", "ETH/USDT", "BNB/USDT"})
SIDES: Final = frozenset({"long"})
FIELDS: Final = (
    "pair",
    "side",
    "open_time",
    "close_time",
    "quantity",
    "open_price",
    "close_price",
    "fee",
    "label",
)
UNHANDLED_ERROR_TARGET: Final = 0
DAYS_PER_YEAR: Final = 365
_NAME: Final = re.compile(r"\A[a-z0-9][a-z0-9._-]{0,63}\Z")
_UTC_SUFFIXES: Final = ("Z", "+00:00")


class ReportError(ValueError):
    """Inputs the report refuses (a named reason; nothing is written)."""


class ExportError(ReportError):
    """One line of the trade export is refused: ``line <n>: <reason>``."""

    def __init__(self, line: int, reason: str) -> None:
        super().__init__(f"line {line}: {reason}")
        self.line = line
        self.reason = reason


@dataclass(frozen=True)
class PaperTrade:
    pair: str
    side: str
    open_time: datetime
    close_time: datetime
    quantity: Decimal
    open_price: Decimal
    close_price: Decimal
    fee: Decimal

    def as_trade(self) -> Trade:
        """The ``tradecore.metrics`` trade: notionals at both legs, net P&L after the fee."""
        entry = self.open_price * self.quantity
        exit_ = self.close_price * self.quantity
        return Trade(
            self.open_time, self.close_time, entry, exit_, self.fee, exit_ - entry - self.fee
        )


def utc_time(value: object) -> datetime | None:
    """An ISO-8601 time in UTC (``Z`` or ``+00:00``), else None."""
    if not isinstance(value, str) or not value.endswith(_UTC_SUFFIXES):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.utcoffset() == timedelta(0) else None


def _number(raw: Mapping[str, Any], name: str, line: int, *, positive: bool) -> Decimal:
    value = raw[name]
    if not isinstance(value, str):
        raise ExportError(line, f"{name} is not a decimal string")
    try:
        number = to_decimal(value, name=name)
    except MoneyError:
        raise ExportError(line, f"{name} is not a decimal number") from None
    if (positive and number <= 0) or number < 0:
        raise ExportError(line, f"{name} is out of range")
    return number


def _trade(raw: object, line: int, start: datetime, end: datetime) -> PaperTrade:
    if not isinstance(raw, dict):
        raise ExportError(line, "not a JSON object")
    missing = [name for name in FIELDS if name not in raw]
    if missing:
        raise ExportError(line, f"missing field {missing[0]}")
    if set(raw) != set(FIELDS):
        raise ExportError(line, "unknown field")
    if raw["label"] != EXPORT_LABEL:
        raise ExportError(line, "label is not simulated")
    if raw["pair"] not in PAIRS:
        raise ExportError(line, "pair is not BTC/USDT, ETH/USDT or BNB/USDT")
    if raw["side"] not in SIDES:
        raise ExportError(line, "side is not long")
    opened, closed = utc_time(raw["open_time"]), utc_time(raw["close_time"])
    if opened is None or closed is None:
        raise ExportError(line, "a time is not ISO-8601 in UTC")
    if closed < opened:
        raise ExportError(line, "close_time is before open_time")
    if opened < start or closed > end:
        raise ExportError(line, "a time is outside the report window")
    return PaperTrade(
        pair=raw["pair"],
        side=raw["side"],
        open_time=opened,
        close_time=closed,
        quantity=_number(raw, "quantity", line, positive=True),
        open_price=_number(raw, "open_price", line, positive=True),
        close_price=_number(raw, "close_price", line, positive=True),
        fee=_number(raw, "fee", line, positive=False),
    )


def parse_export(lines: Iterable[str], start: datetime, end: datetime) -> list[PaperTrade]:
    """Every line one trade (an empty export is no trades); any refusal stops the whole file."""

    def no_floats(_: str) -> Decimal:
        raise ValueError("float")

    trades = []
    for number, text in enumerate(lines, start=1):
        try:
            raw = json.loads(text, parse_float=no_floats)
        except ValueError as exc:
            reason = "a JSON number is refused; use a string" if str(exc) == "float" else "not JSON"
            raise ExportError(number, reason) from None
        trades.append(_trade(raw, number, start, end))
    return trades


# The report --------------------------------------------------------------------------------------


def _equity(
    trades: Sequence[PaperTrade], start: datetime, end: datetime, balance: Decimal
) -> list[Decimal]:
    """Realised equity at the window start, each UTC midnight inside it, and the window end."""
    points = [start]
    day = start.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    while day < end:
        points.append(day)
        day += timedelta(days=1)
    points.append(end)
    curve = []
    for at in points:
        realised = sum((t.as_trade().net_pnl for t in trades if t.close_time <= at), Decimal(0))
        curve.append(balance + realised)
    return curve


def _metrics(
    trades: Sequence[PaperTrade], start: datetime, end: datetime, balance: Decimal
) -> Metrics:
    try:
        return compute_metrics(
            equity=_equity(trades, start, end, balance),
            trades=[t.as_trade() for t in trades],
            periods_per_year=DAYS_PER_YEAR,
            period_start=start,
            period_end=end,
        )
    except MoneyError as exc:
        raise ReportError(f"metrics cannot be computed: {exc}") from None


def _value(value: Decimal | int | None) -> dict[str, Any]:
    if value is None:
        return {"value": None, "label": UNAVAILABLE}
    text = str(value) if isinstance(value, int) else format(value, "f")
    return {"value": text, "label": LABEL}


@dataclass(frozen=True)
class Inputs:
    trades: list[PaperTrade]
    start: datetime
    end: datetime
    start_balance: Decimal
    unhandled_errors: int
    backtest: Summary
    backtest_name: str
    tolerances: Tolerances
    paper_slippage: Decimal | None


def build(inputs: Inputs) -> dict[str, Any]:
    """The report as plain data (strings, no clock)."""
    if inputs.end <= inputs.start:
        raise ReportError("the window ends before it starts")
    if type(inputs.unhandled_errors) is not int or inputs.unhandled_errors < 0:
        raise ReportError("the unhandled-error count must be a non-negative integer")
    metrics = _metrics(inputs.trades, inputs.start, inputs.end, inputs.start_balance)
    shown = {
        name: _value(None if not inputs.trades else value)
        for name, value in asdict(metrics).items()
    }
    paper = Summary.from_metrics(
        metrics,
        start=inputs.start,
        end=inputs.end,
        start_balance=inputs.start_balance,
        slippage=inputs.paper_slippage,
    )
    comparison = compare(paper, inputs.backtest, inputs.tolerances)
    errors = inputs.unhandled_errors
    return {
        "report_version": REPORT_VERSION,
        "export_format": EXPORT_FORMAT,
        "label": LABEL,
        "window": {"start": inputs.start.isoformat(), "end": inputs.end.isoformat()},
        "start_balance": {"value": format(inputs.start_balance, "f"), "label": LABEL},
        "trades": {"value": str(len(inputs.trades)), "label": LABEL},
        "metrics": shown,
        "comparison": to_data(comparison, backtest_name=inputs.backtest_name),
        "unhandled_errors": {
            "count": str(errors),
            "target": str(UNHANDLED_ERROR_TARGET),
            "status": "met" if errors == UNHANDLED_ERROR_TARGET else "not_met",
            "label": LABEL,
        },
        "note": "dry-run results; never permission for live trading",
    }


def to_json(report: Mapping[str, Any]) -> bytes:
    return json.dumps(report, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"


def to_markdown(report: Mapping[str, Any]) -> str:
    window = report["window"]
    comparison = report["comparison"]
    errors = report["unhandled_errors"]
    lines = [
        f"# Weekly paper report ({LABEL})",
        "",
        f"- Window: {window['start']} to {window['end']}",
        f"- Starting balance: {report['start_balance']['value']} USDT"
        f" ({LABEL}, not a real balance)",
        f"- Closed trades: {report['trades']['value']}",
        f"- Unhandled errors: {errors['count']} (target {errors['target']}): "
        f"**{errors['status'].upper()}**",
        f"- Versus backtest `{comparison['backtest']}`: **{comparison['overall']}**"
        " (not a gate assessment)",
        f"- {report['note'].capitalize()}.",
        "",
        "## Metrics",
        "",
        "| Metric | Value | Label |",
        "|---|---|---|",
    ]
    for name, item in report["metrics"].items():
        lines.append(f"| {name} | {item['value'] or UNAVAILABLE} | {item['label']} |")
    lines += [
        "",
        "## Paper versus backtest",
        "",
        "| Metric | Paper | Backtest | Deviation | Tolerance | Status |",
        "|---|---|---|---|---|---|",
    ]
    for name, item in comparison["metrics"].items():
        cells = [item[k] or UNAVAILABLE for k in ("paper", "backtest", "deviation", "tolerance")]
        lines.append(f"| {name} | {' | '.join(cells)} | {item['status'].upper()} |")
    return "\n".join(lines) + "\n"


# Command line ------------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m backtest.paper_report",
        description="Build the weekly paper report from a trade export (S6-09 Part A).",
    )
    for flag in ("--trades", "--backtest"):
        parser.add_argument(flag, type=Path, required=True)
    for flag in ("--start", "--end", "--start-balance", "--unhandled-errors", "--name"):
        parser.add_argument(flag, required=True)
    parser.add_argument("--paper-slippage", help="observed slippage (same unit as the model)")
    parser.add_argument("--backtest-slippage", help="the model's slippage, for an S3-04 report")
    for name in (*RELATIVE, "slippage_ratio"):
        parser.add_argument(f"--tol-{name.replace('_', '-')}", dest=name, required=True)
    return parser


def _decimal(value: str | None, name: str) -> Decimal | None:
    return None if value is None else _required(value, name)


def _required(value: str, name: str) -> Decimal:
    try:
        return to_decimal(value, name=name)
    except MoneyError as exc:
        raise ReportError(str(exc)) from None


def _window(args: argparse.Namespace) -> tuple[datetime, datetime]:
    start, end = utc_time(args.start), utc_time(args.end)
    if start is None or end is None:
        raise ReportError("--start and --end must be ISO-8601 in UTC")
    return start, end


def _inputs(args: argparse.Namespace) -> Inputs:
    if not _NAME.match(args.name):
        raise ReportError("--name must match [a-z0-9][a-z0-9._-]{0,63}")
    start, end = _window(args)
    balance = _decimal(args.start_balance, "start_balance")
    if balance is None or balance <= 0:
        raise ReportError("--start-balance must be > 0")
    if not args.unhandled_errors.isascii() or not args.unhandled_errors.isdigit():
        raise ReportError("--unhandled-errors must be a non-negative integer")
    try:
        text = args.trades.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ReportError(f"cannot read the trade export ({type(exc).__name__})") from None
    if text and not text.endswith("\n"):
        raise ReportError("the trade export's last line is incomplete")
    trades = parse_export(text.split("\n")[:-1] if text else [], start, end)
    tolerances = Tolerances(
        **{name: _required(getattr(args, name), name) for name in (*RELATIVE, "slippage_ratio")}
    )
    model = _decimal(args.backtest_slippage, "backtest slippage")
    return Inputs(
        trades=trades,
        start=start,
        end=end,
        start_balance=balance,
        unhandled_errors=int(args.unhandled_errors),
        backtest=backtest_side(load_json(args.backtest), model),
        backtest_name=args.backtest.stem,
        tolerances=tolerances,
        paper_slippage=_decimal(args.paper_slippage, "paper slippage"),
    )


def run(argv: Sequence[str] | None, out_dir: Path = PRIVATE_DIR) -> Path:
    """Build and write ``<name>.json`` and ``<name>.md``; returns the JSON path."""
    args = _parser().parse_args(argv)
    report = build(_inputs(args))
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{args.name}.json"
    path.write_bytes(to_json(report))
    (out_dir / f"{args.name}.md").write_text(to_markdown(report), encoding="utf-8", newline="\n")
    return path


def main(argv: Sequence[str] | None = None, out_dir: Path = PRIVATE_DIR) -> int:
    """Exit 0: written. Exit 2: refused (the reason on stderr; nothing written)."""
    try:
        path = run(argv, out_dir)
    except (ReportError, ComparisonError) as exc:
        sys.stderr.write(f"paper_report: refused: {exc}\n")
        return 2
    sys.stdout.write(f"paper_report: written {path.name} (private, {LABEL})\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
