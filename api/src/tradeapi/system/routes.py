"""Component health and the bot's state (S2-17, #290). Reads only; nothing here can start a bot.

- ``GET /api/v1/system/health`` (any signed-in user): each component is ``healthy``,
  ``unavailable`` or ``unknown``. A check that fails, times out or answers something unexpected is
  never healthy, and one that is not configured is ``unknown``.
- ``GET /api/v1/bot`` (the active account): the state of the one dry-run bot, for the account it is
  bound to only (``FREQTRADE_DRYRUN_ACCOUNT_ID``, as in S2-08). Every other account gets
  ``unavailable``. ``mode`` is ``practice`` only when the bot itself reports ``dry_run: true``;
  anything else is ``unverified``.

Live prices are not a component here: TD-11 lets only the market module read the price stream,
so the dashboard derives that row from ``GET /api/v1/prices``.

No answer contains a host, URL, port, key or account id.
"""

from __future__ import annotations

import asyncio
import http.client
from collections.abc import Mapping
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any, Final, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from pydantic import BaseModel

from tradeapi.freqtrade_client import FreqtradeUnavailable, get_json
from tradeapi.health import Check, run_checks
from tradeapi.rbac import Authz, Declaration, requires
from tradeapi.settings import Settings

__all__ = ["router"]

State = Literal["healthy", "unavailable", "unknown"]
Name = Literal["database", "redis", "migrations", "risk_service", "bot"]
BotState = Literal["running", "paused", "stopped", "unknown"]
BOT_STATES: Final[dict[str, BotState]] = {
    "running": "running",
    "paused": "paused",
    "stopped": "stopped",
}
PLACEHOLDER_STRATEGY: Final = "NoSignalStrategy"
TIMEOUT_SECONDS: Final = 2

router = APIRouter(prefix="/api/v1", tags=["system"])


class Component(BaseModel):
    name: Name
    state: State
    reason: str | None = None


class SystemHealthOut(BaseModel):
    checked_at: str
    components: list[Component]


class BotOut(BaseModel):
    source: Literal["simulated", "unavailable"]
    checked_at: str
    state: BotState
    mode: Literal["practice", "unverified"]
    """``practice`` only when the bot itself says its orders are simulated."""
    placeholder_strategy: bool | None = None
    """True: the loaded strategy never opens a trade, so a running bot is still not trading."""
    last_heartbeat: datetime | None = None
    reason: str | None = None


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _ping(url: str) -> bool:
    parts = urlsplit(url)
    connection = http.client.HTTPConnection(
        parts.hostname or "", parts.port, timeout=TIMEOUT_SECONDS
    )
    try:
        connection.request("GET", parts.path or "/")
        return connection.getresponse().status == HTTPStatus.OK
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


async def _risk(settings: Settings) -> Component:
    url = settings.risk_health_url
    if url is None:
        return Component(name="risk_service", state="unknown", reason="not configured")
    if await asyncio.to_thread(_ping, url):
        return Component(name="risk_service", state="healthy")
    return Component(name="risk_service", state="unavailable", reason="not answering")


async def _bot_component(settings: Settings) -> Component:
    if settings.freqtrade_api_url is None:
        return Component(name="bot", state="unknown", reason="not configured")
    try:
        await get_json(settings, "ping")
    except FreqtradeUnavailable:
        return Component(name="bot", state="unavailable", reason="not answering")
    return Component(name="bot", state="healthy")


@router.get(
    "/system/health",
    response_model=SystemHealthOut,
    dependencies=[requires(Declaration.SESSION)],
)
async def system_health(request: Request) -> SystemHealthOut:
    settings = _settings(request)
    checks: Mapping[str, Check] = request.app.state.readiness_checks
    core, risk, bot = await asyncio.gather(
        run_checks(checks, request.app.state.readiness_timeout),
        _risk(settings),
        _bot_component(settings),
    )
    names: tuple[Name, ...] = ("database", "redis", "migrations")
    components = [
        Component(name=n, state="healthy")
        if core.get(n) == "ok"
        else Component(name=n, state="unavailable", reason="check failed")
        for n in names
    ]
    return SystemHealthOut(checked_at=_now(), components=[*components, risk, bot])


def _heartbeat(value: object) -> datetime | None:
    """Freqtrade's ``last_process_ts``: Unix seconds, null until its first loop."""
    if type(value) is not int or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


@router.get("/bot", response_model=BotOut, dependencies=[requires(Declaration.ACCOUNT_VIEWER)])
async def bot(request: Request) -> BotOut:
    authz = request.state.authz
    settings = _settings(request)
    bound = settings.freqtrade_dryrun_account_id
    if not isinstance(authz, Authz) or bound is None or bound != authz.active_account_id:
        return _no_bot("no simulated account bound")
    try:
        config: Any = await get_json(settings, "show_config")
        beat: Any = await get_json(settings, "health")
    except FreqtradeUnavailable as exc:
        return _no_bot(exc.reason)
    if not isinstance(config, dict) or not isinstance(beat, dict):
        return _no_bot("bot answered unexpected data")
    strategy = config.get("strategy")
    return BotOut(
        source="simulated" if config.get("dry_run") is True else "unavailable",
        checked_at=_now(),
        state=BOT_STATES.get(str(config.get("state")).lower(), "unknown"),
        mode="practice" if config.get("dry_run") is True else "unverified",
        placeholder_strategy=strategy == PLACEHOLDER_STRATEGY if strategy else None,
        last_heartbeat=_heartbeat(beat.get("last_process_ts")),
    )


def _no_bot(reason: str) -> BotOut:
    return BotOut(
        source="unavailable", checked_at=_now(), state="unknown", mode="unverified", reason=reason
    )
