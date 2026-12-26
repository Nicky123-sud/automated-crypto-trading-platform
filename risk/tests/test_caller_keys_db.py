"""TD-33 (#261) requirement 5 against the real database, as ``risk_login``: a caller key whose
account the platform owner disabled is refused, even after that account's halt was cleared.
TD-38 (#318) K-4: the same in single-key mode (the shared key, no key map).
Every key here is a throwaway generated per test run."""

from __future__ import annotations

import json
import secrets
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from risk_signing import paper
from riskengine import auth
from riskengine.app import create_app
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_risk_service_db import (  # noqa: F401 - fixtures and helpers of the service DB tests
    BACKEND,
    new_account,
    owner,
    platform_clear,
    request,
    risk_url,
    rows,
)

SHARED = secrets.token_urlsafe(32).encode()
HALT_CHECK, APPROVALS = "/v1/halt-check", "/v1/approvals"


def set_status(owner: Engine, account_id: uuid.UUID, status: str) -> None:  # noqa: F811
    """The status alone, as after "disable, then clear the halt": the account is not halted."""
    with owner.begin() as conn:
        conn.execute(
            text("UPDATE accounts SET status = :s WHERE id = :a"), {"s": status, "a": account_id}
        )


def ask(
    url: str, path: str, account_id: uuid.UUID, *, key_map: bool = True
) -> tuple[int, dict[str, Any]]:
    key = secrets.token_urlsafe(32)
    keys = auth.parse_key_map({"bot-a": {"account_id": str(account_id), "key": key}})
    body = (
        {"account_id": str(account_id), "request_id": str(uuid.uuid4())}
        if path == HALT_CHECK
        else request(account_id)
    )
    raw = json.dumps(body).encode()
    if key_map:
        headers = auth.signed_headers(key.encode(), "POST", path, raw, key_id="bot-a")
    else:  # TD-38 K-4: single-key mode, today's default
        headers = auth.signed_headers(SHARED, "POST", path, raw)
    app = create_app(
        create_async_engine(url, poolclass=NullPool),
        SHARED,
        environment=paper,
        key_map=keys if key_map else None,
    )
    with TestClient(app, backend_options=BACKEND) as client:
        answer = client.post(path, content=raw, headers=headers)
    return answer.status_code, answer.json()


@pytest.mark.parametrize("key_map", [True, False], ids=["per-account keys", "single key"])
def test_a_disabled_account_with_a_cleared_halt_is_refused_on_both_endpoints(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
    platform_clear: None,  # noqa: F811
    key_map: bool,
) -> None:
    account_id, other = new_account(owner), new_account(owner)
    status, out = ask(risk_url, HALT_CHECK, account_id, key_map=key_map)
    assert (status, out["halted"]) == (200, False)  # active and clear: reaches the halt check
    set_status(owner, account_id, "disabled")
    assert ask(risk_url, HALT_CHECK, account_id, key_map=key_map) == (
        403,
        {"halted": True, "reasons": ["account_disabled"]},
    )
    status, out = ask(risk_url, APPROVALS, account_id, key_map=key_map)
    assert (status, out["decision"], out["reasons"]) == (403, "refuse", ["account_disabled"])
    assert rows(owner, account_id) == []  # nothing decided or recorded
    assert ask(risk_url, HALT_CHECK, other, key_map=key_map)[0] == 200  # another is unaffected
    set_status(owner, account_id, "active")
    assert ask(risk_url, HALT_CHECK, account_id, key_map=key_map)[0] == 200


def test_k4_an_unknown_account_is_refused_in_single_key_mode(
    risk_url: str,  # noqa: F811
    platform_clear: None,  # noqa: F811
) -> None:
    """With the shared key the body names the account; one that does not exist is not active."""
    assert ask(risk_url, HALT_CHECK, uuid.uuid4(), key_map=False) == (
        403,
        {"halted": True, "reasons": ["account_disabled"]},
    )


def test_the_status_is_answered_for_the_session_account_only(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    mine, other, unknown = new_account(owner), new_account(owner), uuid.uuid4()
    engine = create_engine(risk_url, poolclass=NullPool)

    def active(session: uuid.UUID, asked: uuid.UUID) -> object:
        with engine.begin() as conn:
            conn.execute(text("SELECT set_config('app.account_id', :a, true)"), {"a": str(session)})
            return conn.execute(text("SELECT risk_account_active(:a)"), {"a": asked}).scalar_one()

    assert active(mine, mine) is True
    assert active(unknown, unknown) is False  # an account that does not exist is not active
    with pytest.raises(DBAPIError, match="the session account only"):
        active(mine, other)
    with pytest.raises(DBAPIError, match="permission denied"), engine.begin() as conn:
        conn.execute(text("SELECT status FROM accounts"))
