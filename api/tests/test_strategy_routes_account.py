"""S3-09a (review of #197): the strategy routes refuse, never assume, a session with no account.

The RBAC declaration (``account_owner``) already refuses such a session before a handler runs;
these tests prove the handlers' own check fails closed too (403 ``no_active_account``), which
replaced three ``assert`` statements that ``python -O`` would remove (Bandit B101).
"""

from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from tradeapi.errors import ApiError
from tradeapi.owner.stepup import StepUpBody
from tradeapi.strategies import routes

NO_ACCOUNT = SimpleNamespace(active_account_id=None, user_id=uuid.uuid4())


@pytest.fixture
def no_account(monkeypatch: pytest.MonkeyPatch) -> None:
    async def step_up(*_args: Any) -> SimpleNamespace:
        return SimpleNamespace(payload_hash=b"\x00" * 32)

    monkeypatch.setattr(routes, "authz_of", lambda _request: NO_ACCOUNT)
    monkeypatch.setattr(routes, "user_of", lambda authz: authz.user_id)
    monkeypatch.setattr(routes, "verify_step_up", step_up)


def refusal(call: Any) -> ApiError:
    with pytest.raises(ApiError) as caught:
        asyncio.run(call)
    return caught.value


@pytest.mark.usefixtures("no_account")
def test_propose_refuses_a_session_without_an_account() -> None:
    error = refusal(routes.propose("ema_rsi_trend", request=None))  # type: ignore[arg-type]
    assert (error.status, error.code) == (403, "no_active_account")


@pytest.mark.usefixtures("no_account")
def test_approve_refuses_a_session_without_an_account() -> None:
    config = uuid.uuid4()
    body = StepUpBody(payload={"config_id": str(config), "config_hash": "a" * 64})
    error = refusal(routes.approve(config, body, request=None))  # type: ignore[arg-type]
    assert (error.status, error.code) == (403, "no_active_account")


@pytest.mark.usefixtures("no_account")
def test_cancel_refuses_a_session_without_an_account() -> None:
    error = refusal(routes.cancel(uuid.uuid4(), request=None))  # type: ignore[arg-type]
    assert (error.status, error.code) == (403, "no_active_account")


@pytest.mark.usefixtures("no_account")
def test_withdraw_refuses_a_session_without_an_account() -> None:
    config = uuid.uuid4()
    body = StepUpBody(payload={"config_id": str(config)})
    error = refusal(routes.withdraw(config, body, request=None))  # type: ignore[arg-type]
    assert (error.status, error.code) == (403, "no_active_account")


@pytest.mark.parametrize("account", [None, "", "not-a-uuid", 0])
def test_only_a_uuid_counts_as_an_account(account: object) -> None:
    with pytest.raises(ApiError) as caught:
        routes._account_of(SimpleNamespace(active_account_id=account))
    assert caught.value.code == "no_active_account"


def test_an_account_uuid_is_returned() -> None:
    account = uuid.uuid4()
    assert routes._account_of(SimpleNamespace(active_account_id=account)) == account
