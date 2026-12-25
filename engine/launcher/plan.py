"""What the bot should run: the one approved configuration in force, or cash (S4-23, ADR-018).

:func:`plan_of` turns the risk service's answer into a :class:`Plan`; :func:`render` writes the
files Freqtrade starts from. Standard library only, no Freqtrade import, so both are tested on the
host. Cash means ``NoSignalStrategy``: no entry is ever signalled, while open positions keep their
stops, are still closed, and are still reported.

Everything unclear is cash, with one fixed reason word. In particular two strategies in force are
cash: one bot runs one strategy, and choosing between them is the owner's decision.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Final

__all__ = [
    "APPROVED_FILE",
    "CASH_STRATEGY",
    "CONFIG_FILE",
    "Approved",
    "Plan",
    "class_name",
    "plan_of",
    "render",
]

CASH_STRATEGY: Final = "no_signal_strategy"
<<<<<<< HEAD
TIMEFRAMES: Final = ("5m", "15m", "1h", "4h", "1d")  # the sizes an approval may name (TD-49)
=======
>>>>>>> origin/main
CASH_VERSION: Final = "none"  # never the version of an approved configuration (those are numbers)
CONFIG_FILE: Final = "config.json"
APPROVED_FILE: Final = "approved.json"  # what engine.launcher.check compares the strategy with

# Why the bot stays in cash. Fixed words: they reach the log and the bot's REST API.
NONE_APPROVED: Final = "no_approved_configuration"
INVALID: Final = "configuration_invalid"
SEVERAL: Final = "several_strategies_in_force"
UNKNOWN_STRATEGY: Final = "strategy_not_available"


@dataclass(frozen=True)
class Approved:
    strategy: str
    version: int
    pairs: tuple[str, ...]
    allocation: Decimal
    params: Mapping[str, Decimal]
<<<<<<< HEAD
    timeframe: str  # the candle size
=======
>>>>>>> origin/main


@dataclass(frozen=True)
class Plan:
    """An approved configuration to run, or the reason there is none."""

    approved: Approved | None = None
    cash_reason: str | None = None

    @property
    def strategy(self) -> str:
        return CASH_STRATEGY if self.approved is None else self.approved.strategy

    @property
    def version(self) -> str:
        """What the bot names in every risk request."""
        return CASH_VERSION if self.approved is None else str(self.approved.version)

    @property
    def status(self) -> str:
        """In words, without any parameter or allocation (A32)."""
        if self.approved is None:
            return f"cash: {self.cash_reason}"
        return f"{self.approved.strategy} version {self.approved.version} (approved)"


def class_name(strategy: str) -> str:
    """``trend_ema_rsi`` -> ``TrendEmaRsi`` (the inverse of ``risk_http.strategy_name``)."""
    return "".join(part.capitalize() for part in strategy.split("_"))


def _approved(raw: Mapping[str, Any]) -> Approved:
    """The service has validated these already; a wrong shape raises and means cash."""
    params = {str(name): Decimal(value) for name, value in raw["params"].items()}
    found = Approved(
        strategy=str(raw["strategy"]),
        version=int(raw["version"]),
        pairs=tuple(str(pair) for pair in raw["pairs"]),
        allocation=Decimal(raw["allocation"]),
        params=params,
<<<<<<< HEAD
        timeframe=str(raw["timeframe"]),
    )
    if found.timeframe not in TIMEFRAMES:
        raise ValueError("unknown candle size")
=======
    )
>>>>>>> origin/main
    if not found.pairs or not 0 < found.allocation <= 1:
        raise ValueError("pairs or allocation out of range")
    return found


def plan_of(answer: Mapping[str, Any], strategies: Path) -> Plan:
    """The plan for one verified answer; ``strategies`` holds one ``<strategy>.py`` each."""
    found, invalid = answer.get("configurations"), answer.get("invalid")
    if not isinstance(found, list) or invalid != 0:
        return Plan(cash_reason=INVALID)
    if not found:
        return Plan(cash_reason=NONE_APPROVED)
    if len(found) > 1:
        return Plan(cash_reason=SEVERAL)
    try:
        approved = _approved(found[0])
    except (KeyError, TypeError, ValueError, AttributeError, InvalidOperation):
        return Plan(cash_reason=INVALID)
    available = {path.stem for path in strategies.glob("*.py")} - {CASH_STRATEGY}
    if approved.strategy not in available:
        return Plan(cash_reason=UNKNOWN_STRATEGY)
    return Plan(approved=approved)


def render(plan: Plan, base: Mapping[str, Any], strategies: Path, work: Path) -> Path:
    """Write the bot's settings for ``plan`` into ``work`` (private to the bot's user) and return
    the configuration file. ``base`` is the committed dry-run configuration; only the strategy, its
<<<<<<< HEAD
    pairs, its candle size, its share of the balance and the initial state change.
=======
    pairs, its share of the balance and the initial state change.
>>>>>>> origin/main

    Freqtrade reads numbers as floats, so this is where the Decimals become JSON numbers;
    ``engine.launcher.check`` then proves that Freqtrade holds exactly the approved values."""
    code = work / "strategies"
    code.mkdir(mode=0o700)
    shutil.copyfile(strategies / f"{plan.strategy}.py", code / f"{plan.strategy}.py")
    config = {
        **base,
        "strategy": class_name(plan.strategy),
        # The bot runs as soon as it starts: in cash without an approval, else with the one the
        # owner gave with a hardware key. Nobody starts it by hand; a halt is what stops entries.
        "initial_state": "running",
    }
    if plan.approved is not None:
<<<<<<< HEAD
        config["timeframe"] = plan.approved.timeframe  # overrides the strategy's own
=======
>>>>>>> origin/main
        config["tradable_balance_ratio"] = float(plan.approved.allocation)
        config["exchange"] = {**base["exchange"], "pair_whitelist": list(plan.approved.pairs)}
        params = plan.approved.params
        approved = {name: format(value, "f") for name, value in params.items()}
        _write(work / APPROVED_FILE, approved)
        numbers = {
            name: int(value) if value == value.to_integral_value() else float(value)
            for name, value in params.items()
        }
        _write(
            code / f"{plan.strategy}.json",
            {"strategy_name": config["strategy"], "params": {"buy": numbers}},
        )
    _write(work / CONFIG_FILE, config)
    return work / CONFIG_FILE


def _write(path: Path, content: Mapping[str, Any]) -> None:
    path.touch(mode=0o600)
    path.write_text(json.dumps(content), encoding="utf-8")
