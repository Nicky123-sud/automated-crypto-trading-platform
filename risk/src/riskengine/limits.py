"""The limits the decisions use: the platform's and each account's own (S4-04 Part B, #62; A72,
ADR-016; TD-67, A76).

:func:`load_limits` reads ``config/risk.toml`` through ``tradecore.config``, which refuses any
value above the approved ceilings (0.5% per trade, 2% a day, 10% drawdown, 30% per pair, 60% in
total). A file that is
missing or invalid gives ``None``: sizing then refuses with ``risk_config_unknown`` and the caps
with ``exposure_caps_not_configured``. Nothing is ever assumed.

:func:`pre_trade` applies the caps **only** to an account whose capital row is labelled
``simulated`` (practice) or ``testnet``. Any other label, or an account whose capital is unknown,
gets no caps, so the cap check refuses it. A live account would need its own owner decision.

TD-67: an account may choose a stricter risk per trade, daily loss and drawdown.
:func:`read_account_values` asks the database for the ones in force now, and :func:`strictest` takes
the lower of the platform's value and the account's, one by one. Every account has a row, so no row
means unreadable (``None``), and the pipeline refuses with ``account_limits_unknown``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.capital import CapitalState
from riskengine.checks import Exposure, ExposureCaps, PreTrade
from tradecore.config import APPROVED_CEILINGS, load_risk_config
from tradecore.money import MoneyError, SymbolRules

__all__ = [
    "CAPPED_LABELS",
    "CEILINGS",
    "RISK_CONFIG_ENV",
    "Limits",
    "Values",
    "limits_from_env",
    "load_limits",
    "pre_trade",
    "read_account_values",
    "strictest",
]

RISK_CONFIG_ENV: Final = "TRADEPLAT_RISK_CONFIG"  # the same variable as the strategy base
CAPPED_LABELS: Final = frozenset({"simulated", "testnet"})  # A72: practice and testnet only

log = structlog.get_logger("riskengine")


@dataclass(frozen=True, slots=True)
class Values:
    """The three limits an account can make stricter; a value above the approved one raises."""

    risk_per_trade: Decimal
    daily_loss_limit: Decimal
    max_drawdown: Decimal

    def __post_init__(self) -> None:
        for name in ("risk_per_trade", "daily_loss_limit", "max_drawdown"):
            if not Decimal(0) < getattr(self, name) <= APPROVED_CEILINGS[name]:
                raise MoneyError(f"{name} must be above 0 and at most {APPROVED_CEILINGS[name]}")


CEILINGS: Final = Values(
    APPROVED_CEILINGS["risk_per_trade"],
    APPROVED_CEILINGS["daily_loss_limit"],
    APPROVED_CEILINGS["max_drawdown"],
)


@dataclass(frozen=True, slots=True)
class Limits:
    """The platform's limits, from ``config/risk.toml``."""

    values: Values
    caps: ExposureCaps


def strictest(first: Values, second: Values) -> Values:
    return Values(
        min(first.risk_per_trade, second.risk_per_trade),
        min(first.daily_loss_limit, second.daily_loss_limit),
        min(first.max_drawdown, second.max_drawdown),
    )


_IN_FORCE: Final = text(
    "SELECT risk_per_trade, daily_loss_limit, max_drawdown"
    " FROM account_risk_limits_in_force(:a, clock_timestamp())"
)


async def read_account_values(conn: AsyncConnection, account_id: UUID) -> Values | None:
    """The account's own limits in force now, by the database clock; ``None``: unreadable."""
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )
    row = (await conn.execute(_IN_FORCE, {"a": account_id})).first()
    return None if row is None else Values(Decimal(row[0]), Decimal(row[1]), Decimal(row[2]))


def load_limits(path: Path) -> Limits | None:
    """The limits in ``path``, or ``None`` (every entry is refused) if it cannot be used."""
    try:
        config = load_risk_config(path)
        return Limits(
            Values(config.risk_per_trade, config.daily_loss_limit, config.max_drawdown),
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
        risk_per_trade=limits.values.risk_per_trade,
        caps=limits.caps if capped else None,
        exposure=exposure if capped else None,
        rules=rules or {},
    )
