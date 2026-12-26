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

from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, Request
from pydantic import BaseModel

from tradeapi.rbac import Declaration, requires
from tradeapi.settings import Settings
from tradecore import environment_source
from tradecore.environment import Environment, Mode

__all__ = ["log_environment", "read_environment", "router"]

log = structlog.get_logger("tradeapi")

router = APIRouter(prefix="/api/v1", tags=["system"])


class EnvironmentOut(BaseModel):
    mode: Mode
    verified: bool
    exchange: str | None
    checked_at: str
    reasons: list[str]


def read_environment(settings: Settings) -> Environment:
    """The verified environment now. Never raises."""
    return environment_source.read_environment(
        settings.trading_mode,
        settings.env,
        settings.engine_config,
        lambda event, error_type: log.warning(event, error_type=error_type),
    )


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
