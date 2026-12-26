"""Which trading environment this is (S2-16 Part A, #277). Read only.

``GET /api/v1/environment`` (any signed-in user): the declared ``TRADING_MODE`` checked by
:func:`tradecore.environment.verify` against the configuration the bot starts with, using the bot's
own start guard (``engine/guard``). It is read again on every request. Anything missing, unreadable
or inconsistent, and any error here, answers ``unverified``, never a guess. No answer and no log
line contains a host, URL, path, key or account id.

The exchange-key check (``tradeapi.keys.check``) is not configurable: its one host, the testnet, is
fixed in code, so it is not part of the configuration checked here.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Final

import structlog
from fastapi import APIRouter, Request
from pydantic import BaseModel

from tradeapi.rbac import Declaration, requires
from tradeapi.settings import Settings
from tradecore.environment import Environment, Facts, Mode, verify

__all__ = ["log_environment", "read_environment", "router"]

MAX_CONFIG_BYTES: Final = 1_000_000
log = structlog.get_logger("tradeapi")

router = APIRouter(prefix="/api/v1", tags=["system"])


class EnvironmentOut(BaseModel):
    mode: Mode
    verified: bool
    exchange: str | None
    checked_at: str
    reasons: list[str]


def _engine_config(settings: Settings) -> tuple[Mapping[str, Any] | None, list[str] | None]:
    """The bot's configuration and the start guard's findings; ``None`` for what cannot be read."""
    try:
        from engine.guard.validate_config import problems  # noqa: PLC0415 - missing: unverified

        if settings.engine_config is None:
            return None, None
        with settings.engine_config.open("rb") as handle:
            raw = handle.read(MAX_CONFIG_BYTES + 1)
        config = json.loads(raw) if len(raw) <= MAX_CONFIG_BYTES else None
        return (config, problems(config)) if isinstance(config, dict) else (None, None)
    except Exception as exc:
        log.warning("engine_config_unreadable", error_type=type(exc).__name__)
        return None, None


def read_environment(settings: Settings) -> Environment:
    """The verified environment now. Never raises."""
    try:
        config, found = _engine_config(settings)
        return verify(Facts(settings.trading_mode, settings.env, config, found))
    except Exception as exc:
        log.error("environment_check_failed", error_type=type(exc).__name__)
        return Environment("unverified", ("check_failed",))


def log_environment(settings: Settings) -> None:
    """One line at start; ``unverified`` is a warning, never a crash."""
    found = read_environment(settings)
    write = log.info if found.verified else log.warning
    write("trading_environment", mode=found.mode, reasons=list(found.reasons))


@router.get(
    "/environment", response_model=EnvironmentOut, dependencies=[requires(Declaration.SESSION)]
)
def environment(request: Request) -> EnvironmentOut:
    found = read_environment(request.app.state.settings)
    return EnvironmentOut(
        mode=found.mode,
        verified=found.verified,
        exchange=found.exchange,
        checked_at=datetime.now(tz=UTC).isoformat(),
        reasons=list(found.reasons),
    )
