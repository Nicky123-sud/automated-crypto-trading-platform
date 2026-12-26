"""S4-09 / TD-21 (A1.3): ``POST /v1/halt-check`` against the real database, as ``risk_login``.

Cross-account: account B's halt is never reported for A, and A's never for B."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY, signing_client
from riskengine import app as risk_app
from riskengine.app import create_app
from sqlalchemy import Engine
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_risk_service_db import (  # noqa: F401 - fixtures and helpers of the service DB tests
    BACKEND,
    account,
    halt_set,
    new_account,
    owner,
    platform_clear,
    risk_url,
)


@pytest.fixture
def checker(risk_url: str, platform_clear: None) -> Iterator[TestClient]:  # noqa: F811
    # NullPool: every connection closes when released, so these tests hold no idle connections
    # (a pooled engine per test, never disposed, exhausted the server's slots locally).
    app = create_app(create_async_engine(risk_url, poolclass=NullPool), TEST_KEY)
    with signing_client(app, backend_options=BACKEND) as client:
        yield client


def check(client: TestClient, account_id: uuid.UUID) -> tuple[int, dict[str, object]]:
    """A halt check with a fresh request id (TD-36); the echo is checked and taken off."""
    request_id = str(uuid.uuid4())
    answer = client.post(
        "/v1/halt-check", json={"account_id": str(account_id), "request_id": request_id}
    )
    out = answer.json()
    if answer.status_code == 200:
        assert out.pop("request_id") == request_id
    return answer.status_code, out


def test_a_clear_account_is_not_halted(checker: TestClient, account: uuid.UUID) -> None:  # noqa: F811
    assert check(checker, account) == (200, {"halted": False, "reasons": []})


def test_a_halted_account_and_the_other_account(
    checker: TestClient,
    owner: Engine,  # noqa: F811
    account: uuid.UUID,  # noqa: F811
) -> None:
    other = new_account(owner)
    halt_set(owner, account, "L2")
    assert check(checker, account) == (200, {"halted": True, "reasons": ["account_halt:L2"]})
    assert check(checker, other) == (200, {"halted": False, "reasons": []})  # B never for A
    halt_set(owner, other, "L1")
    assert check(checker, account) == (200, {"halted": True, "reasons": ["account_halt:L2"]})
    assert check(checker, other) == (200, {"halted": True, "reasons": ["account_halt:L1"]})


def test_the_platform_halt_is_reported_for_every_account(
    checker: TestClient,
    owner: Engine,  # noqa: F811
) -> None:
    first, second = new_account(owner), new_account(owner)
    halt_set(owner, None, "L2")  # restored by platform_clear
    for account_id in (first, second):
        assert check(checker, account_id) == (
            200,
            {"halted": True, "reasons": ["platform_halt:L2"]},
        )


def test_an_unknown_account_is_refused_before_the_halt_is_read(checker: TestClient) -> None:
    """TD-38 K-4: an account that does not exist is not active (0022), in single-key mode too."""
    assert check(checker, uuid.uuid4()) == (403, {"halted": True, "reasons": ["account_disabled"]})


def test_a_missing_halt_row_is_halt_unknown(
    checker: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even if the status read said active, no halt row is never read as "not halted"."""

    async def active(*_: object) -> bool:
        return True

    monkeypatch.setattr(risk_app, "_account_active", active)
    assert check(checker, uuid.uuid4()) == (503, {"halted": True, "reasons": ["halt_unknown"]})


def test_an_unreadable_halt_is_halt_unknown(
    checker: TestClient,
    account: uuid.UUID,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken(*_: object) -> object:
        raise RuntimeError("database gone")

    monkeypatch.setattr(risk_app, "read_halt", broken)
    assert check(checker, account) == (503, {"halted": True, "reasons": ["halt_unknown"]})


def test_the_halt_check_records_no_approval(
    checker: TestClient,
    owner: Engine,  # noqa: F811
    account: uuid.UUID,  # noqa: F811
) -> None:
    from test_risk_service_db import rows  # noqa: PLC0415

    check(checker, account)
    assert rows(owner, account) == []
