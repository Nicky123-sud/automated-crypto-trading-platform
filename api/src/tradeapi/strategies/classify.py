"""What a strategy configuration is, its canonical hash, and whether a change increases risk
(S3-09a, FR-32). Decimal only; the server decides, never the client (decision 2).

A change is **risk-increasing** if any of these holds, compared with the configuration that is
effective now (no effective configuration: going from cash to trading is an increase):

- a pair that the effective configuration does not trade;
- a larger allocation;
- a wider stop (``stop_distance`` larger);
- another candle size (TD-49);
- any other parameter added, removed or changed (an unknown field counts as an increase).

Risk limits are never configured here (they stay in ``config/risk.toml`` under the approved
ceilings): a parameter named like one is refused.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Final

__all__ = [
    "MAX_PARAMS",
    "PAIRS",
    "RISK_LIMIT_KEYS",
    "TIMEFRAMES",
    "ConfigContent",
    "ConfigError",
    "config_hash",
    "content",
    "risk_increasing",
]

PAIRS: Final = ("BTC/USDT", "ETH/USDT", "BNB/USDT")  # A30, ADR-013
TIMEFRAMES: Final = ("5m", "15m", "1h", "4h", "1d")  # the researched candle sizes (S3-14)
UNNAMED_TIMEFRAME: Final = "5m"  # how a configuration from before TD-49 is read
MAX_PARAMS: Final = 40
# Risk limits are not editable here (decision 3): their names are refused as parameters.
RISK_LIMIT_KEYS: Final = frozenset(
    {
        "risk_per_trade",
        "max_drawdown",
        "daily_loss",
        "daily_loss_limit",
        "capital_floor",
        "max_exposure",
        "leverage",
    }
)
# A wider stop (a larger distance) is riskier; every other parameter change is an increase.
WIDER_IS_RISKIER: Final = frozenset({"stop_distance"})
_KEY: Final = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_DECIMAL: Final = re.compile(r"^-?\d{1,20}(\.\d{1,18})?$")


class ConfigError(ValueError):
    """The proposed configuration is not acceptable; the message names why."""


@dataclass(frozen=True)
class ConfigContent:
    pairs: tuple[str, ...]  # sorted, unique
    allocation: Decimal
    params: Mapping[str, Decimal]
    timeframe: str | None = None  # None only for one proposed before TD-49

    @property
    def candle_size(self) -> str:
        return self.timeframe or UNNAMED_TIMEFRAME


def _decimal(name: str, value: object) -> Decimal:
    if not isinstance(value, str) or not _DECIMAL.match(value):
        raise ConfigError(f'{name} must be a Decimal string (for example "0.02"), never a number')
    try:
        return Decimal(value)
    except InvalidOperation:  # pragma: no cover - the pattern already excludes it
        raise ConfigError(f"{name} is not a decimal") from None


def content(
    pairs: Sequence[str],
    allocation: object,
    params: Mapping[str, object],
    timeframe: str | None = None,
) -> ConfigContent:
    """Validate a proposal; raise :class:`ConfigError` naming the first problem."""
    if timeframe is not None and timeframe not in TIMEFRAMES:
        raise ConfigError(f"timeframe must be one of {list(TIMEFRAMES)}")
    if not pairs:
        raise ConfigError("name at least one pair")
    unknown = sorted(set(pairs) - set(PAIRS))
    if unknown:
        raise ConfigError(f"pairs {unknown} are not approved; only {list(PAIRS)} (A30)")
    if len(set(pairs)) != len(pairs):
        raise ConfigError("a pair is named twice")
    share = _decimal("allocation", allocation)
    if not Decimal(0) < share <= Decimal(1):
        raise ConfigError("allocation must be above 0 and at most 1 (a fraction of equity)")
    if len(params) > MAX_PARAMS:
        raise ConfigError(f"at most {MAX_PARAMS} parameters")
    values: dict[str, Decimal] = {}
    for key, value in params.items():
        if not _KEY.match(key):
            raise ConfigError(f"parameter name {key!r} must be snake_case")
        if key in RISK_LIMIT_KEYS:
            raise ConfigError(f"{key} is a risk limit; risk limits are not configured here")
        values[key] = _decimal(key, value)
    if "stop_distance" in values and values["stop_distance"] <= 0:
        raise ConfigError("stop_distance must be above 0")
    return ConfigContent(tuple(sorted(pairs)), share, dict(sorted(values.items())), timeframe)


def _text(value: Decimal) -> str:
    normal = value.normalize()
    return format(normal, "f")


def config_hash(strategy: str, config: ConfigContent) -> str:
    """SHA-256 of the canonical configuration: what an approval is bound to."""
    canonical = {
        "strategy": strategy,
        "pairs": list(config.pairs),
        "allocation": _text(config.allocation),
        "params": {k: _text(v) for k, v in sorted(config.params.items())},
    }
    if config.timeframe is not None:  # absent before TD-49, so those hashes stay what they were
        canonical["timeframe"] = config.timeframe
    data = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def risk_increasing(proposed: ConfigContent, effective: ConfigContent | None) -> bool:
    """True if ``proposed`` adds risk compared with ``effective`` (see the module text)."""
    if effective is None:
        return True
    new_pair = bool(set(proposed.pairs) - set(effective.pairs))
    return (
        new_pair
        or proposed.candle_size != effective.candle_size
        or proposed.allocation > effective.allocation
        or any(
            _param_increases(key, proposed.params.get(key), effective.params.get(key))
            for key in set(proposed.params) | set(effective.params)
        )
    )


def _param_increases(key: str, new: Decimal | None, old: Decimal | None) -> bool:
    if new is None or old is None:
        return True  # added or removed: unknown effect, treated as an increase
    if key in WIDER_IS_RISKIER:
        return new > old
    return new != old
