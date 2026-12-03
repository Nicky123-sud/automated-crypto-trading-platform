"""Risk configuration loaded from ``config/risk.toml``.

The approved ceilings (decision register A3, A4, A5) are a fail-closed guard: a config file that
asks for more risk than the owner approved is refused. Lower values are allowed.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from tradecore.money import MoneyError, to_decimal

__all__ = ["APPROVED_CEILINGS", "RiskConfig", "load_risk_config"]

APPROVED_CEILINGS: dict[str, Decimal] = {
    "risk_per_trade": Decimal("0.005"),
    "max_drawdown": Decimal("0.10"),
    "daily_loss_limit": Decimal("0.02"),
}


@dataclass(frozen=True, slots=True)
class RiskConfig:
    risk_per_trade: Decimal
    max_drawdown: Decimal
    daily_loss_limit: Decimal


def _parse(raw: dict[str, object], key: str) -> Decimal:
    if key not in raw:
        raise MoneyError(f"risk config is missing {key!r}")
    value = raw[key]
    if not isinstance(value, str):
        raise MoneyError(f"{key} must be a quoted decimal string, got {type(value).__name__}")
    parsed = to_decimal(value, name=key)
    if parsed <= 0:
        raise MoneyError(f"{key} must be > 0, got {parsed}")
    if parsed > APPROVED_CEILINGS[key]:
        raise MoneyError(
            f"{key}={parsed} exceeds the approved ceiling {APPROVED_CEILINGS[key]}; "
            "changing it needs an ADR and the owner's written approval"
        )
    return parsed


def load_risk_config(path: Path) -> RiskConfig:
    with path.open("rb") as handle:
        raw = tomllib.load(handle)
    unknown = set(raw) - set(APPROVED_CEILINGS)
    if unknown:
        raise MoneyError(f"unknown risk config keys: {sorted(unknown)}")
    return RiskConfig(
        risk_per_trade=_parse(raw, "risk_per_trade"),
        max_drawdown=_parse(raw, "max_drawdown"),
        daily_loss_limit=_parse(raw, "daily_loss_limit"),
    )
