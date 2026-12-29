"""TD-64: the platform owner's read of every halt, through the real app and database."""

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import OperationalError

from tradeapi.halt import store

from ..admin.conftest import admin_context
from ..auth.conftest import Services, owner_execute, owner_rows, require_services
from ..conftest import LogCapture
from .test_halt_routes import STOP, owner_client, platform_owner, post, unhalt

require_services()

PATH = "/halt/all"


def every_halt(owner: Any) -> dict[str | None, dict[str, Any]]:
    response = owner.get(PATH)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    halts = response.json()["halts"]
    assert halts[0]["scope"] == "platform"
    return {row["account_id"]: row for row in halts}


def test_the_platform_owner_reads_the_platform_and_every_account(
    make_keys: Any, services: Services
) -> None:
    alice, bob = owner_client(make_keys), owner_client(make_keys)
    ours, theirs = str(alice.user.accounts[0]), str(bob.user.accounts[0])
    unhalt(services, None)
    unhalt(services, theirs)
    unhalt(services, ours)
    payload = {"account_id": ours, "reason": "suspicious login"}
    assert post(alice, "/halt/stop", STOP, payload).json()["result"] == "set"

    halts = every_halt(platform_owner(make_keys))
    assert set(halts[ours]) == {
        "scope",
        "account_id",
        "account_name",
        "halted",
        "level",
        "reason",
        "set_at",
    }
    row = halts[ours]
    assert (row["halted"], row["level"], row["reason"]) == (True, "L2", "suspicious login")
    assert row["set_at"] is not None
    assert row["account_name"] == f"acct-0-{alice.user.accounts[0].hex[:8]}"
    assert halts[theirs]["halted"] is False
    assert halts[theirs]["reason"] is None
    assert halts[None]["halted"] is False
    assert halts[None]["account_name"] is None
    ((accounts,),) = owner_rows(services, "SELECT count(*) FROM accounts")
    assert len(halts) == accounts + 1


def test_nobody_else_may_read_it(make_keys: Any, make_auth: Any) -> None:
    alice = owner_client(make_keys)
    admin = owner_client(make_keys, platform_role="admin", accounts=0)
    admin_context(admin)
    owner_in_the_account_view = make_keys(platform_role="owner")
    for client in (alice, admin, owner_in_the_account_view):
        assert client.get(PATH).status_code == 403
    assert make_auth().client.get(f"/api/v1{PATH}").status_code == 401


def test_a_failed_read_is_an_error_and_never_an_empty_list(
    make_keys: Any, monkeypatch: Any
) -> None:
    owner = platform_owner(make_keys)

    async def fails(*_: object) -> None:
        raise OperationalError("SELECT", {}, Exception("connection lost"))

    monkeypatch.setattr(store, "every_halt", fails)
    response = owner.get(PATH)
    assert response.status_code >= 500
    assert "halts" not in response.json()


def test_a_name_that_does_not_open_hides_no_halt(
    make_keys: Any, services: Services, logs: LogCapture
) -> None:
    account = owner_client(make_keys).user.accounts[0]
    owner_execute(
        services,
        "UPDATE accounts SET display_name_ct = decode(repeat('00', 40), 'hex') WHERE id = :a",
        a=account,
    )
    row = every_halt(platform_owner(make_keys))[str(account)]
    assert row["account_name"] is None
    assert row["halted"] is True
    assert "account_name_unreadable" in logs.text


def test_reading_does_not_use_up_the_requests_a_stop_needs(make_keys: Any) -> None:
    owner = platform_owner(make_keys)
    for _ in range(25):  # more than the per-client limit of the writes
        assert owner.http.get(f"/api/v1{PATH}").status_code == 200  # the clock stands still
