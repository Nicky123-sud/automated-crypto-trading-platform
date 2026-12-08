"""TD-06: a held audit-chain head never makes a request hang, and nothing is left half-done.

Another connection holds ``audit_chain_head`` with ``FOR UPDATE`` (as a slow writer would). Each
route family must answer 503 ``audit_busy`` with ``Retry-After: 1`` within about 3 s, roll back
everything it wrote, and the chain must still verify afterwards.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text

from tradeapi.audit.verify import Intact, verify
from tradeapi.auth.crypto import token_hash

from .conftest import AuthClient, Services, owner_rows, require_services, seed_user

require_services()

BUDGET_SECONDS = 4  # lock_timeout is 2 s; leave room for a loaded CI runner


@contextmanager
def head_held(services: Services) -> Iterator[None]:
    with services.owner.connect() as conn:
        tx = conn.begin()
        conn.execute(text("SELECT seq FROM audit_chain_head FOR UPDATE"))
        try:
            yield
        finally:
            tx.rollback()


def busy(response: object) -> None:
    assert response.status_code == 503, response.text  # type: ignore[attr-defined]
    assert response.json()["code"] == "audit_busy"  # type: ignore[attr-defined]
    assert response.headers["retry-after"] == "1"  # type: ignore[attr-defined]


def attempts(services: Services) -> int:
    return int(str(owner_rows(services, "SELECT count(*) FROM login_attempts")[0][0]))


def chain_ok(services: Services) -> None:
    with services.owner.connect() as conn:
        assert isinstance(verify(conn), Intact)


def test_a_failed_login_fails_closed_and_leaves_no_attempt_row(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    auth.get_csrf()
    before = attempts(services)
    with head_held(services):
        started = time.monotonic()
        response = auth.login(user, password=secrets.token_urlsafe(12))  # a wrong password
        elapsed = time.monotonic() - started
    busy(response)
    assert elapsed < BUDGET_SECONDS
    assert attempts(services) == before  # the attempt rolled back with its audit row
    chain_ok(services)


def test_a_successful_password_step_creates_no_session_when_audit_is_busy(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    auth.get_csrf()
    with head_held(services):
        busy(auth.login(user))
    pending = owner_rows(
        services,
        "SELECT count(*) FROM sessions WHERE user_id = :u AND role_context = 'pending_totp'",
        u=user.id,
    )
    assert pending[0][0] == 0
    chain_ok(services)


def test_logout_and_account_switch_keep_the_session_when_audit_is_busy(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services, accounts=2)
    auth.sign_in(user)
    token = auth.last["__Host-session"]
    with head_held(services):
        busy(auth.post("/account", {"account_id": str(user.accounts[0])}))
        busy(auth.post("/logout"))
    revoked = owner_rows(
        services,
        "SELECT revoked_at IS NOT NULL FROM sessions WHERE id_hash = :h",
        h=token_hash(token),
        u=user.id,
    )
    assert revoked == [(False,)]  # neither the switch nor the logout half-happened
    # And once the head is free, the same requests work.
    assert auth.post("/account", {"account_id": str(user.accounts[0])}).status_code == 200
    assert auth.post("/logout").status_code == 200
    chain_ok(services)


def test_a_wrong_code_does_not_count_toward_the_throttle_when_audit_is_busy(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    assert auth.login(user).status_code == 200
    before = attempts(services)
    with head_held(services):
        busy(auth.post("/totp", {"code": "000000" if auth.code(user) != "000000" else "111111"}))
    assert attempts(services) == before
    chain_ok(services)
