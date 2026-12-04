"""Application factory.

Run with ``uvicorn tradeapi.app:create_app_from_env --factory``. The factory reads settings from
the environment and exits at start if any required setting is missing or invalid.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import create_async_engine

from tradeapi import __version__
from tradeapi.errors import RequestContextMiddleware, install_error_handlers
from tradeapi.health import Check, database_check, migrations_check, redis_check
from tradeapi.health import router as health_router
from tradeapi.logging import configure_logging, get_logger
from tradeapi.settings import Settings, load_settings

log = get_logger("tradeapi.app")


def _lifespan(
    settings: Settings, checks: Mapping[str, Check] | None
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.readiness_timeout = settings.readiness_timeout_seconds
        if checks is not None:
            app.state.readiness_checks = dict(checks)
            yield
            return
        timeout = settings.readiness_timeout_seconds
        engine = create_async_engine(
            settings.database_url.get_secret_value(),
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=2,
            connect_args={"connect_timeout": max(1, int(timeout))},
        )
        redis = Redis.from_url(
            settings.redis_url.get_secret_value(),
            socket_connect_timeout=timeout,
            socket_timeout=timeout,
        )
        app.state.readiness_checks = {
            "database": database_check(engine),
            "redis": redis_check(redis),
            "migrations": migrations_check(engine, settings.migrations_dir),
        }
        log.info("api_started", env=settings.env)
        try:
            yield
        finally:
            await redis.aclose()
            await engine.dispose()

    return lifespan


def create_app(settings: Settings, checks: Mapping[str, Check] | None = None) -> FastAPI:
    """Build the API. ``checks`` replaces the real readiness checks (used by tests)."""
    configure_logging(settings.log_level)
    docs = settings.docs_enabled
    app = FastAPI(
        title="Trading platform API",
        version=__version__,
        debug=False,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
        lifespan=_lifespan(settings, checks),
    )
    install_error_handlers(app)
    app.include_router(health_router)
    # Added last, so it is the outermost user middleware and sees every response.
    app.add_middleware(RequestContextMiddleware)
    return app


def create_app_from_env() -> FastAPI:
    return create_app(load_settings())
