"""The G2 verdict (walk-forward to paper) from a walk-forward result (S3-05, FR-17).

The criteria are those of ``docs/project/ACCEPTANCE_CRITERIA.md`` section 3, unchanged (ticket
decision 5), applied at **both** cost levels (ADR-005 costs and doubled costs: the Phase 3 exit
criterion):

1. at least :data:`MIN_WINDOWS` rolling in-sample/out-of-sample windows;
2. profitable in most out-of-sample windows: more than half of them end with a gain;
3. stable parameters: no parameter moves more than one grid step between consecutive windows;
4. the deflated Sharpe ratio is reported: it could be computed (G2 sets no threshold for it);
5. the Monte Carlo 95th-percentile drawdown is within the limit: below the approved 10% maximum
   drawdown (CLAUDE.md, approved risk limits). No out-of-sample trade means no estimate: fail.

And an integrity rule: a window whose source looked ahead fails the verdict, since every other
number from it is meaningless. And a second one: an order left out because its fill could not be
charged (``no_data``, for example a missing 1-minute candle), out of sample or while the in-sample
winner was chosen, fails it too, with the count (TD-46).

**Per pair (ADR-013).** An allowed pair is not a validated one: each pair needs its own pass.
:func:`g2_by_pair` applies the same criteria, unchanged, to the trades of one pair in the same run,
and a pair passes only if the whole run passes too: its trades were taken beside the others', with
settings chosen on all of them. A pair without a trade fails.

``pass`` needs every criterion at both levels; anything else is ``fail`` with the reasons. A fail
is a valid result (ticket decision 5). The reasons name criteria and window counts only, never a
parameter, a balance or a metric value, so the redacted summary can go in the repository (A32).
Passing G2 is the developer's recorded assessment; it never authorises paper or live trading.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Final

from backtest.walkforward import COST_LEVELS, MIN_WINDOWS, WalkForward

__all__ = ["CRITERIA", "MAX_DRAWDOWN", "g2", "g2_by_pair"]

MAX_DRAWDOWN: Final = Decimal("0.10")  # approved maximum drawdown (A4); never looser
CRITERIA: Final = (
    "windows",
    "profitable_windows",
    "stable_parameters",
    "deflated_sharpe_reported",
    "monte_carlo_drawdown",
    "no_lookahead",
    "every_order_charged",
)


def _level(result: WalkForward, multiplier: int) -> tuple[dict[str, bool], list[str]]:
    combined = result.combined[multiplier]
    tag = f"x{multiplier} costs"
    checks: dict[str, bool] = {}
    reasons: list[str] = []
    checks["profitable_windows"] = combined.profitable_windows * 2 > combined.windows
    if not checks["profitable_windows"]:
        reasons.append(
            f"{tag}: profitable in {combined.profitable_windows} of {combined.windows}"
            " out-of-sample windows; most are needed"
        )
    checks["deflated_sharpe_reported"] = combined.deflated is not None
    if not checks["deflated_sharpe_reported"]:
        reasons.append(f"{tag}: the deflated Sharpe ratio could not be computed")
    drawdowns = combined.drawdowns
    checks["monte_carlo_drawdown"] = drawdowns is not None and drawdowns.value < MAX_DRAWDOWN
    if drawdowns is None:
        reasons.append(f"{tag}: no out-of-sample trade, so no Monte Carlo drawdown estimate")
    elif not checks["monte_carlo_drawdown"]:
        reasons.append(
            f"{tag}: the Monte Carlo 95th-percentile drawdown is not below the 10% limit"
        )
    return checks, reasons


def g2(result: WalkForward) -> dict[str, Any]:
    """``{"verdict": "pass" | "fail", "reasons": [...], "criteria": {...}}``."""
    reasons: list[str] = []
    shared: dict[str, bool] = {
        "windows": len(result.windows) >= MIN_WINDOWS,
        "stable_parameters": not result.jumps,
        "no_lookahead": not any(r.lookahead for r in result.windows),
        "every_order_charged": not any(r.lost for r in result.windows),
    }
    if not shared["windows"]:
        reasons.append(f"{len(result.windows)} windows; G2 needs at least {MIN_WINDOWS}")
    if not shared["stable_parameters"]:
        moved = sorted({j.param for j in result.jumps})
        reasons.append(
            f"parameters moved more than one grid step between windows {len(result.jumps)}"
            f" time(s) ({', '.join(moved)})"
        )
    if not shared["no_lookahead"]:
        flagged = sum(1 for r in result.windows if r.lookahead)
        reasons.append(
            f"the strategy looked ahead in {flagged} out-of-sample window(s): its entries"
            " changed when later candles were removed"
        )
    if not shared["every_order_charged"]:
        lost = [r.lost for r in result.windows if r.lost]
        reasons.append(
            f"{sum(lost)} order(s) in {len(lost)} window(s) left out because the inputs of their"
            " costs are missing (every variant and cost level counted)"
        )
    criteria: dict[str, dict[str, bool]] = {}
    for multiplier in COST_LEVELS:
        checks, level_reasons = _level(result, multiplier)
        criteria[f"x{multiplier}"] = {**shared, **checks}
        reasons.extend(level_reasons)
    passed = all(all(level.values()) for level in criteria.values())
    return {
        "verdict": "pass" if passed else "fail",
        "reasons": reasons,
        "criteria": criteria,
        "basis": "G2, docs/project/ACCEPTANCE_CRITERIA.md section 3, at 1x and 2x costs",
    }


def g2_by_pair(result: WalkForward, whole: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The verdict of each pair in the run whose own verdict is ``whole``."""
    found = {pair: g2(seen) for pair, seen in result.by_pair.items()}
    if whole["verdict"] != "pass":
        for verdict in found.values():
            verdict["verdict"] = "fail"
            verdict["reasons"] = ["the whole run did not pass", *verdict["reasons"]]
    return found
