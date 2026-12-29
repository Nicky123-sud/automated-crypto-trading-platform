"""The decision pipeline (S4-02): every step can only refuse; only a request that passes them
all is approved.

S4-03 (equity and the capital floor), S4-05 (daily loss) and S4-04 Part A (the pre-trade checks)
are in place. The pipeline never raises to its caller: :func:`decide_safely` turns any exception
into a refusal.

S4-07a: the **halt is checked first**. An account or platform halt refuses every entry with the
halt's level; a halt that could not be read (``None``) refuses with ``halt_unknown``.

S2-16 Part B (#277): right after the halt, an environment that is not verified refuses with
``environment_unverified`` and the reasons (``riskengine.environment``). This only adds refusals.

S4-12 Part A: then :func:`decide_safely` refuses unless the account is
reconciled (``riskengine.reconciliation``): a successful run since its latest start and within 120
seconds, and a latest run that is not unexplained (ADR-011 R4, R5c). Unreadable state refuses with
``reconciliation_unknown``. This only adds refusals.

S4-05: then the day (right after the halt). A pause already recorded for the UTC day refuses
with ``daily_loss_limit``; a start-of-day snapshot that is missing, later than its tolerance or
not positive refuses with ``start_of_day_unknown`` (never a loss from an unreliable start); a
state that could not be read refuses with ``daily_loss_unknown``. Unknown equity, or a loss at
or above the limit in force (2%, or the account's own stricter one) since the start of the day,
refuses with ``daily_loss_limit`` and asks the service to
record the pause (``Decision.pause``), which then holds until the next 00:00 UTC.

TD-67: then, if the account's own limits could not be read, ``account_limits_unknown``. The day
comes first, at the platform's limit, so that a loss that counts for everyone still records its
pause.

S4-03: then the capital state. Capital that could not be read refuses with ``capital_unknown``; no
starting capital (C0) with ``no_starting_capital``; unknown equity (no fresh snapshot, a stale mark)
with ``equity_unknown``; equity at or below the effective floor with ``capital_floor_breached``.
Acting on a breach (halting, the exit ladder) is S4-05 and S4-08.

TD-62: then an equity value from before the account's last fill refuses with
``equity_older_than_fill``, without a pause: the next value, ten seconds later, ends it. A loss or
a breach that is already visible is named first.

S4-04 Part A (#62): then, in this order, the permission gate (S4-06; its stub passes only behind a
test flag production cannot set), stop validation, sizing at the risk per trade in force (at most
0.5% of equity) with fees, the exposure caps, the exchange filters and the
deterministic client order id (``riskengine.checks``). The gate runs after the S4-05 and S4-03
checks so their refusals stay visible; since every step can only refuse, the order decides which
reason is reported, never whether a request passes.
S4-04 Part B (A72): the service builds ``PreTrade`` from ``config/risk.toml`` with caps for
simulated and testnet accounts only (``riskengine.limits``). The gate (S4-06 Part A: every
threshold unset, each check's reason) still refuses every entry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Final, Literal

from riskengine.capital import CapitalState, effective_floor
from riskengine.checks import PreTrade, steps
from riskengine.contracts import ApprovalRequest
from riskengine.daily_loss import Daily, Pause, daily_loss
from riskengine.environment import refusal as environment_refusal
from riskengine.halt import Halt
from riskengine.limits import CEILINGS, Values
from riskengine.reconciliation import Reconciliation
from riskengine.reconciliation import refusal as reconciliation_refusal
from tradecore.dayloss import limit_reached
from tradecore.environment import Environment

__all__ = [
    "ACCOUNT_LIMITS_UNKNOWN",
    "CAPITAL_UNKNOWN",
    "DAILY_LOSS_LIMIT_HIT",
    "DAILY_LOSS_UNKNOWN",
    "EQUITY_OLDER_THAN_FILL",
    "EQUITY_UNKNOWN",
    "FLOOR_BREACHED",
    "GATE_STAGE",
    "HALT_UNKNOWN",
    "NO_STARTING_CAPITAL",
    "PIPELINE_ERROR",
    "START_OF_DAY_UNKNOWN",
    "Capital",
    "Decision",
    "Pause",
    "decide",
    "decide_safely",
]

PIPELINE_ERROR: Final = "pipeline_error"
GATE_STAGE: Final = "permission_gate"  # S4-06: a refusal by the gate is recorded in risk_events
HALT_UNKNOWN: Final = "halt_unknown"
ACCOUNT_LIMITS_UNKNOWN: Final = "account_limits_unknown"
CAPITAL_UNKNOWN: Final = "capital_unknown"
NO_STARTING_CAPITAL: Final = "no_starting_capital"
EQUITY_UNKNOWN: Final = "equity_unknown"
EQUITY_OLDER_THAN_FILL: Final = "equity_older_than_fill"
FLOOR_BREACHED: Final = "capital_floor_breached"
DAILY_LOSS_LIMIT_HIT: Final = "daily_loss_limit"
DAILY_LOSS_UNKNOWN: Final = "daily_loss_unknown"
START_OF_DAY_UNKNOWN: Final = "start_of_day_unknown"


@dataclass(frozen=True)
class Capital:
    """What the pipeline knows about an account's capital: its state (``None``: no C0) and its
    current equity (``None``: unknown), when that equity was taken, and whether a fill came after
    it (TD-62)."""

    state: CapitalState | None
    equity: Decimal | None
    taken_at: datetime | None = None
    older_than_fill: bool = False


@dataclass(frozen=True)
class Decision:
    decision: Literal["approve", "refuse"]
    reasons: tuple[str, ...]
    quantity: Decimal | None = None
    client_order_id: str | None = None
    risk_amount: Decimal | None = None
    details: dict[str, str] = field(default_factory=dict)
    pause: Pause | None = None


def _halt_check(halt: Halt | None) -> Decision | None:
    """S4-07a, first: a halt (or an unreadable one) refuses."""
    if halt is None:
        return Decision("refuse", (HALT_UNKNOWN,))
    if halt.halted:
        return Decision("refuse", halt.reasons())
    return None


def _day_check(daily: Daily | None) -> Decision | None:
    """S4-05: the day is readable, not paused, and starts from an on-time snapshot."""
    if daily is None:
        return Decision("refuse", (DAILY_LOSS_UNKNOWN,))
    if daily.paused:
        return Decision("refuse", (DAILY_LOSS_LIMIT_HIT,), details={"day": daily.day.isoformat()})
    start = daily.start
    if start is None or not start.on_time:
        details = {"day": daily.day.isoformat()}
        if start is not None:
            details["start_of_day_lateness_s"] = str(int(start.lateness.total_seconds()))
        return Decision("refuse", (START_OF_DAY_UNKNOWN,), details=details)
    return None


def _daily_check(daily: Daily | None, capital: Capital | None, limit: Decimal) -> Decision | None:
    """S4-05, right after the halt: the pause, a reliable start of day, then the loss."""
    found = _day_check(daily)
    if found is not None or daily is None or daily.start is None:
        return found
    start = daily.start
    if capital is None:
        return None  # unreadable, not missing: the capital check refuses (capital_unknown)
    equity = capital.equity
    if equity is None:
        # Unknown equity counts as breached (ticket decision 2): pause for the day.
        unknown = Pause(daily.day, "equity_unknown", start.equity, None, None, limit)
        return Decision("refuse", (DAILY_LOSS_LIMIT_HIT,), pause=unknown)
    loss = daily_loss(start.equity, equity)
    if limit_reached(loss, limit):
        hit = Pause(daily.day, "daily_loss_limit", start.equity, equity, loss, limit)
        details = {"daily_loss": str(loss), "limit": str(limit)}
        return Decision("refuse", (DAILY_LOSS_LIMIT_HIT,), details=details, pause=hit)
    return None


def _capital_check(capital: Capital | None, max_drawdown: Decimal) -> Decision | Decimal:
    """S4-03: C0, equity and the floor must all be known, and equity above the floor. Returns the
    refusal, or the known equity the pre-trade checks size from."""
    if capital is None:
        return Decision("refuse", (CAPITAL_UNKNOWN,))
    if capital.state is None:
        return Decision("refuse", (NO_STARTING_CAPITAL,))
    if capital.equity is None:
        return Decision("refuse", (EQUITY_UNKNOWN,))
    floor = effective_floor(capital.state, max_drawdown)
    if capital.equity <= floor:
        details = {"equity": str(capital.equity), "floor": str(floor)}
        details["max_drawdown"] = str(max_drawdown)
        return Decision("refuse", (FLOOR_BREACHED,), details=details)
    if capital.older_than_fill:
        return Decision("refuse", (EQUITY_OLDER_THAN_FILL,))
    return capital.equity


def _pre_trade(request: ApprovalRequest, equity: Decimal, pre: PreTrade) -> Decision:
    """S4-04 Part A, checks 2 to 7, in order; each refuses or lets the request go on."""
    entry, stop_price = Decimal(request.entry_price), Decimal(request.stop_price)
    rules = pre.rules.get(request.symbol)
    gated = steps.gate(pre)  # S4-06: every failing reason, not only the first
    if gated:
        return Decision("refuse", gated, details={"stage": GATE_STAGE})
    refused = steps.stop(entry, stop_price, pre.stop_bounds)
    if refused is not None:
        return Decision("refuse", (refused,))
    if pre.rules_refusal is not None:
        return Decision("refuse", (pre.rules_refusal,))
    sized = steps.size(pre, equity, entry, stop_price, rules)
    if isinstance(sized, str):
        return Decision("refuse", (sized,))
    refused = steps.exposure(request.symbol, sized.notional, equity, pre.caps, pre.exposure)
    if refused is None and rules is not None:
        refused = steps.filters(entry, stop_price, sized.quantity, rules)
    if refused is not None:
        return Decision("refuse", (refused,))
    return Decision(
        "approve",
        (),
        quantity=sized.quantity,
        client_order_id=steps.client_id(str(request.account_id), str(request.request_id)),
        risk_amount=sized.risk_amount,
    )


def decide(  # noqa: PLR0913 - the request, its five states and the test inputs
    request: ApprovalRequest,
    halt: Halt | None,
    daily: Daily | None,
    capital: Capital | None,
    pre: PreTrade | None = None,
    *,
    limits: Values | None,
) -> Decision:
    """Halt first (S4-07a), then the day (S4-05), then capital (S4-03), then the pre-trade checks
    (S4-04 Part A); each check runs only if every earlier one passed. ``pre`` defaults to the
    empty inputs, ``PreTrade()``: no caps, no gate, so every entry is refused. ``limits`` are the
    ones in force for this account (TD-67); ``None`` means unreadable (refuse)."""
    found = _halt_check(halt)
    if found is None:
        found = _daily_check(daily, capital, (limits or CEILINGS).daily_loss_limit)
    if found is not None:
        return found
    if limits is None:
        return Decision("refuse", (ACCOUNT_LIMITS_UNKNOWN,))
    equity = _capital_check(capital, limits.max_drawdown)
    if isinstance(equity, Decision):
        return equity
    return _pre_trade(request, equity, PreTrade() if pre is None else pre)


def decide_safely(  # noqa: PLR0913 - the request, its five states and the test inputs
    request: ApprovalRequest,
    halt: Halt | None,
    daily: Daily | None,
    capital: Capital | None,
    pre: PreTrade | None = None,
    *,
    environment: Environment,
    reconciliation: Reconciliation | None,
    limits: Values | None,
) -> Decision:
    """The halt, then the environment (S2-16), then the reconciliation (S4-12), then :func:`decide`;
    any exception is a refusal (fail closed). ``environment``, ``reconciliation`` and ``limits``
    are required: a ``None`` reconciliation or ``None`` limits mean unreadable (refuse)."""
    try:
        halted = _halt_check(halt)
        if halted is not None:
            return halted
        unverified = environment_refusal("entry", environment)
        if unverified:
            return Decision("refuse", unverified)
        unreconciled = reconciliation_refusal(reconciliation)
        if unreconciled is not None:
            return Decision("refuse", (unreconciled,))
        return decide(request, halt, daily, capital, pre, limits=limits)
    except Exception:
        return Decision("refuse", (PIPELINE_ERROR,))
