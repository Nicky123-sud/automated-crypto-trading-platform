"""Sideways-rule sensitivity and comparative analysis (#223 Part C, batch 13 step 2).

Evidence for the owner's decision on G1's sideways-period rule. It changes no rule:
``g1.SIDEWAYS_DAYS``, ``g1.SIDEWAYS_BAND`` and ``g1.SIDEWAYS_RULE_STATUS = "proposed"`` stay as they
are, and every recorded G1 verdict stays provisional. For each cell of the grid

    days in :data:`DAYS_GRID` x band in :data:`BAND_GRID`

it reports, from daily closes:

- the number of separate sideways runs (``g1.sideways_runs``) per pair, over the whole history and
  per period;
- the share of days labelled ``sideways``, ``range``, ``trend`` or ``unknown``
  (``regime.classify``);
- whether G1 criterion 1 (data coverage, which includes "a sideways period") passes for each
  period, in **reference mode** (BTC/USDT's closes decide, as the runner does) and per pair;
- comparative, when candidate runs are given (``--candidates``, a JSON file kept outside the
  repository): each candidate's G1 verdict under the cell, and its trades' statistics per regime
  label of that cell (count, win rate, expectancy in R, maximum drawdown %).

Decimal only. Outputs are JSON and CSV written **only outside the repository working tree**; the
CLI refuses a path inside it before writing anything (A32: no result is ever committed). Reason
texts name the rule and counts only, never a close or a metric.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from typing import Any, Final

from backtest import g1, regime
from backtest.report import REPORT_VERSION  # v1 charged slippage by candle size (TD-46)

__all__ = [
    "BAND_GRID",
    "DAYS_GRID",
    "REFERENCE",
    "Cell",
    "OutsideRepositoryError",
    "Period",
    "analyse",
    "cell",
    "label_shares",
    "main",
    "regime_stats",
    "require_outside",
]

DAYS_GRID: Final = (30, 45, 60, 90, 120)
BAND_GRID: Final = tuple(Decimal(b) for b in ("0.10", "0.15", "0.20", "0.25", "0.30"))
REFERENCE: Final = "BTC/USDT"
SHARE_PLACES: Final = Decimal("0.0001")

Closes = Sequence[tuple[date, Decimal]]


class OutsideRepositoryError(ValueError):
    """The output directory is inside the repository working tree (A32)."""


@dataclass(frozen=True)
class Period:
    """A backtest period, ``start`` inclusive, ``end`` exclusive (as G1 reads a report)."""

    start: date
    end: date

    def key(self) -> str:
        return f"{self.start.isoformat()}..{self.end.isoformat()}"


@dataclass(frozen=True)
class Cell:
    days: int
    band: Decimal

    def key(self) -> str:
        return f"{self.days}d_{self.band}"


def _within(closes: Closes, period: Period) -> list[tuple[date, Decimal]]:
    return [(d, c) for d, c in closes if period.start <= d < period.end]


def label_shares(labels: Sequence[str]) -> dict[str, str]:
    """Each regime's share of the days, as a 4-place Decimal string (no float)."""
    total = len(labels)
    shares: dict[str, str] = {}
    for name in regime.REGIMES:
        count = sum(1 for label in labels if label == name)
        share = Decimal(count) / Decimal(total) if total else Decimal(0)
        shares[name] = str(share.quantize(SHARE_PLACES, rounding=ROUND_HALF_EVEN))
    return shares


def cell(
    closes_by_pair: Mapping[str, Closes], periods: Sequence[Period], at: Cell
) -> dict[str, Any]:
    """Everything one grid cell reports, from daily closes (sorted by day)."""
    pairs: dict[str, Any] = {}
    for pair, closes in sorted(closes_by_pair.items()):
        labels = regime.classify(closes, days=at.days, band=at.band)
        pairs[pair] = {
            "runs": g1.sideways_runs(closes, days=at.days, band=at.band),
            "label_shares": label_shares(labels),
            "periods": {
                p.key(): {
                    "runs": g1.sideways_runs(_within(closes, p), days=at.days, band=at.band),
                    "criterion_1": g1.data_coverage(
                        p.start, p.end, _within(closes, p), days=at.days, band=at.band
                    )[0],
                }
                for p in periods
            },
        }
    reference = pairs.get(REFERENCE)
    return {
        "days": at.days,
        "band": str(at.band),
        "reference": None
        if reference is None
        else {key: value["criterion_1"] for key, value in reference["periods"].items()},
        "pairs": pairs,
    }


