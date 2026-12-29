"""The trade-permission gate (S4-06 Part A, #64; ADR-008, Provisional): eight independent checks.

Cash is the default: an entry is sized only when **all eight** conditions pass. Each check is
independent and returns ``None`` (pass) or fixed reasons; every failing reason is reported, not
only the first. A check that raises refuses with ``<check>_error``.

**No threshold value is invented.** Every threshold comes from the versioned configuration
(``config/permission_gate.toml``, :func:`load`), and only once the owner has approved it
(``approved = true``). A missing, unapproved or malformed value refuses with
``<check>_not_configured``; a configuration that cannot be read refuses every check
(``permission_gate_config_unreadable``). An input the service does not have yet refuses with
``<check>_input_unavailable``: nothing is assumed. No threshold is approved yet, so
every entry is refused here, with every reason. ``riskengine.market`` measures the inputs of checks
4, 5 and 6 for a practice account (ADR-019), and ``riskengine.losses`` those of check 2; the others
still have no source, except ``config_effective``.

The checks (ADR-008):

1. ``strategy_approved``: a G2-pass record and an approved, effective configuration (S3-09).
2. ``strategy_pause``: not in its own pause (P11: loss of a fraction of the allocation, or
   consecutive losses; both thresholds from config).
3. ``regime``: the current regime is one the strategy was validated in. Labels come from S5-09
   Part A's rule, which is still **proposed** (#223): a refusal says so
   (``regime_not_validated_rule_proposed``).
4. ``volatility``: ATR % inside the validated band.
5. ``liquidity``: spread at most the limit; book depth within 0.5% at least ``k`` x order size.
6. ``data_health``: data no older than the configured age; the exchange healthy.
7. ``ml_drift``: passes while no model is shipped (none is); otherwise needs a drift reading.
8. ``edge``: expected edge at least the configured multiple of the round-trip cost (S3-03).

Everything numeric is ``Decimal`` parsed from strings; a float, a bool or a wrong type in the
configuration is malformed (refuses), never coerced.
"""

from __future__ import annotations

import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Final

__all__ = [
    "CHECKS",
    "CONFIG_UNREADABLE",
    "THRESHOLDS",
    "GateConfig",
    "GateInputs",
    "evaluate",
    "load",
    "parse",
    "thresholds",
]

CHECKS: Final = (
    "strategy_approved",
    "strategy_pause",
    "regime",
    "volatility",
    "liquidity",
    "data_health",
    "ml_drift",
    "edge",
)
CONFIG_UNREADABLE: Final = "permission_gate_config_unreadable"

# The threshold keys each check needs, all ``Decimal`` strings except ``validated_regimes``
# (a list of labels). These are the values the owner approves; none has a default.
THRESHOLDS: Final[Mapping[str, tuple[str, ...]]] = {
    "strategy_approved": (),
    "strategy_pause": ("max_loss_fraction_of_allocation", "max_consecutive_losses"),
    "regime": ("validated_regimes",),
    "volatility": ("atr_pct_min", "atr_pct_max"),
    "liquidity": ("spread_max_fraction", "depth_band_fraction", "depth_min_multiple"),
    "data_health": ("max_data_age_seconds",),
    "ml_drift": (),
    "edge": ("min_edge_to_cost",),
}
REGIME_LABELS: Final = frozenset({"sideways", "range", "trend", "unknown"})
REGIME_RULE_STATUS: Final = "proposed"  # S5-09 Part A / #223: the owner deferred the rule
ML_MODEL_SHIPPED: Final = False  # S5-05..S5-08 not shipped: drift cannot be measured yet


class ConfigError(ValueError):
    """The gate configuration is malformed (refuse; never coerce a value)."""


@dataclass(frozen=True)
class GateConfig:
    """Approved thresholds per check. ``values[check]`` is absent when not configured."""

    approved: bool = False
    values: Mapping[str, Mapping[str, object]] = field(default_factory=dict)


@dataclass(frozen=True)
class GateInputs:
    """What the service knows about the entry's conditions; ``None`` means not available."""

    g2_passed: bool | None = None
    config_effective: bool | None = None
    allocation_loss_fraction: Decimal | None = None
    consecutive_losses: int | None = None
    regime: str | None = None
    tested_regimes: frozenset[str] | None = None  # those the strategy's own passed test supports
    atr_pct: Decimal | None = None
    spread_fraction: Decimal | None = None
    depth_multiple: Decimal | None = None  # book depth within the band / order size
    data_age_seconds: Decimal | None = None
    exchange_healthy: bool | None = None
    drift_detected: bool | None = None
    expected_edge: Decimal | None = None
    round_trip_cost: Decimal | None = None


def _decimal(raw: object, name: str) -> Decimal:
    if isinstance(raw, bool) or not isinstance(raw, str):
        raise ConfigError(f"{name}: a decimal string")
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ConfigError(f"{name}: not a decimal") from None
    if not value.is_finite() or value < 0:
        raise ConfigError(f"{name}: a finite, non-negative decimal")
    return value


def parse(document: Mapping[str, object]) -> GateConfig:
    """Validate a parsed TOML document; raises :class:`ConfigError` on any malformed value."""
    approved = document.get("approved", False)
    if not isinstance(approved, bool):
        raise ConfigError("approved: true or false")
    values: dict[str, dict[str, object]] = {}
    for check in CHECKS:
        section = document.get(check)
        if section is None:
            continue
        if not isinstance(section, dict):
            raise ConfigError(f"{check}: a table")
        parsed: dict[str, object] = {}
        for key in THRESHOLDS[check]:
            if key not in section:
                continue
            raw = section[key]
            if key == "validated_regimes":
                if not isinstance(raw, list) or not raw or not set(raw) <= REGIME_LABELS:
                    raise ConfigError(f"{check}.{key}: a non-empty list of known labels")
                parsed[key] = frozenset(raw)
            else:
                parsed[key] = _decimal(raw, f"{check}.{key}")
        unknown = set(section) - set(THRESHOLDS[check])
        if unknown:
            raise ConfigError(f"{check}: unknown keys {sorted(unknown)}")
        values[check] = parsed
    return GateConfig(approved, values)


