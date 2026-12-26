"""An unverified environment starts no new risk and never blocks reducing it (S2-16 Part B, #277).

The answer is the one the dashboard shows: :func:`tradecore.environment_source.read_environment`
over ``TRADING_MODE``, ``API_ENV`` and ``TRADEPLAT_ENGINE_CONFIG``, read again for every decision.
Unset, unreadable or inconsistent is ``unverified``, and then an entry is refused with
``environment_unverified`` and the reasons.

:data:`EXPOSURE_INCREASING` is the owner's classification (10 Dec 2026, 18:47 UTC). Today the
service decides one of these actions, the entry; the order-path tickets (S4-08, S4-10, S4-11, S4-15,
S6-05) reuse the table for the others. An action that is not in it is refused.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final, Literal

import structlog

from tradecore.environment import Environment
from tradecore.environment_source import read_environment

__all__ = [
    "ENVIRONMENT_UNVERIFIED",
    "EXPOSURE_INCREASING",
    "UNSET",
    "Action",
    "environment_from_env",
    "refusal",
]

ENVIRONMENT_UNVERIFIED: Final = "environment_unverified"
UNSET: Final = Environment("unverified", ("mode_unset",))

Action = Literal[
    "entry",
    "increase_position",
    "start_strategy",
    "close_position",
    "reduce_position",
    "cancel_resting_entry",
    "emergency_reduction",
    "place_protective_stop",
]

# A confirmed protective stop is deliberately absent: cancelling one is never automatic, whatever
# the environment, and is never assumed to reduce risk.
EXPOSURE_INCREASING: Final[Mapping[str, bool]] = MappingProxyType(
    {
        "entry": True,
        "increase_position": True,
        "start_strategy": True,
        "close_position": False,
        "reduce_position": False,
        "cancel_resting_entry": False,
        "emergency_reduction": False,
        "place_protective_stop": False,
    }
)

log = structlog.get_logger("riskengine")


def refusal(action: Action, environment: Environment) -> tuple[str, ...]:
    """Why ``action`` is refused in ``environment``: empty when this check allows it."""
    if environment.verified or not EXPOSURE_INCREASING.get(action, True):
        return ()
    return (ENVIRONMENT_UNVERIFIED, *(f"environment:{reason}" for reason in environment.reasons))


def environment_from_env(environ: Mapping[str, str] = os.environ) -> Environment:
    """The verified environment now, from the service's settings. Never raises."""
    path = environ.get("TRADEPLAT_ENGINE_CONFIG")
    return read_environment(
        environ.get("TRADING_MODE"),
        environ.get("API_ENV", "production"),
        Path(path) if path else None,
        lambda event, error_type: log.warning(event, error_type=error_type),
    )
