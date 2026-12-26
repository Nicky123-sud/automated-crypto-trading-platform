"""The real risk service with the permission gate stubbed open, for the practice end-to-end run.

The gate has no approved threshold (#64), so the production service refuses every entry there.
This factory exists only in ``risk/e2e``: it is not in the service's package or its image, and
:func:`riskengine.app.create_app_from_env` cannot pass ``adjust``. It refuses to start against
anything but a database on this machine. The stop bounds are synthetic, not a proposal.
"""

from __future__ import annotations

import os
from dataclasses import replace
from decimal import Decimal

from fastapi import FastAPI
from riskengine import auth, practice
from riskengine.app import create_app
from riskengine.checks import PreTrade, StopBounds
from riskengine.environment import environment_from_env
from riskengine.limits import limits_from_env
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine


def _open_gate(pre: PreTrade) -> PreTrade:
    """Everything but the approved configuration (S4-23): a request that does not name the one in
    force meets the closed gate, as in production."""
    bounds = StopBounds(Decimal("0.01"), Decimal("0.05"))
    return replace(pre, gate_stub_pass=pre.gate_inputs.config_effective is True, stop_bounds=bounds)


def create() -> FastAPI:
    url = make_url(os.environ["DATABASE_URL"])
    if url.host != "127.0.0.1":
        raise SystemExit("the practice end-to-end service runs against a local database only")
    return create_app(
        create_async_engine(url, pool_pre_ping=True),
        auth.key_from_env(os.environ),
        limits=limits_from_env(os.environ),
        practice_filters=practice.filters_from_env(os.environ),
        environment=environment_from_env,
        adjust=_open_gate,
        watch=True,
    )