def _max_drawdown_pct(returns_pct: Iterable[Decimal]) -> Decimal:
    """Largest peak-to-trough fall of the compounded equity, in percent (Decimal)."""
    equity, peak, worst = Decimal(1), Decimal(1), Decimal(0)
    for change in returns_pct:
        equity *= Decimal(1) + change / Decimal(100)
        peak = max(peak, equity)
        worst = max(worst, (peak - equity) / peak * Decimal(100))
    return worst


DRAWDOWN_METRIC: Final = "sequential per-regime trade drawdown"
R_UNAVAILABLE: Final = "R unavailable"


def regime_stats(
    trades: Sequence[Mapping[str, str | None]], labels_by_day: Mapping[date, str]
) -> dict[str, dict[str, str]]:
    """Per regime label of the entry day: count, win rate, expectancy in R, and the
    sequential per-regime trade drawdown %.

    Each trade is ``{"entry_day": "YYYY-MM-DD", "r": "<Decimal>" | None, "return_pct":
    "<Decimal>"}``. Trades are taken in entry-day order, so the drawdown is the compounded
    equity of that regime's trades one after another (not a portfolio drawdown). A trade whose R
    was not recorded (``"r": None``) is counted, and the regime's win rate and expectancy are
    "R unavailable": R is never derived from an assumed stop."""
    ordered = sorted(trades, key=lambda t: date.fromisoformat(str(t["entry_day"])))
    grouped: dict[str, list[tuple[Decimal | None, Decimal]]] = {n: [] for n in regime.REGIMES}
    for trade in ordered:
        label = labels_by_day.get(date.fromisoformat(str(trade["entry_day"])), "unknown")
        r = trade["r"]
        grouped.setdefault(label, []).append(
            (None if r is None else Decimal(r), Decimal(str(trade["return_pct"])))
        )
    out: dict[str, dict[str, str]] = {}
    for label, rows in grouped.items():
        count = len(rows)
        known = [r for r, _ in rows if r is not None]
        r_known = count > 0 and len(known) == count
        out[label] = {
            "count": str(count),
            "win_rate": (
                str((Decimal(sum(1 for r in known if r > 0)) / count).quantize(SHARE_PLACES))
                if r_known
                else ("n/a" if not count else R_UNAVAILABLE)
            ),
            "expectancy_r": (
                str((sum(known, Decimal(0)) / count).quantize(SHARE_PLACES))
                if r_known
                else ("n/a" if not count else R_UNAVAILABLE)
            ),
            "drawdown_metric": DRAWDOWN_METRIC,
            "max_drawdown_pct": str(_max_drawdown_pct(p for _, p in rows).quantize(SHARE_PLACES)),
        }
    return out


def load_candidates(text: str) -> list[dict[str, Any]]:
    """The ``--candidates`` file: numbers must be strings (exact Decimal), or ``null`` for an
    unrecorded R; a JSON number anywhere is refused, never read as a float."""

    def refuse(raw: str) -> Decimal:
        raise ValueError(f"--candidates: write numbers as strings, not {raw}")

    data = json.loads(text, parse_float=refuse, parse_int=refuse)
    if not isinstance(data, list):
        raise ValueError("--candidates: a JSON list of {name, report, trades}")
    for candidate in data:
        trades = candidate.get("trades", []) if isinstance(candidate, dict) else None
        if not isinstance(trades, list):
            raise ValueError("--candidates: each candidate needs a list of trades")
        for trade in trades:
            if not isinstance(trade, dict) or not isinstance(trade.get("entry_day"), str):
                raise ValueError("--candidates: each trade needs an entry_day string")
            if not isinstance(trade.get("return_pct"), str):
                raise ValueError("--candidates: return_pct must be a string")
            if trade.get("r") is not None and not isinstance(trade["r"], str):
                raise ValueError("--candidates: r must be a string or null")
    return data


def _comparative(
    candidates: Sequence[Mapping[str, Any]], reference: Closes, at: Cell
) -> dict[str, Any]:
    labels = regime.classify(reference, days=at.days, band=at.band)
    by_day = {d: label for (d, _), label in zip(reference, labels, strict=True)}
    out: dict[str, Any] = {}
    for candidate in candidates:
        if candidate["report"].get("report_version") != REPORT_VERSION:
            raise ValueError(f"--candidates: a report must be {REPORT_VERSION}; run it again")
        verdict = g1.g1(candidate["report"], reference, days=at.days, band=at.band)
        out[str(candidate["name"])] = {
            "g1_verdict": verdict["verdict"],
            "data_coverage": verdict["criteria"].get("data_coverage"),
            "by_regime": regime_stats(candidate.get("trades", []), by_day),
        }
    return out