def load(path: Path) -> GateConfig:
    """Read and validate the configuration file; raises on an unreadable or malformed file."""
    with path.open("rb") as handle:
        return parse(tomllib.load(handle))


def thresholds(config: GateConfig, check: str) -> Mapping[str, object] | None:
    """The check's thresholds when every key is present and the owner approved them."""
    needed = THRESHOLDS[check]
    section = config.values.get(check, {})
    if needed and (not config.approved or any(key not in section for key in needed)):
        return None
    return section


def _d(t: Mapping[str, object], key: str) -> Decimal:
    value = t[key]
    if not isinstance(value, Decimal):
        raise ConfigError(f"{key}: not a parsed decimal")
    return value


def _strategy_approved(t: Mapping[str, object], i: GateInputs) -> tuple[str, ...]:
    out = []
    if i.g2_passed is None or i.config_effective is None:
        out.append("strategy_approved_input_unavailable")
    if i.g2_passed is False:
        out.append("strategy_no_g2_pass")
    if i.config_effective is False:
        out.append("strategy_config_not_effective")
    return tuple(out)


def _strategy_pause(t: Mapping[str, object], i: GateInputs) -> tuple[str, ...]:
    if i.allocation_loss_fraction is None or i.consecutive_losses is None:
        return ("strategy_pause_input_unavailable",)
    max_loss = _d(t, "max_loss_fraction_of_allocation")
    max_losses = _d(t, "max_consecutive_losses")
    if i.allocation_loss_fraction >= max_loss or Decimal(i.consecutive_losses) >= max_losses:
        return ("strategy_paused",)
    return ()


def _regime(t: Mapping[str, object], i: GateInputs) -> tuple[str, ...]:
    """ADR-019 question 7: the approved list and the strategy's own test must both allow it."""
    if i.regime is None or i.tested_regimes is None:
        return ("regime_input_unavailable",)
    validated = t["validated_regimes"]
    if not isinstance(validated, frozenset):
        raise ConfigError("validated_regimes: not a parsed set")
    out = []
    if i.regime not in validated:
        proposed = REGIME_RULE_STATUS == "proposed"
        out.append("regime_not_validated_rule_proposed" if proposed else "regime_not_validated")
    if i.regime not in i.tested_regimes:
        out.append("regime_not_tested")
    return tuple(out)


def _volatility(t: Mapping[str, object], i: GateInputs) -> tuple[str, ...]:
    if i.atr_pct is None:
        return ("volatility_input_unavailable",)
    low, high = _d(t, "atr_pct_min"), _d(t, "atr_pct_max")
    return () if low <= i.atr_pct <= high else ("volatility_out_of_band",)


def _liquidity(t: Mapping[str, object], i: GateInputs) -> tuple[str, ...]:
    if i.spread_fraction is None or i.depth_multiple is None:
        return ("liquidity_input_unavailable",)
    spread_max, depth_min = _d(t, "spread_max_fraction"), _d(t, "depth_min_multiple")
    out = []
    if i.spread_fraction > spread_max:
        out.append("spread_too_wide")
    if i.depth_multiple < depth_min:
        out.append("depth_too_thin")
    return tuple(out)


def _data_health(t: Mapping[str, object], i: GateInputs) -> tuple[str, ...]:
    if i.data_age_seconds is None or i.exchange_healthy is None:
        return ("data_health_input_unavailable",)
    max_age = _d(t, "max_data_age_seconds")
    out = []
    if i.data_age_seconds > max_age:
        out.append("data_stale")
    if not i.exchange_healthy:
        out.append("exchange_unhealthy")
    return tuple(out)


def _ml_drift(t: Mapping[str, object], i: GateInputs) -> tuple[str, ...]:
    if not ML_MODEL_SHIPPED:
        return ()  # ADR-008: passes while no model is shipped
    if i.drift_detected is None:  # pragma: no cover - once a model ships (S5-08)
        return ("ml_drift_input_unavailable",)
    return ("ml_drift_detected",) if i.drift_detected else ()  # pragma: no cover


def _edge(t: Mapping[str, object], i: GateInputs) -> tuple[str, ...]:
    if i.expected_edge is None or i.round_trip_cost is None:
        return ("edge_input_unavailable",)
    multiple = _d(t, "min_edge_to_cost")
    return () if i.expected_edge >= multiple * i.round_trip_cost else ("edge_below_cost",)


_RUN: Final[Mapping[str, Callable[[Mapping[str, object], GateInputs], tuple[str, ...]]]] = {
    "strategy_approved": _strategy_approved,
    "strategy_pause": _strategy_pause,
    "regime": _regime,
    "volatility": _volatility,
    "liquidity": _liquidity,
    "data_health": _data_health,
    "ml_drift": _ml_drift,
    "edge": _edge,
}


def evaluate(config: GateConfig | None, inputs: GateInputs) -> tuple[str, ...]:
    """Every failing reason of the eight checks, in check order; empty only when all pass."""
    if config is None:
        return (CONFIG_UNREADABLE,)
    reasons: list[str] = []
    for check in CHECKS:
        try:
            approved = thresholds(config, check)
            if approved is None:
                reasons.append(f"{check}_not_configured")
                continue
            reasons.extend(_RUN[check](approved, inputs))
        except Exception:
            reasons.append(f"{check}_error")
    return tuple(reasons)
