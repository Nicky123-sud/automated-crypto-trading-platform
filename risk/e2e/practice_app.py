"""The real risk service with the permission gate stubbed open, for the practice end-to-end run.

The gate has no approved threshold (#64), so the production service refuses every entry there.
This factory exists only in ``risk/e2e``: it is not in the service's package or its image, and
:func:`riskengine.app.create_app_from_env` cannot pass ``adjust``. It refuses to start against
anything but a database on this machine. The stop bounds are synthetic, not a proposal.

``PRACTICE_BREAK`` names one safety check to switch off (:data:`BREAKS`), so that
``practice_refusals`` can show that its run fails without that check.

``PRACTICE_LATE`` names a file: while it exists, the next approval is recorded at once but answered
after the bot has stopped waiting, and the file is removed (TD-75).
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import practice_bot
from fastapi import FastAPI, Request, Response
from riskengine import app, auth, evidence, pipeline, practice, store
from riskengine.app import create_app
from riskengine.checks import PreTrade, StopBounds, steps
from riskengine.environment import environment_from_env
from riskengine.gate import parse
from riskengine.limits import Values, limits_from_env, strictest
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

ROOT: Final = Path(__file__).resolve().parents[2]
#: What the practice bot runs, from the same files its container mounts (S4-28).
DEPLOYED: Final = evidence.Deployed(
    ROOT / "risk" / "e2e" / "strategies",
    (ROOT / "engine" / "strategy", ROOT / "libs" / "tradecore" / "src" / "tradecore"),
    practice_bot.IMAGE,
)


def _open_gate(pre: PreTrade) -> PreTrade:
    """Everything but the approved configuration (S4-23) and its approved strategy test (S4-28): a
    request that does not name the one in force, or a bot that runs other code than was tested,
    meets the closed gate, as in production."""
    bounds = StopBounds(Decimal("0.01"), Decimal("0.05"))
    known = pre.gate_inputs.config_effective is True and pre.gate_inputs.g2_passed is True
    return replace(pre, gate_stub_pass=known, stop_bounds=bounds)


def _twice_the_size(pre: PreTrade, equity: Decimal, *rest: Any) -> steps.Sized | str:
    return _SIZE(pre, equity * 2, *rest)


def _ignoring(reason: str) -> Callable[..., str | None]:
    def exposure(*args: Any) -> str | None:
        found = _EXPOSURE(*args)
        return None if found == reason else found

    return exposure


def _platforms(name: str) -> Callable[[Values, Values], Values]:
    """The account's own choice of this one limit does not count (TD-67)."""

    def chosen(platform: Values, own: Values) -> Values:
        return replace(strictest(platform, own), **{name: getattr(platform, name)})

    return chosen


_SIZE: Final = steps.size
_EXPOSURE: Final = steps.exposure

# One check each: where the service looks it up, and what stands there instead.
BREAKS: Final[dict[str, tuple[Any, str, object]]] = {
    "size": (steps, "size", _twice_the_size),
    "pair_cap": (steps, "exposure", _ignoring(steps.EXPOSURE_CAP_PAIR)),
    "total_cap": (steps, "exposure", _ignoring(steps.EXPOSURE_CAP_TOTAL)),
    "daily_loss": (pipeline, "daily_loss", lambda *_: Decimal(0)),
    "floor": (pipeline, "effective_floor", lambda *_: Decimal(0)),
    "own_risk": (app, "strictest", _platforms("risk_per_trade")),
    "own_daily_loss": (app, "strictest", _platforms("daily_loss_limit")),
    "own_floor": (app, "strictest", _platforms("max_drawdown")),
    "stale_price": (practice, "MARK_MAX_AGE", timedelta(days=1)),
    "halt": (pipeline, "_halt_check", lambda _halt: None),
    "request_reuse": (store, "_same_request", lambda _stored, _params: True),
}


def _switch_off(name: str) -> None:
    module, attribute, value = BREAKS[name]
    getattr(module, attribute)  # raises if the check has another name now
    setattr(module, attribute, value)


# Synthetic values for the checks the running feed must satisfy (S4-28); no proposal.
_MARKET_GATE: Final = {
    "approved": True,
    "strategy_pause": {"max_loss_fraction_of_allocation": "0.5", "max_consecutive_losses": "9"},
    "volatility": {"atr_pct_min": "0", "atr_pct_max": "1"},
    "liquidity": {
        "spread_max_fraction": "0.001",
        "depth_band_fraction": "0.005",
        "depth_min_multiple": "10",
    },
    "data_health": {"max_data_age_seconds": "30"},
}


def create_with_gate() -> FastAPI:
    """The service with nothing stubbed. It has no monitor: the first service has it."""
    return _service(gate=parse(_MARKET_GATE))


def create() -> FastAPI:
    if broken := os.environ.get("PRACTICE_BREAK"):
        _switch_off(broken)
    service = _service(adjust=_open_gate, watch=True)
    if late := os.environ.get("PRACTICE_LATE"):
        _answer_late_once(service, Path(late))
    return service


def _answer_late_once(service: FastAPI, planted: Path) -> None:
    @service.middleware("http")
    async def late(request: Request, forward: Callable[[Request], Awaitable[Any]]) -> Response:
        answer: Response = await forward(request)
        if request.url.path != "/v1/approvals" or not planted.exists():
            return answer
        body = b"".join([part async for part in answer.body_iterator])  # type: ignore[attr-defined]
        if b'"decision":"approve"' in body:
            planted.unlink()
            await asyncio.sleep(2)  # the bot waits one second
        return Response(body, answer.status_code, dict(answer.headers))


def _service(**choices: Any) -> FastAPI:
    url = make_url(os.environ["DATABASE_URL"])
    if url.host != "127.0.0.1":
        raise SystemExit("the practice end-to-end service runs against a local database only")
    return create_app(
        create_async_engine(url, pool_pre_ping=True),
        auth.key_from_env(os.environ),
        limits=limits_from_env(os.environ),
        practice_filters=practice.filters_from_env(os.environ),
        environment=environment_from_env,
        deployed=DEPLOYED,
        **choices,
    )
