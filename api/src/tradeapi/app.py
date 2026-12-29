"""Application factory.

Run with ``uvicorn tradeapi.app:create_app_from_env --factory``. The factory reads settings from
the environment and exits at start if any required setting is missing or invalid.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass

from fastapi import APIRouter, FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tradeapi import __version__
from tradeapi.account.routes import router as account_router
from tradeapi.admin.authenticator_reset import router as authenticator_reset_router
from tradeapi.admin.erase import admin_router
from tradeapi.admin.password_reset import router as password_reset_router
from tradeapi.admin.routes import (
    accounts_router,
    invite_router,
    platform_read_router,
    platform_router,
)
from tradeapi.admin.store import purge_invitation_names
from tradeapi.alerts.platform import router as machine_alerts_router
from tradeapi.alerts.routes import count_router as alert_count_router
from tradeapi.alerts.routes import router as alerts_router
from tradeapi.audit.activity import platform_read_router as platform_activity_router
from tradeapi.audit.activity import router as activity_router
from tradeapi.auth.forgot import router as forgot_router
from tradeapi.auth.notices import read_router as notices_read_router
from tradeapi.auth.notices import router as notices_router
from tradeapi.auth.passwords import Passwords
from tradeapi.auth.reset_mail import Outbox
from tradeapi.auth.routes import AuthService
from tradeapi.auth.routes import router as auth_router
from tradeapi.auth.routes import session_router as auth_session_router
from tradeapi.backtests.routes import router as backtests_router
from tradeapi.capital.routes import router as capital_router
from tradeapi.environment import log_environment
from tradeapi.environment import router as environment_router
from tradeapi.errors import RequestContextMiddleware, install_error_handlers
from tradeapi.gate.routes import router as gate_router
from tradeapi.halt.routes import read_router as halt_read_router
from tradeapi.halt.routes import router as halt_router
from tradeapi.health import Check, database_check, migrations_check, redis_check
from tradeapi.health import router as health_router
from tradeapi.keys.routes import router as keys_router
from tradeapi.logging import configure_logging, get_logger
from tradeapi.mail.sender import Sender, build_sender
from tradeapi.market.routes import router as market_router
from tradeapi.market.ws import router as market_ws_router
from tradeapi.orders.routes import router as orders_router
from tradeapi.orders.signals import router as signals_router
from tradeapi.owner.routes import owner_router, ping_router, webauthn_router
from tradeapi.rbac import check_declarations
from tradeapi.risk_read.capital import router as capital_read_router
from tradeapi.risk_read.limits import router as risk_limits_router
from tradeapi.risk_read.routes import router as risk_read_router
from tradeapi.settings import Settings, load_settings
from tradeapi.strategies.routes import router as strategies_router
from tradeapi.system.market_data import router as market_data_router
from tradeapi.system.routes import router as system_router

log = get_logger("tradeapi.app")


@dataclass(frozen=True)
class Resources:
    """Connections shared by readiness and the auth routes."""

    engine: AsyncEngine
    redis: Redis


def build_resources(settings: Settings) -> Resources:
    timeout = settings.readiness_timeout_seconds
    engine = create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=4,
        max_overflow=4,
        connect_args={"connect_timeout": max(1, int(timeout))},
    )
    redis = Redis.from_url(
        settings.redis_url.get_secret_value(),
        socket_connect_timeout=timeout,
        socket_timeout=timeout,
    )
    return Resources(engine=engine, redis=redis)


PURGE_INTERVAL_SECONDS = 600


async def _purge_invitation_names(engine: AsyncEngine) -> None:
    """TD-07: a pending account name is never kept past its invitation's 72 hours (every 10 min)."""
    while True:
        try:
            async with engine.begin() as conn:
                cleared = await purge_invitation_names(conn)
            if cleared:
                log.info("invitation_names_purged", count=cleared)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("invitation_name_purge_failed", error_type=type(exc).__name__)
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)


