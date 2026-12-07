from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture(scope="session", autouse=True)
def migrated() -> Iterator[None]:
    if not os.environ.get("DATABASE_URL"):
        yield
        return
    config = Config(str(ALEMBIC_INI))
    command.upgrade(config, "head")
    # S2-05: migration 0006 refuses to upgrade over existing webauthn_credentials rows, and these
    # tests downgrade below it and upgrade again. The API tests that run first in the same session
    # (CI quality job) leave test keys behind; remove those test rows before any round trip.
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM webauthn_challenges"))
        conn.execute(text("DELETE FROM webauthn_credentials"))
    engine.dispose()
    yield
    command.downgrade(config, "base")
