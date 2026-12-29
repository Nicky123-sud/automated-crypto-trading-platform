"""S2-26 (#492): the alerts about the machine in the platform owner's admin view."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy.exc import DBAPIError, OperationalError

from tradeapi.alerts import platform
from tradeapi.alerts.routes import MACHINE

from ..admin.conftest import admin_context
from ..auth.conftest import (
    Services,
    audit_actions,
    owner_execute,
    owner_rows,
    require_services,
)
from ..halt.test_halt_routes import owner_client, platform_owner
from .test_alerts_routes import last_round, raised

require_services()

PATH = "/platform/machine-alerts"


@pytest.fixture(autouse=True)
def quiet(services: Services) -> Iterator[None]:
    """These alerts are read over every account, so each test starts and ends without any."""

    def clear() -> None:
        owner_execute(services, "DELETE FROM alerts")
        owner_execute(services, "DELETE FROM bot_heartbeats")

    clear()
    yield
    clear()


def watched(services: Services, account: uuid.UUID) -> None:
    owner_execute(
        services,
        "INSERT INTO bot_heartbeats (account_id, heard_at) VALUES (:a, clock_timestamp())",
        a=account,
    )


def two_accounts(make_keys: Any, services: Services) -> tuple[uuid.UUID, uuid.UUID]:
    first, second = (owner_client(make_keys).user.accounts[0] for _ in range(2))
    watched(services, first)
    watched(services, second)
    return first, second


def test_the_copies_of_one_alert_are_one_row_that_names_nobody(
    make_keys: Any, services: Services
) -> None:
    first, second = two_accounts(make_keys, services)
    raised(services, first, "disk_low")
    raised(services, second, "disk_low", over=True)
    raised(services, first, "bot_silent")  # an account's own alert stays with the account
    raised(services, second, "exchange_rules_changed")
    last_round(services, 5)
    response = platform_owner(make_keys).get(PATH)
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (response.status_code, body["watching"]) == (200, "running")
    (item,) = body["items"]
    assert set(item) == {
        "kind",
        "severity",
        "opened_at",
        "seen_at",
        "times",
        "resolved_at",
        "acknowledged_at",
    }
    assert (item["kind"], item["severity"]) == ("disk_low", "critical")
    assert item["resolved_at"] is None  # still true for one of them
    assert not {str(first), str(second)} & set(response.text.split('"'))


def test_seen_marks_every_copy_and_nothing_else(make_keys: Any, services: Services) -> None:
    first, second = two_accounts(make_keys, services)
    for account in (first, second):
        raised(services, account, "disk_low")
    raised(services, first, "memory_low")
    raised(services, first, "halted")
    halts = "SELECT halted, level FROM halt_state ORDER BY account_id"
    before = owner_rows(services, halts)
    owner = platform_owner(make_keys)
    for result in ("acknowledged", "unchanged"):
        answer = owner.post(f"{PATH}/disk_low/acknowledge")
        assert (answer.status_code, answer.json()) == (200, {"result": result})
    items = {i["kind"]: i for i in owner.get(PATH).json()["items"]}
    assert items["disk_low"]["acknowledged_at"] is not None  # still true, so still listed
    assert items["memory_low"]["acknowledged_at"] is None
    seen = owner_rows(
        services, "SELECT kind, acknowledged_by FROM alerts WHERE acknowledged_at IS NOT NULL"
    )
    assert [tuple(r) for r in seen] == [("disk_low", owner.user.id)] * 2
    assert owner_rows(services, halts) == before
    mine = [a for a in audit_actions(services, owner.user.id) if "machine" in a]
    assert mine == ["admin.machine_alert.acknowledged"]  # once: the second changed nothing
    ((account,),) = owner_rows(
        services,
        "SELECT account_id FROM audit_log WHERE actor_user_id = :u"
        " AND action = 'admin.machine_alert.acknowledged'",
        u=owner.user.id,
    )
    assert account is None


@pytest.mark.parametrize("kind", MACHINE)
def test_every_kind_about_the_machine_is_listed_and_can_be_marked(
    make_keys: Any, services: Services, kind: str
) -> None:
    first, _ = two_accounts(make_keys, services)
    raised(services, first, kind)
    owner = platform_owner(make_keys)
    assert [i["kind"] for i in owner.get(PATH).json()["items"]] == [kind]
    assert owner.post(f"{PATH}/{kind}/acknowledge").json() == {"result": "acknowledged"}


def test_only_these_kinds_can_be_marked(make_keys: Any, services: Services) -> None:
    first, _ = two_accounts(make_keys, services)
    raised(services, first, "halted")
    owner = platform_owner(make_keys)
    assert owner.post(f"{PATH}/halted/acknowledge").status_code == 422
    assert owner.post(f"{PATH}/backup_failed/acknowledge").status_code == 404
    ((seen,),) = owner_rows(services, "SELECT acknowledged_at FROM alerts")
    assert seen is None


def test_an_empty_list_says_when_nobody_looks(make_keys: Any, services: Services) -> None:
    owner = platform_owner(make_keys)
    last_round(services, 5)
    body = owner.get(PATH).json()
    assert (body["items"], body["watching"]) == ([], "no_account")
    account, _ = two_accounts(make_keys, services)
    assert owner.get(PATH).json()["watching"] == "running"
    last_round(services, 61)
    assert owner.get(PATH).json()["watching"] == "not_running"
    # Nobody watches an account that is off, so its row would say "still true" for ever.
    raised(services, account, "disk_low")
    owner_execute(services, "UPDATE accounts SET status = 'disabled' WHERE id = :a", a=account)
    assert owner.get(PATH).json()["items"] == []


def test_nobody_else_reads_or_marks_them(
    make_keys: Any, make_auth: Any, services: Services
) -> None:
    first, _ = two_accounts(make_keys, services)
    raised(services, first, "disk_low")
    admin = owner_client(make_keys, platform_role="admin", accounts=0)
    admin_context(admin)
    for client in (owner_client(make_keys), admin, make_keys(platform_role="owner")):
        assert client.get(PATH).status_code == 403
        assert client.post(f"{PATH}/disk_low/acknowledge").status_code == 403
    assert make_auth().client.get(f"/api/v1{PATH}").status_code == 401
    ((seen,),) = owner_rows(services, "SELECT acknowledged_at FROM alerts")
    assert seen is None


def test_a_change_needs_the_csrf_token(make_keys: Any, services: Services) -> None:
    first, _ = two_accounts(make_keys, services)
    raised(services, first, "disk_low")
    owner = platform_owner(make_keys)
    assert owner.http.post(f"/api/v1{PATH}/disk_low/acknowledge").status_code == 403


def test_a_database_failure_is_unavailable_never_an_empty_list(
    make_keys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = platform_owner(make_keys)

    def broken(*_: object) -> object:
        raise OperationalError("SELECT 1", {}, Exception("down"))

    monkeypatch.setattr(platform, "platform_tx", broken)
    assert owner.get(PATH).status_code == 503
    assert owner.post(f"{PATH}/disk_low/acknowledge").status_code == 503


def test_the_database_refuses_anybody_else_too(make_keys: Any, services: Services) -> None:
    user = owner_client(make_keys).user.id
    for call in (
        "platform_machine_alerts(:u)",
        "platform_watched_accounts(:u)",
        "platform_acknowledge_machine_alert(:u, 'disk_low')",
    ):
        with pytest.raises(DBAPIError, match="platform owner only"):
            owner_rows(services, f"SELECT * FROM {call}", u=user)  # noqa: S608
