"""TD-32: whatever ends a user's sessions also ends one that is being replaced at that moment."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import text

from tradeapi.auth.totp import INTERVAL

from .conftest import (
    AUTH,
    AuthClient,
    AuthFactory,
    SeededUser,
    Services,
    owner_rows,
    require_services,
    seed_user,
    set_local,
)
from .races import MOMENTS, Moment, during

require_services()

LIVE = "SELECT count(*) FROM sessions WHERE user_id = :u AND revoked_at IS NULL"


def end_all(services: Services, user: SeededUser) -> None:
    """What a disabled user, a changed password and a reset do: the lock, then every session."""
    with services.owner.begin() as conn:
        set_local(conn, "app.user_id", str(user.id))
        conn.execute(text("SELECT auth_lock_user(:u)"), {"u": user.id})
        conn.execute(
            text(
                "UPDATE sessions SET revoked_at = now() WHERE user_id = :u AND revoked_at IS NULL"
            ),
            {"u": user.id},
        )


def switch_account(auth: AuthClient, user: SeededUser) -> httpx.Response:
    return auth.post("/account", {"account_id": str(user.accounts[0])})


def switch_view(auth: AuthClient, user: SeededUser) -> httpx.Response:
    auth.clock.now += INTERVAL
    return auth.post("/context", {"context": "viewer", "code": auth.code(user)})


def finish_sign_in(auth: AuthClient, user: SeededUser) -> httpx.Response:
    auth.clock.now += INTERVAL
    return auth.post("/totp", {"code": auth.code(user)})


@pytest.mark.parametrize("moment", MOMENTS)
@pytest.mark.parametrize("replace", [switch_account, switch_view, finish_sign_in])
def test_no_session_outlives_the_end_of_all_sessions(
    auth: AuthClient,
    services: Services,
    monkeypatch: pytest.MonkeyPatch,
    replace: Callable[[AuthClient, SeededUser], httpx.Response],
    moment: Moment,
) -> None:
    user = seed_user(services)
    if replace is finish_sign_in:
        assert auth.login(user).status_code == 200
    else:
        auth.sign_in(user)
    finished = during(monkeypatch, moment, lambda: end_all(services, user))
    response = replace(auth, user)
    finished()
    assert response.status_code == (401 if moment == "before_the_lock" else 200)
    assert owner_rows(services, LIVE, u=user.id) == [(0,)]
    assert auth.client.get(f"{AUTH}/session").status_code == 401


def test_a_session_ended_from_the_list_is_not_replaced(
    auth: AuthClient, make_auth: AuthFactory, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    mine = make_auth()
    mine.clock.now = auth.clock.now + 3 * INTERVAL
    mine.sign_in(user)
    listed = mine.client.get(f"{AUTH}/sessions").json()["sessions"]
    other = next(s["id"] for s in listed if not s["current"])
    token = mine.get_csrf()

    def end_it() -> int:
        path = f"{AUTH}/sessions/{other}"
        return int(mine.client.delete(path, headers={"X-CSRF-Token": token}).status_code)

    finished = during(monkeypatch, "before_the_lock", end_it)
    assert switch_account(auth, user).status_code == 401
    assert finished() == 200
    assert owner_rows(services, LIVE, u=user.id) == [(1,)]


def test_a_sign_in_with_a_password_changed_meanwhile_is_refused(
    auth: AuthClient, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = seed_user(services)

    def change() -> None:
        with services.owner.begin() as conn:
            conn.execute(
                text("UPDATE users SET password_hash = 'another' WHERE id = :u"), {"u": user.id}
            )

    finished = during(monkeypatch, "before_the_lock", change)
    response = auth.login(user)
    finished()
    assert (response.status_code, response.json()["code"]) == (401, "invalid_credentials")
    assert owner_rows(services, LIVE, u=user.id) == [(0,)]
