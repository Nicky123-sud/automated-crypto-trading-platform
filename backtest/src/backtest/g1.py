"""The G1 verdict (backtest to walk-forward) from a backtest report (S3-12, #223; FR-16, FR-17).

The criteria are those of ``docs/project/ACCEPTANCE_CRITERIA.md`` section 3, **unchanged**, each
with its own reason, applied to the S3-04 runner's report at the cost level the criterion names:

1. **Data:** at least :data:`MIN_YEARS` years of candles, covering the whole of 2022 (the bear
   market) and at least one sideways period (:func:`sideways_runs`), with no missing day.
2. **Profit factor** above :data:`MIN_PROFIT_FACTOR` after fees, spread and slippage (ADR-005,
   the ``x1`` level).
3. **Still profitable with costs doubled** (``x2``: net PnL above zero).
4. **Maximum drawdown** below the approved :data:`MAX_DRAWDOWN` (``x1``).
5. **100 or more trades** (``x1``).
6. **The full metric set** is reported at both levels (win rate is never shown alone).

And one integrity rule: an order left out because its fill could not be charged (``no_data``, for
example a missing 1-minute candle) fails the verdict, with the count. The metrics are then those of
the trades that are left, and a stop-loss is the likeliest to be missing (TD-46).

``pass`` needs every criterion; anything else is ``fail`` with the reasons, and a fail is a valid
result. A value that cannot be computed (no losing trade for the profit factor, a missing
metric) fails its criterion with "not reported", never passes by default. The reasons name
criteria and counts only, never a parameter, a balance or a metric value (A32), as in
``backtest.verdict`` (G2).

**The sideways-period rule is a proposal (OWNER DECISION REQUIRED):** a run of at least
:data:`SIDEWAYS_DAYS` consecutive days in which the reference pair's daily closes stay within a
band of :data:`SIDEWAYS_BAND` (max over min, minus one). Until the owner decides it (#223),
every verdict is still recorded, but marked **provisional**: :data:`SIDEWAYS_RULE_STATUS` is
``"proposed"``, the runner writes it to the run's metrics as ``g1rule_sideways``, and the read API
shows the verdict as provisional with the reason. The owner's decision sets it to ``"approved"``.

**Per pair (ADR-013).** :func:`g1_by_pair` applies the same criteria, unchanged, the 100 trades
included, to each pair's own trades of the run on the whole starting balance. The data criterion
is the run's: the same period, the same reference pair, and a gap in any pair refuses the run.

A verdict is the developer's recorded assessment. It is never a gate pass by itself, and never
permission to trade. Decimal only (NEW-6).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import fields
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from itertools import pairwise
from typing import Any, Final

from backtest import pairs
from tradecore.metrics import Metrics

__all__ = [
    "BEAR_YEAR",
    "CRITERIA",
    "MAX_DRAWDOWN",
    "METRICS",
    "MIN_PROFIT_FACTOR",
    "MIN_TRADES",
    "MIN_YEARS",
    "SIDEWAYS_BAND",
    "SIDEWAYS_DAYS",
    "SIDEWAYS_RULE_STATUS",
    "consecutive_days",
    "daily_closes",
    "data_coverage",
    "g1",
    "g1_by_pair",
    "sideways_runs",
    "summary",
    "uncharged",
    "within_sideways_band",
]

MIN_YEARS: Final = 3
BEAR_YEAR: Final = 2022
MIN_PROFIT_FACTOR: Final = Decimal("1.2")
MAX_DRAWDOWN: Final = Decimal("0.10")  # the approved maximum drawdown (A4); never looser
MIN_TRADES: Final = 100
SIDEWAYS_DAYS: Final = 60  # Provisional: OWNER DECISION REQUIRED
# "proposed" until the owner decides the sideways rule (#223); then "approved" (S3-11 B1).
SIDEWAYS_RULE_STATUS: Final = "proposed"
SIDEWAYS_BAND: Final = Decimal("0.20")  # Provisional: OWNER DECISION REQUIRED
METRICS: Final = tuple(f.name for f in fields(Metrics))
CRITERIA: Final = (
    "data_coverage",
    "profit_factor",
    "profitable_at_double_costs",
    "max_drawdown",
    "trade_count",
    "full_metric_set",
    "every_order_charged",
)
_ONE: Final = Decimal(1)


def _decimal(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _years_later(start: date, years: int) -> date:
    try:
        return start.replace(year=start.year + years)
    except ValueError:  # 29 February
        return start.replace(year=start.year + years, day=28)


def within_sideways_band(
    window: Sequence[Decimal], *, days: int = SIDEWAYS_DAYS, band: Decimal = SIDEWAYS_BAND
) -> bool:
    """The one sideways test (S3-12; shared with ``backtest.regime``): at least ``days`` daily
    closes whose highest is at most ``band`` above the lowest. Exact Decimal arithmetic. The
    keyword values default to the proposed rule; other values are for #223's sensitivity study
    (Part C) only."""
    if len(window) < days:
        return False
    low, high = min(window), max(window)
    return low > 0 and high / low - _ONE <= band


def consecutive_days(days_seen: Sequence[date]) -> bool:
    """True when the dates are strictly one calendar day apart, in order (no gap, no repeat)."""
    return all(b - a == timedelta(days=1) for a, b in pairwise(days_seen))


def sideways_runs(
    closes: Sequence[tuple[date, Decimal]],
    *,
    days: int = SIDEWAYS_DAYS,
    band: Decimal = SIDEWAYS_BAND,
) -> int:
    """How many separate sideways runs the daily closes contain (proposal; see the module text).

    A run is a stretch of ``days`` **consecutive calendar days** whose closes stay within
    ``band``; once one is found, the search starts again after it. A window with a missing,
    repeated or out-of-order day is never a run (batch 13 finding, #223 case 6: the search used
    to slide by list position and could count a run across a missing day)."""
    runs = 0
    start = 0
    while start + days <= len(closes):
        window = closes[start : start + days]
        if consecutive_days([d for d, _ in window]) and within_sideways_band(
            [c for _, c in window], days=days, band=band
        ):
            runs += 1
            start += days
        else:
            start += 1
    return runs


def _coverage(
    start: date,
    end: date,
    closes: Sequence[tuple[date, Decimal]],
    *,
    days: int = SIDEWAYS_DAYS,
    band: Decimal = SIDEWAYS_BAND,
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if end < _years_later(start, MIN_YEARS):
        reasons.append(f"data: less than {MIN_YEARS} years of candles")
    if not (start <= date(BEAR_YEAR, 1, 1) and end >= date(BEAR_YEAR + 1, 1, 1)):
        reasons.append(f"data: the period does not cover the whole of {BEAR_YEAR}")
    dates = [d for d, _ in closes]
    expected = (end - start).days
    missing = expected - len(set(dates))
    inside = all(start <= d < end for d in dates)
    if not closes or missing > 0 or not inside or len(set(dates)) != len(dates):
        reasons.append(f"data: {max(missing, 0)} day(s) missing or out of the period")
    if sideways_runs(sorted(closes), days=days, band=band) < 1:
        reasons.append(
            f"data: no sideways period ({days} days within a"
            f" {int(band * 100)}% band; definition: OWNER DECISION REQUIRED)"
        )
    return not reasons, reasons


def data_coverage(
    start: date,
    end: date,
    closes: Sequence[tuple[date, Decimal]],
    *,
    days: int = SIDEWAYS_DAYS,
    band: Decimal = SIDEWAYS_BAND,
) -> tuple[bool, list[str]]:
    """G1 criterion 1 alone (data coverage, a sideways period included), for #223 Part C."""
    return _coverage(start, end, closes, days=days, band=band)


