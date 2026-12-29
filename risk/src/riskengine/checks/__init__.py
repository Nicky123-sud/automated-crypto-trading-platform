"""Pre-trade checks, S4-04 Part A (#62).

Each check is a pure function that can only refuse: it returns ``None`` to let the request go on,
or the exact refusal reason. Every money value is a ``Decimal`` (NEW-6); no check reads a file,
the environment or the database. Their inputs arrive as :class:`PreTrade`, built by the service.

S4-04 Part B (A72, ADR-016): the caps are 30% of equity per pair and 60% in total, for practice
(simulated) and testnet accounts only. :mod:`riskengine.limits` builds them from
``config/risk.toml``; any other account gets no caps and is refused with
``exposure_caps_not_configured``. S4-06 Part A: the permission gate (``riskengine.gate``) runs
first, with every threshold unset, so it refuses every entry with each check's reason. The test
flag ``gate_stub_pass`` skips it so tests can reach the later checks; nothing in the service, its
configuration or its environment can set it (tested).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final

from riskengine.gate import GateConfig, GateInputs
from tradecore.config import APPROVED_CEILINGS
from tradecore.money import MoneyError, SymbolRules, to_decimal

__all__ = [
    "MIN_FEE_RATE",
    "Exposure",
    "ExposureCaps",
    "PreTrade",
    "StopBounds",
]

# The fee floor the strategy base already sizes with (engine/strategy/base.py, DEFAULT_FEE_RATE;
# Binance spot taker fee). A configured lower fee is never used: a higher fee means a smaller size.
MIN_FEE_RATE: Final = Decimal("0.001")


def _fraction(value: Decimal, name: str, *, upper_inclusive: bool) -> Decimal:
    value = to_decimal(value, name=name)
    above = value > 1 if upper_inclusive else value >= 1
    if value <= 0 or above:
        bound = "(0, 1]" if upper_inclusive else "(0, 1)"
        raise MoneyError(f"{name} must be in {bound}")
    return value


@dataclass(frozen=True, slots=True)
class StopBounds:
    """The allowed stop distance, ``(entry - stop) / entry``, inclusive at both ends."""

    min_fraction: Decimal
    max_fraction: Decimal

    def __post_init__(self) -> None:
        low = _fraction(self.min_fraction, "min_fraction", upper_inclusive=False)
        high = _fraction(self.max_fraction, "max_fraction", upper_inclusive=False)
        if low > high:
            raise MoneyError("min_fraction must not exceed max_fraction")


@dataclass(frozen=True, slots=True)
class ExposureCaps:
    """Exposure caps as fractions of equity: one pair's open notional, and all pairs together.

    The approved values and their ceilings are in ``tradecore.config`` (A72, ADR-016).
    """

    per_pair: Decimal
    total: Decimal

    def __post_init__(self) -> None:
        pair = _fraction(self.per_pair, "per_pair", upper_inclusive=True)
        total = _fraction(self.total, "total", upper_inclusive=True)
        if pair > total:
            raise MoneyError("per_pair must not exceed total")


@dataclass(frozen=True, slots=True)
class Exposure:
    """Open notional per pair: open positions plus pending entry orders (FINANCIAL_SAFETY_SPEC)."""

    open_notional: Mapping[str, Decimal] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for pair, value in self.open_notional.items():
            if to_decimal(value, name=f"open_notional[{pair}]") < 0:
                raise MoneyError("open notional must be >= 0")

    def pair(self, symbol: str) -> Decimal:
        return to_decimal(self.open_notional.get(symbol, Decimal(0)), name="open_notional")

    def total(self) -> Decimal:
        return sum(
            (to_decimal(v, name="open_notional") for v in self.open_notional.values()), Decimal(0)
        )


@dataclass(frozen=True, slots=True)
class PreTrade:
    """Everything the pre-trade checks need beyond the request, halt, day and capital.

    A missing input refuses at the first check that needs it; nothing is ever assumed.
    """

    risk_per_trade: Decimal | None = None  # from config/risk.toml (ceiling 0.005, A3)
    fee_rate: Decimal = MIN_FEE_RATE
    stop_bounds: StopBounds | None = None
    rules: Mapping[str, SymbolRules] = field(default_factory=dict)  # exchange filters per pair
    # TD-69: why the exchange's own rules do not confirm ours for this pair; refuses if set.
    rules_refusal: str | None = None
    exposure: Exposure | None = None
    caps: ExposureCaps | None = None  # set only for simulated and testnet accounts (A72)
    # S4-06 Part A: the permission gate's approved thresholds (an empty, unapproved config: every
    # check refuses ``<check>_not_configured``) and its inputs (none wired yet: unavailable).
    # ``gate=None`` means the configuration could not be read: refuse every check.
    gate: GateConfig | None = field(default_factory=GateConfig)
    gate_inputs: GateInputs = field(default_factory=GateInputs)
    gate_stub_pass: bool = False  # tests only, to reach later checks; production never sets it

    def __post_init__(self) -> None:
        if self.risk_per_trade is not None:
            value = to_decimal(self.risk_per_trade, name="risk_per_trade")
            if not Decimal(0) < value <= APPROVED_CEILINGS["risk_per_trade"]:
                raise MoneyError("risk_per_trade must be in (0, the approved 0.005]")
        fee = to_decimal(self.fee_rate, name="fee_rate")
        if not MIN_FEE_RATE <= fee < 1:
            raise MoneyError("fee_rate must be at least the 0.001 floor and below 1")
