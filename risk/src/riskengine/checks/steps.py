"""The pre-trade steps of S4-04 Part A, in pipeline order. Each step can only refuse.

2. :func:`gate`: the permission gate (S4-06) does not exist yet; its stub passes only in tests.
3. :func:`stop`: the stop is below the entry and its distance within the configured bounds.
4. :func:`size`: 0.5% of equity at risk at the stop, fees included, through ``tradecore.sizing``.
5. :func:`exposure`: the new notional keeps the pair and the total under their caps.
6. :func:`filters`: prices on the tick, quantity on the step, minimums met.
7. :func:`client_id`: the deterministic client order id (the S4-10 scheme).
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from riskengine.checks import Exposure as OpenExposure
from riskengine.checks import ExposureCaps, PreTrade, StopBounds
from riskengine.gate import evaluate as evaluate_gate
from tradecore.money import SymbolRules, floor_to_increment
from tradecore.sizing import Rejection, size_long_position

__all__ = [
    "BELOW_EXCHANGE_MINIMUM",
    "CLIENT_ID_NAMESPACE",
    "EXCHANGE_FILTERS_UNKNOWN",
    "EXPOSURE_CAPS_NOT_CONFIGURED",
    "EXPOSURE_CAP_PAIR",
    "EXPOSURE_CAP_TOTAL",
    "EXPOSURE_UNKNOWN",
    "PRICE_OFF_TICK",
    "QUANTITY_OFF_STEP",
    "RISK_CONFIG_UNKNOWN",
    "SIZE_ZERO",
    "STOP_BOUNDS_NOT_CONFIGURED",
    "STOP_NOT_BELOW_ENTRY",
    "STOP_TOO_CLOSE",
    "STOP_TOO_FAR",
    "Sized",
    "client_id",
    "exposure",
    "filters",
    "gate",
    "size",
    "stop",
]

STOP_NOT_BELOW_ENTRY: Final = "stop_not_below_entry"
STOP_BOUNDS_NOT_CONFIGURED: Final = "stop_bounds_not_configured"
STOP_TOO_CLOSE: Final = "stop_too_close"
STOP_TOO_FAR: Final = "stop_too_far"
RISK_CONFIG_UNKNOWN: Final = "risk_config_unknown"
EXCHANGE_FILTERS_UNKNOWN: Final = "exchange_filters_unknown"
SIZE_ZERO: Final = "size_zero_after_rounding"
BELOW_EXCHANGE_MINIMUM: Final = "below_exchange_minimum"
EXPOSURE_CAPS_NOT_CONFIGURED: Final = "exposure_caps_not_configured"
EXPOSURE_UNKNOWN: Final = "exposure_unknown"
EXPOSURE_CAP_PAIR: Final = "exposure_cap_pair"
EXPOSURE_CAP_TOTAL: Final = "exposure_cap_total"
PRICE_OFF_TICK: Final = "price_off_tick"
QUANTITY_OFF_STEP: Final = "quantity_off_step"

CLIENT_ID_NAMESPACE: Final = "approval"
_CLIENT_ID_LENGTH: Final = 32


@dataclass(frozen=True, slots=True)
class Sized:
    quantity: Decimal
    notional: Decimal
    risk_amount: Decimal  # the loss at the stop, fees included


def gate(pre: PreTrade) -> tuple[str, ...]:
    """Check 2, the S4-06 permission gate: every failing reason of its eight checks (empty when
    all pass). The test flag skips it; production never sets the flag (tested)."""
    if pre.gate_stub_pass:
        return ()
    return evaluate_gate(pre.gate, pre.gate_inputs)


def stop(entry: Decimal, stop_price: Decimal, bounds: StopBounds | None) -> str | None:
    """Check 3. A long's stop is below its entry, at a distance within the bounds (inclusive)."""
    if stop_price >= entry:
        return STOP_NOT_BELOW_ENTRY
    if bounds is None:
        return STOP_BOUNDS_NOT_CONFIGURED
    distance = (entry - stop_price) / entry
    if distance < bounds.min_fraction:
        return STOP_TOO_CLOSE
    if distance > bounds.max_fraction:
        return STOP_TOO_FAR
    return None


def size(
    pre: PreTrade, equity: Decimal, entry: Decimal, stop_price: Decimal, rules: SymbolRules | None
) -> Sized | str:
    """Check 4. Size at ``risk_per_trade`` with fees through ``tradecore.sizing``, or refuse."""
    if pre.risk_per_trade is None:
        return RISK_CONFIG_UNKNOWN
    if rules is None:
        return EXCHANGE_FILTERS_UNKNOWN
    result = size_long_position(
        equity=equity,
        risk_per_trade=pre.risk_per_trade,
        entry_price=entry,
        stop_price=stop_price,
        fee_rate=pre.fee_rate,
        rules=rules,
    )
    if result.rejection is Rejection.ZERO_AFTER_ROUNDING:
        return SIZE_ZERO
    if result.rejection is Rejection.BELOW_EXCHANGE_MINIMUM:
        return BELOW_EXCHANGE_MINIMUM
    return Sized(result.quantity, result.notional, result.risk_at_stop)


def exposure(
    symbol: str,
    notional: Decimal,
    equity: Decimal,
    caps: ExposureCaps | None,
    open_exposure: OpenExposure | None,
) -> str | None:
    """Check 5. With no owner-approved caps, every entry is refused (Part B brings the values)."""
    if caps is None:
        return EXPOSURE_CAPS_NOT_CONFIGURED
    if open_exposure is None:
        return EXPOSURE_UNKNOWN
    if open_exposure.pair(symbol) + notional > caps.per_pair * equity:
        return EXPOSURE_CAP_PAIR
    if open_exposure.total() + notional > caps.total * equity:
        return EXPOSURE_CAP_TOTAL
    return None


def _on(value: Decimal, increment: Decimal) -> bool:
    return floor_to_increment(value, increment) == value


def filters(
    entry: Decimal, stop_price: Decimal, quantity: Decimal, rules: SymbolRules
) -> str | None:
    """Check 6. The exchange would accept the order: prices on the tick, quantity on the step,
    at or above the minimum quantity and notional (re-checked after sizing, never rounded up)."""
    if not (_on(entry, rules.tick_size) and _on(stop_price, rules.tick_size)):
        return PRICE_OFF_TICK
    if not _on(quantity, rules.step_size):
        return QUANTITY_OFF_STEP
    if not rules.meets_minimums(quantity, entry):
        return BELOW_EXCHANGE_MINIMUM
    return None


def client_id(account_id: str, request_id: str) -> str:
    """Check 7. ``base32(sha256("approval|<account>|<request>"))[:32]``, the S4-10 scheme
    (``engine/execution/order_ids.py`` in #219): the same request always gets the same id, and
    the id only uses ``A-Z`` and ``2-7``, inside Binance's client-id pattern."""
    digest = hashlib.sha256(f"{CLIENT_ID_NAMESPACE}|{account_id}|{request_id}".encode()).digest()
    return base64.b32encode(digest).decode("ascii")[:_CLIENT_ID_LENGTH]