def _lifespan(
    settings: Settings,
    checks: Mapping[str, Check] | None,
    resources: Resources | None,
    passwords: Passwords | None,
    clock: Callable[[], float],
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        check_declarations(app)  # again at start-up, in case a route was added after creation
        app.state.readiness_timeout = settings.readiness_timeout_seconds
        # Injected checks without resources (tests): no connections, auth answers 503.
        owned = build_resources(settings) if resources is None and checks is None else None
        shared = resources or owned
        if checks is not None:
            app.state.readiness_checks = dict(checks)
        elif shared is not None:
            app.state.readiness_checks = {
                "database": database_check(shared.engine),
                "redis": redis_check(shared.redis),
                "migrations": migrations_check(shared.engine, settings.migrations_dir),
            }
        post: Sender | None = app.state.mail_sender
        outbox = (
            Outbox(shared.engine, shared.redis, settings.auth_secrets, post, settings.public_origin)
            if shared is not None and post is not None and settings.public_origin is not None
            else None
        )
        app.state.auth = (
            AuthService(
                engine=shared.engine,
                redis=shared.redis,
                secrets=settings.auth_secrets,
                passwords=passwords or Passwords(),
                clock=clock,
                trusted_proxies=settings.trusted_proxies,
                limits=settings.session_limits,
                outbox=outbox,
            )
            if shared is not None
            else None
        )
        log.info("api_started", env=settings.env)
        log_environment(settings)
        tasks: list[asyncio.Task[None]] = []
        if shared is not None:
            tasks.append(asyncio.create_task(_purge_invitation_names(shared.engine)))
        if outbox is not None:
            tasks.append(asyncio.create_task(outbox.run()))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            if owned is not None:
                await owned.redis.aclose()
                await owned.engine.dispose()

    return lifespan


def create_app(  # noqa: PLR0913 - test seams are keyword-only
    settings: Settings,
    checks: Mapping[str, Check] | None = None,
    *,
    resources: Resources | None = None,
    passwords: Passwords | None = None,
    clock: Callable[[], float] = time.time,
    sender: Sender | None = None,
    routers: Sequence[APIRouter] = (),
) -> FastAPI:
    """Build the API.

    ``checks`` replaces the real readiness checks, ``resources`` the database and Redis
    connections, ``passwords`` the Argon2 hasher, ``clock`` the TOTP clock and ``sender`` where
    emails go (all for tests).
    ``routers`` adds routers (tests only: the RBAC probe routes). Every route must carry exactly
    one RBAC declaration, or this raises ``DeclarationError`` (S2-04, deny by default).
    """
    configure_logging(settings.log_level)
    docs = settings.docs_enabled
    app = FastAPI(
        title="Trading platform API",
        version=__version__,
        debug=False,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
        lifespan=_lifespan(settings, checks, resources, passwords, clock),
    )
    install_error_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(auth_session_router)
    app.state.mail_sender = sender or build_sender(settings)  # S6-18; None: email is off
    app.include_router(notices_router)
    # S2-05: hardware keys and step-up. The ping endpoint exists only outside production.
    app.state.webauthn = settings.webauthn
    # S2-07: live prices. The clock is the TOTP clock (frozen in tests); origins gate WebSockets.
    app.state.clock = clock
    app.state.web_origins = settings.web_origins
    app.state.price_sockets = Counter()
    app.include_router(market_ws_router)
    # S2-08: read endpoints. Settings are kept for the dry-run binding and the bot client.
    app.state.settings = settings
    app.include_router(market_router)
    app.include_router(account_router)
    app.include_router(market_data_router)  # TD-66: is the stored market data current
    app.include_router(system_router)  # S2-17: component health and the bot's state, read only
    app.include_router(environment_router)  # S2-16 Part A: which environment this is, verified
    app.include_router(webauthn_router)
    app.include_router(owner_router)
    app.include_router(invite_router)  # S2-13a: invitations and user administration
    app.include_router(platform_router)
    # S2-26, S6-12, A82: reads of a signed-in person, outside the sign-in rate limit.
    for reads in (
        platform_read_router,
        platform_activity_router,
        machine_alerts_router,
        alert_count_router,
        notices_read_router,
    ):
        app.include_router(reads)
    app.include_router(forgot_router)  # S6-18: the person asks for a reset link by email
    app.include_router(password_reset_router)  # TD-54: a one-time link for a forgotten password
    app.include_router(authenticator_reset_router)  # TD-70: and one for a lost authenticator
    app.include_router(accounts_router)
    app.include_router(admin_router)  # TD-07: erasure
    app.include_router(keys_router)  # S2-14a: testnet exchange keys
    app.include_router(strategies_router)  # S3-09a: owner-approved strategy configurations
    app.include_router(halt_router)  # S4-07a: emergency stop and clear
    app.include_router(halt_read_router)  # TD-64: every halt, for the platform owner
    app.include_router(capital_router)  # S4-03: starting capital and the floor ratchet
    app.include_router(backtests_router)  # S3-11 Part A: research-run metadata, read only
    app.include_router(orders_router)  # S4-16 Part A: the account's orders and fills, read only
    app.include_router(alerts_router)  # S6-16: what is wrong, until the owner has seen it
    app.include_router(capital_read_router)  # S4-13 Part C: the account's capital and its ledger
    app.include_router(risk_read_router)  # S4-17: limits, use of each limit, positions, stops
    app.include_router(risk_limits_router)  # TD-67: the account's own, stricter limits
    app.include_router(signals_router)  # S4-26: the bot's entry signals and their outcomes
    app.include_router(activity_router)  # S2-21: the audit log, read only
    app.include_router(gate_router)  # S4-06 Part A: why the bot is not trading, read only
    if settings.env in {"local", "test"}:
        app.include_router(ping_router)
    for extra in routers:
        app.include_router(extra)
    check_declarations(app)
    # Added last, so it is the outermost user middleware and sees every response.
    app.add_middleware(RequestContextMiddleware)
    return app


def create_app_from_env() -> FastAPI:
    return create_app(load_settings())