def analyse(
    closes_by_pair: Mapping[str, Closes],
    periods: Sequence[Period],
    candidates: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """The whole grid; ``candidates`` adds the comparative part (skipped, and said so, if none)."""
    reference = closes_by_pair.get(REFERENCE, [])
    cells = []
    for days in DAYS_GRID:
        for band in BAND_GRID:
            at = Cell(days, band)
            summary = cell(closes_by_pair, periods, at)
            summary["comparative"] = (
                _comparative(candidates, reference, at) if candidates and reference else None
            )
            cells.append(summary)
    return {
        "rule_in_force": {
            "days": g1.SIDEWAYS_DAYS,
            "band": str(g1.SIDEWAYS_BAND),
            "status": g1.SIDEWAYS_RULE_STATUS,
        },
        "periods": [p.key() for p in periods],
        "comparative": "included"
        if candidates and reference
        else "skipped: no candidate runs given",
        "cells": cells,
    }


# CLI ----------------------------------------------------------------------------------------------


def _repository_root(start: Path) -> Path | None:
    """The nearest folder at or above ``start`` holding ``.git`` (a folder, or a worktree's
    file); None outside any working tree. No process is started."""
    for folder in (start.resolve(), *start.resolve().parents):
        if (folder / ".git").exists():
            return folder
    return None


def require_outside(out: Path, repository: Path | None = None) -> Path:
    """``out`` resolved, or :class:`OutsideRepositoryError` if it lies inside the repository."""
    root = repository or _repository_root(Path(__file__).parent) or Path(__file__).parents[3]
    target = out.resolve()
    if target == root.resolve() or root.resolve() in target.parents:
        raise OutsideRepositoryError("write results outside the repository (A32)")
    return target


def _read_closes(path: Path) -> list[tuple[date, Decimal]]:
    """``day,close`` rows (a header line is allowed); sorted by day."""
    rows: list[tuple[date, Decimal]] = []
    with path.open(encoding="utf-8", newline="") as handle:
        for record in csv.reader(handle):
            if not record or record[0] == "day":
                continue
            rows.append((date.fromisoformat(record[0]), Decimal(record[1])))
    return sorted(rows)


def _matrix_rows(result: Mapping[str, Any]) -> list[list[str]]:
    rows = [["days", "band", "pair", "runs", "period", "period_runs", "criterion_1"]]
    for summary in result["cells"]:
        for pair, data in summary["pairs"].items():
            for period, values in data["periods"].items():
                rows.append(
                    [
                        str(summary["days"]),
                        summary["band"],
                        pair,
                        str(data["runs"]),
                        period,
                        str(values["runs"]),
                        "pass" if values["criterion_1"] else "fail",
                    ]
                )
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--closes", type=Path, required=True, help="directory of <BASE>_<QUOTE>.csv"
    )
    parser.add_argument("--out", type=Path, required=True, help="a directory outside the repo")
    parser.add_argument("--period", action="append", default=[], help="YYYY-MM-DD:YYYY-MM-DD")
    parser.add_argument("--candidates", type=Path, help="JSON list of {name, report, trades}")
    args = parser.parse_args(argv)
    try:
        out = require_outside(args.out)
    except OutsideRepositoryError as refused:
        sys.stderr.write(f"refused: {refused}\n")
        return 2
    closes = {
        path.stem.replace("_", "/"): _read_closes(path)
        for path in sorted(args.closes.glob("*.csv"))
    }
    periods = [
        Period(date.fromisoformat(a), date.fromisoformat(b))
        for a, b in (text.split(":") for text in args.period)
    ]
    candidates = (
        load_candidates(args.candidates.read_text(encoding="utf-8")) if args.candidates else []
    )
    result = analyse(closes, periods, candidates)
    out.mkdir(parents=True, exist_ok=True)
    (out / "sideways_sensitivity.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    with (out / "sideways_sensitivity.csv").open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(_matrix_rows(result))
    cells, pairs = len(result["cells"]), len(closes)
    sys.stdout.write(f"wrote {cells} cells for {pairs} pair(s) to the output directory\n")
    return 0


if __name__ == "__main__":  # pragma: no cover - the CLI entry
    raise SystemExit(main())
