"""The approved limits the pre-trade checks use, per account (S4-04 Part B, #62; A72, ADR-016).

:func:`load_limits` reads ``config/risk.toml`` through ``tradecore.config``, which refuses any
value above the approved ceilings (0.5% per trade, 30% per pair, 60% in total). A file that is
missing or invalid gives ``None``: sizing then refuses with ``risk_config_unknown`` and the caps
with ``exposure_caps_not_configured``. Nothing is ever assumed.

:func:`pre_trade` applies the caps **only** to an account whose capital row is labelled
``simulated`` (practice) or ``testnet``. Any other label, or an account whose capital is unknown,
gets no caps, so the cap check refuses it. A live account would need its own owner decision.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Final

import structlog

from riskengine.capital import CapitalState
from riskengine.checks import Exposure, ExposureCaps, PreTrade
from tradecore.config import load_risk_config
from tradecore.money import SymbolRules

__all__ = [
    "CAPPED_LABELS",
    "RISK_CONFIG_ENV",
    "Limits",
    "limits_from_env",
    "load_limits",
    "pre_trade",
]

RISK_CONFIG_ENV: Final = "TRADEPLAT_RISK_CONFIG"  # the same variable as the strategy base
CAPPED_LABELS: Final = frozenset({"simulated", "testnet"})  # A72: practice and testnet only

log = structlog.get_logger("riskengine")


@dataclass(frozen=True, slots=True)
class Limits:
    risk_per_trade: Decimal
    caps: ExposureCaps


def load_limits(path: Path) -> Limits | None:
    """The limits in ``path``, or ``None`` (every entry is refused) if it cannot be used."""
    try:
        config = load_risk_config(path)
        return Limits(
            config.risk_per_trade,
            ExposureCaps(config.max_pair_exposure, config.max_total_exposure),
        )
    except Exception as exc:  # fail closed: an unreadable limit is never replaced by a default
        log.error("risk_config_unreadable", error_type=type(exc).__name__)
        return None


def limits_from_env(env: Mapping[str, str]) -> Limits | None:
    path = env.get(RISK_CONFIG_ENV, "")
    if not path:
        log.warning("risk_config_not_set")
        return None
    return load_limits(Path(path))


def pre_trade(
    limits: Limits | None,
    state: CapitalState | None,
    *,
    exposure: Exposure | None = None,
    rules: Mapping[str, SymbolRules] | None = None,
) -> PreTrade:
    """The production inputs of the pre-trade checks for one account. ``exposure`` and ``rules``
    come from the practice books (ADR-017); without them the checks refuse."""
    if limits is None:
        return PreTrade()
    capped = state is not None and state.label in CAPPED_LABELS
    return PreTrade(
        risk_per_trade=limits.risk_per_trade,
        caps=limits.caps if capped else None,
        exposure=exposure if capped else None,
        rules=rules or {},
    )
