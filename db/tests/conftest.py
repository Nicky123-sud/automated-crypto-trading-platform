from __future__ import annotations

import base64
import os
import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

# TD-07: migration 0009 encrypts existing rows on upgrade and decrypts them on downgrade, so the
# round-trip tests need a PII_KEK and an AUTH_HMAC_KEY. Generated per run (never committed); kept
# if the environment already sets them, so one session uses one key throughout.
os.environ.setdefault("PII_KEK", base64.b64encode(secrets.token_bytes(32)).decode())
os.environ.setdefault("AUTH_HMAC_KEY", secrets.token_urlsafe(32))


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
    # 0028 (TD-48) refuses a downgrade while a configuration is withdrawn or names a candle size.
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM webauthn_challenges"))
        conn.execute(text("DELETE FROM webauthn_credentials"))
        conn.execute(text("DELETE FROM config_g2_records"))
        conn.execute(text("DELETE FROM config_approvals"))
        conn.execute(text("DELETE FROM strategy_configs"))
    engine.dispose()
    yield
    command.downgrade(config, "base")
