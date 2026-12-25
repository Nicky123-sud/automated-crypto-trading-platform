"""Reads what :func:`tradecore.environment.verify` compares (S2-16, #277).

One reader for the API and the risk service, so both give the same answer for the same settings:
the declared ``TRADING_MODE``, the deployment (``API_ENV``) and the bot's configuration file,
checked by the bot's own start guard (``engine/guard``, copied into both images). The file is read
again on every call. Anything missing, unreadable or failing is ``unverified``; nothing here raises,
and an error is reported by its type only, never with a path or content.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final

from tradecore.environment import Environment, Facts, verify

__all__ = ["MAX_CONFIG_BYTES", "read_environment"]

MAX_CONFIG_BYTES: Final = 1_000_000


def _engine_config(
    path: Path | None, report: Callable[[str, str], None]
) -> tuple[Mapping[str, Any] | None, list[str] | None]:
    """The bot's configuration and the start guard's findings; ``None`` for what cannot be read."""
    try:
        from engine.guard.validate_config import problems  # noqa: PLC0415 - missing: unverified

        if path is None:
            return None, None
        with path.open("rb") as handle:
            raw = handle.read(MAX_CONFIG_BYTES + 1)
        config = json.loads(raw) if len(raw) <= MAX_CONFIG_BYTES else None
        return (config, problems(config)) if isinstance(config, dict) else (None, None)
    except Exception as exc:
        report("engine_config_unreadable", type(exc).__name__)
        return None, None


def read_environment(
    declared: str | None,
    deployment: str,
    engine_config: Path | None,
    report: Callable[[str, str], None],
) -> Environment:
    """The verified environment now. Never raises. ``report(event, error_type)`` logs a failure."""
    try:
        config, found = _engine_config(engine_config, report)
        return verify(Facts(declared, deployment, config, found))
    except Exception as exc:
        report("environment_check_failed", type(exc).__name__)
        return Environment("unverified", ("check_failed",))
