"""The risk client contract between strategies and the risk engine (S3-01, ADR-003, ADR-009).

Phase 3 shape: S4-09 replaces the implementation with a call to the risk service, not the
contract. Decimal only; this module imports neither Freqtrade nor pandas.

- :class:`RefuseAllRiskClient` refuses everything. It is the default for dry-run and every mode
  other than backtesting, so a signalling strategy enters nothing until the risk service exists.
- :class:`BacktestRiskClient` sizes with :func:`tradecore.sizing.size_long_position` at the
  ceiling read from ``config/risk.toml`` (never above the approved 0.5%), and approves only a
  quantity that is not above what it sized. S3-16: it also refuses an entry above the exposure cap
  per pair of the same file, as the risk service does (ADR-016), so a backtest never holds a trade
  that practice, testnet or live would refuse. It never relaxes a limit.

The strategy base accepts a decision only if it is exactly a :class:`RiskDecision` with
``approved is True``; anything else is a refusal.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Final, Protocol

from tradecore.config import RiskConfig, load_risk_config
from tradecore.money import MoneyError, SymbolRules, to_decimal
from tradecore.sizing import size_long_position

__all__ = [
    "APPROVED_PAIRS",
    "EXPOSURE_CAP_PAIR",
    "GENERIC_RULES",
    "BacktestRiskClient",
    "EntryRequest",
    "RefuseAllRiskClient",
    "RiskClient",
    "RiskDecision",
    "is_approved",
]

# The pairs the owner approved (A30, ADR-013). Kept equal to the guard's list by a test.
APPROVED_PAIRS: Final = frozenset({"BTC/USDT", "ETH/USDT", "BNB/USDT"})

# Research-grade precision used until the realism layer (S3-02) supplies per-symbol exchange
# rules: quantities round down to 1e-8 and there is no exchange minimum.
GENERIC_RULES: Final = SymbolRules(
    symbol="*",
    tick_size=Decimal("0.00000001"),
    step_size=Decimal("0.00000001"),
    min_qty=Decimal(0),
    min_notional=Decimal(0),
)

NO_RISK_SERVICE = "no_risk_service"
EXPOSURE_CAP_PAIR: Final = "exposure_cap_pair"  # the risk service's word for it (a test compares)


@dataclass(frozen=True, slots=True)
class EntryRequest:
    """One proposed long entry. Construction refuses anything malformed (raises MoneyError)."""

    pair: str
    entry_price: Decimal
    stop_price: Decimal
    quantity: Decimal
    fee_rate: Decimal
    equity: Decimal
    signal_ts: datetime | None = None  # the signal's time (S4-09 sends it; backtests ignore it)

    def __post_init__(self) -> None:
        if self.pair not in APPROVED_PAIRS:
            raise MoneyError("pair is not approved")
        entry = to_decimal(self.entry_price, name="entry_price")
        stop = to_decimal(self.stop_price, name="stop_price")
        quantity = to_decimal(self.quantity, name="quantity")
        fee = to_decimal(self.fee_rate, name="fee_rate")
        equity = to_decimal(self.equity, name="equity")
        if entry <= 0 or stop <= 0:
            raise MoneyError("prices must be > 0")
        if stop >= entry:
            raise MoneyError("a long entry needs stop_price < entry_price")
        if quantity < 0:
            raise MoneyError("quantity must be >= 0")
        if not Decimal(0) <= fee < Decimal(1):
            raise MoneyError("fee_rate must be in [0, 1)")
        if equity <= 0:
            raise MoneyError("equity must be > 0")


@dataclass(frozen=True, slots=True)
class RiskDecision:
    approved: bool
    quantity: Decimal
    reason: str
    approval_id: str | None = None  # S4-09: set by the risk service's approval (NFR-06)
    client_order_id: str | None = None
    request_id: str | None = None  # S4-26: names the service's record of this answer


def refusal(reason: str, request_id: str | None = None) -> RiskDecision:
    return RiskDecision(approved=False, quantity=Decimal(0), reason=reason, request_id=request_id)


def is_approved(decision: object) -> bool:
    """True only for an exact :class:`RiskDecision` whose ``approved`` is the object ``True``."""
    return type(decision) is RiskDecision and decision.approved is True


class RiskClient(Protocol):
    def size(self, request: EntryRequest) -> RiskDecision:
        """The largest quantity the limits allow for this entry and stop."""

    def approve(self, request: EntryRequest) -> RiskDecision:
        """Approve or refuse ``request.quantity`` exactly as it will be ordered."""


class RefuseAllRiskClient:
    """Refuses every entry. The default outside backtesting until S4-09."""

    def size(self, request: EntryRequest) -> RiskDecision:
        return refusal(NO_RISK_SERVICE)

    def approve(self, request: EntryRequest) -> RiskDecision:
        return refusal(NO_RISK_SERVICE)


class BacktestRiskClient:
    """Stop-distance sizing at the approved per-trade risk, for backtests only.

    An entry above ``max_pair_exposure`` of equity is refused, never shrunk (ADR-016). The total
    cap needs no check here: the backtest holds at most ``max_open_trades`` positions, and a test
    keeps that many full positions within ``max_total_exposure``.
    """

    def __init__(self, risk: RiskConfig, rules: SymbolRules = GENERIC_RULES) -> None:
        self._risk = risk
        self._rules = rules

    @classmethod
    def from_file(cls, path: Path, rules: SymbolRules = GENERIC_RULES) -> BacktestRiskClient:
        """Read the ceiling from ``config/risk.toml``; values above the approved ones raise."""
        return cls(load_risk_config(path), rules)

    def size(self, request: EntryRequest) -> RiskDecision:
        result = size_long_position(
            equity=request.equity,
            risk_per_trade=self._risk.risk_per_trade,
            entry_price=request.entry_price,
            stop_price=request.stop_price,
            fee_rate=request.fee_rate,
            rules=self._rules,
        )
        if result.rejection is not None:
            return refusal(str(result.rejection))
        if result.notional > self._risk.max_pair_exposure * request.equity:
            return refusal(EXPOSURE_CAP_PAIR)
        return RiskDecision(approved=True, quantity=result.quantity, reason="sized")

    def approve(self, request: EntryRequest) -> RiskDecision:
        sized = self.size(request)
        if not sized.approved:
            return sized
        if request.quantity <= 0:
            return refusal("zero_quantity")
        if request.quantity > sized.quantity:
            return refusal("above_sized_quantity")
        return RiskDecision(approved=True, quantity=request.quantity, reason="approved")