def _metrics(report: Mapping[str, Any], level: str) -> Mapping[str, Any] | None:
    costs = report.get("costs")
    if not isinstance(costs, Mapping):
        return None
    data = costs.get(level)
    if not isinstance(data, Mapping) or not isinstance(data.get("metrics"), Mapping):
        return None
    metrics: Mapping[str, Any] = data["metrics"]
    return metrics


def uncharged(report: Mapping[str, Any]) -> list[str]:
    """Why some order may be left out of the metrics (``no_data`` at either cost level), if any."""
    costs = report.get("costs")
    counts = []
    for level in ("x1", "x2"):
        data = costs.get(level) if isinstance(costs, Mapping) else None
        statuses = data.get("fills_by_status") if isinstance(data, Mapping) else None
        lost = statuses.get("no_data", 0) if isinstance(statuses, Mapping) else None
        if not isinstance(lost, int) or isinstance(lost, bool):
            return ["orders: the fills by status are not reported at both cost levels"]
        counts.append(lost)
    if not any(counts):
        return []
    return [f"orders: {max(counts)} left out because the inputs of their costs are missing"]


def _date(text: object) -> date | None:
    if not isinstance(text, str):
        return None
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def g1(
    report: Mapping[str, Any],
    daily_closes: Sequence[tuple[date, Decimal]],
    *,
    days: int = SIDEWAYS_DAYS,
    band: Decimal = SIDEWAYS_BAND,
) -> dict[str, Any]:
    """The G1 verdict for one S3-04 report and the reference pair's daily closes over its period.

    ``{"verdict": "pass" | "fail", "reasons": [...], "criteria": {...}, "basis": ...}``."""
    checks: dict[str, bool] = {}
    reasons: list[str] = []
    raw_period = report.get("period")
    period: Mapping[str, Any] = raw_period if isinstance(raw_period, Mapping) else {}
    start, end = _date(period.get("start")), _date(period.get("end"))
    if start is None or end is None or end <= start:
        checks["data_coverage"] = False
        reasons.append("data: the report has no readable period")
    else:
        checks["data_coverage"], found = _coverage(start, end, daily_closes, days=days, band=band)
        reasons.extend(found)

    x1, x2 = _metrics(report, "x1"), _metrics(report, "x2")
    complete = all(m is not None and all(name in m for name in METRICS) for m in (x1, x2))
    checks["full_metric_set"] = complete
    if not complete:
        reasons.append("metrics: the full metric set is not reported at both cost levels")
    x1 = x1 or {}
    x2 = x2 or {}

    factor = _decimal(x1.get("profit_factor"))
    checks["profit_factor"] = factor is not None and factor > MIN_PROFIT_FACTOR
    if factor is None:
        reasons.append("profit factor: not reported (or not computable) at x1 costs")
    elif not checks["profit_factor"]:
        reasons.append(f"profit factor: not above {MIN_PROFIT_FACTOR} at x1 costs")

    doubled = _decimal(x2.get("net_pnl"))
    checks["profitable_at_double_costs"] = doubled is not None and doubled > 0
    if doubled is None:
        reasons.append("doubled costs: net PnL not reported")
    elif not checks["profitable_at_double_costs"]:
        reasons.append("doubled costs: not profitable at x2 costs")

    drawdown = _decimal(x1.get("max_drawdown"))
    checks["max_drawdown"] = drawdown is not None and drawdown < MAX_DRAWDOWN
    if drawdown is None:
        reasons.append("drawdown: not reported at x1 costs")
    elif not checks["max_drawdown"]:
        reasons.append("drawdown: the maximum drawdown is not below the 10% limit")

    trades = x1.get("trade_count")
    count = trades if isinstance(trades, int) and not isinstance(trades, bool) else None
    checks["trade_count"] = count is not None and count >= MIN_TRADES
    if count is None:
        reasons.append("trades: trade count not reported")
    elif not checks["trade_count"]:
        reasons.append(f"trades: {count} trades; G1 needs at least {MIN_TRADES}")

    left_out = uncharged(report)
    checks["every_order_charged"] = not left_out
    reasons.extend(left_out)

    return {
        "verdict": "pass" if all(checks.get(c, False) for c in CRITERIA) else "fail",
        "reasons": reasons,
        "criteria": {c: checks.get(c, False) for c in CRITERIA},
        "basis": "G1, docs/project/ACCEPTANCE_CRITERIA.md section 3"
        " (x1 = ADR-005 costs, x2 = doubled)",
    }


def g1_by_pair(
    report: Mapping[str, Any],
    daily_closes: Sequence[tuple[date, Decimal]],
    whole: Mapping[str, Any],
) -> dict[str, Any]:
    """The verdicts of each pair (``backtest.pairs``) in the run whose own verdict is ``whole``.
    A pair whose numbers are missing from the report fails; it is never left out."""
    costs = report["costs"]
    return pairs.beside(
        {
            pair: g1(
                {
                    "period": report["period"],
                    "costs": {
                        level: data.get("metrics_by_pair", {}).get(pair, {})
                        for level, data in costs.items()
                    },
                },
                daily_closes,
            )
            for pair in report["pairs"]
        },
        whole,
    )


def summary(verdict: Mapping[str, Any]) -> dict[str, Any]:
    """The redacted form for logs and the progress register: the verdict and its reasons."""
    return {"verdict": verdict["verdict"], "reasons": list(verdict["reasons"])}


def daily_closes(candles: Sequence[Any]) -> list[tuple[date, Decimal]]:
    """The last close of each UTC day from time-ordered candles (``open_time``, ``close``)."""
    by_day: dict[date, Decimal] = {}
    for candle in candles:
        by_day[candle.open_time.date()] = candle.close
    return sorted(by_day.items())
