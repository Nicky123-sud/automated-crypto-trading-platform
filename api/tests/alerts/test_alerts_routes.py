"""S6-16 (#334): the account's alerts, read and marked as seen, with the database."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from tradeapi.alerts import routes

from ..auth.conftest import Services, audit_actions, owner_execute, owner_rows


def raised(
    services: Services, account: uuid.UUID, kind: str = "bot_silent", *, over: bool = False
) -> str:
    alert = str(uuid.uuid4())
    owner_execute(
        services,
        "INSERT INTO alerts (id, account_id, kind, severity, detail, resolved_at) VALUES"
        " (:id, :a, :k, 'critical', 'halted', CASE WHEN :over THEN now() END)",
        id=alert,
        a=account,
        k=kind,
        over=over,
    )
    return alert


def last_round(services: Services, seconds_ago: float | None) -> None:
    owner_execute(services, "DELETE FROM monitor_rounds")
    if seconds_ago is not None:
        owner_execute(
            services,
            "INSERT INTO monitor_rounds (id, finished_at)"
            " VALUES (1, clock_timestamp() - :ago * interval '1 second')",
            ago=seconds_ago,
        )


def test_an_account_reads_its_own_alerts_and_nobody_elses(
    make_keys: Any, services: Services
) -> None:
    alice, bob = make_keys(), make_keys()
    account = alice.user.accounts[0]
    alert = raised(services, account)
    raised(services, bob.user.accounts[0])
    last_round(services, 5)
    response = alice.get(f"/accounts/{account}/alerts")
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (response.status_code, body["watching"]) == (200, "running")
    (item,) = body["items"]
    assert set(item) == {
        "id",
        "kind",
        "severity",
        "detail",
        "opened_at",
        "seen_at",
        "times",
        "resolved_at",
        "acknowledged_at",
        "notices",
        "notified_at",
        "source",
    }
    assert (item["id"], item["kind"], item["severity"]) == (alert, "bot_silent", "critical")
    assert (item["detail"], item["times"], item["source"]) == ("halted", 1, "simulated")
    assert item["resolved_at"] is None and item["acknowledged_at"] is None


@pytest.mark.parametrize(("ago", "watching"), [(None, "not_running"), (50, "running"), (61, "")])
def test_no_alerts_without_a_watcher_is_said(
    make_keys: Any, services: Services, ago: float | None, watching: str
) -> None:
    alice = make_keys()
    last_round(services, ago)
    body = alice.get(f"/accounts/{alice.user.accounts[0]}/alerts").json()
    assert (body["items"], body["watching"]) == ([], watching or "not_running")
    if ago is None:
        assert body["last_round_at"] is None
    else:
        age = datetime.fromisoformat(body["as_of"]) - datetime.fromisoformat(body["last_round_at"])
        assert timedelta(seconds=ago) <= age


def test_an_alert_leaves_the_list_once_it_is_over_and_seen(
    make_keys: Any, services: Services
) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    path = f"/accounts/{account}/alerts"
    live, over = raised(services, account, "halted"), raised(services, account, over=True)
    owner_execute(
        services,
        "UPDATE halt_state SET halted = true, level = 'L2' WHERE account_id = :a",
        a=account,
    )
    halt = "SELECT halted, level, set_by FROM halt_state WHERE account_id = :a"
    before = owner_rows(services, halt, a=account)
    assert {i["id"] for i in alice.get(path).json()["items"]} == {live, over}
    for alert in (live, over):
        answer = alice.post(f"{path}/{alert}/acknowledge")
        assert (answer.status_code, answer.json()) == (200, {"result": "acknowledged"})
    again = alice.post(f"{path}/{live}/acknowledge")
    assert again.json() == {"result": "unchanged"}
    (item,) = alice.get(path).json()["items"]
    assert item["id"] == live and item["acknowledged_at"] is not None
    assert owner_rows(services, halt, a=account) == before  # seen is not cleared
    audited = [a for a in audit_actions(services, alice.user.id) if "alert" in a]
    assert audited == ["alert.acknowledge"] * 2


def test_another_accounts_alerts_are_not_found(make_keys: Any, services: Services) -> None:
    alice, bob = make_keys(), make_keys()
    theirs = raised(services, bob.user.accounts[0])
    for path in (
        f"/accounts/{bob.user.accounts[0]}/alerts/{theirs}/acknowledge",
        f"/accounts/{alice.user.accounts[0]}/alerts/{theirs}/acknowledge",
        f"/accounts/{alice.user.accounts[0]}/alerts/{uuid.uuid4()}/acknowledge",
    ):
        response = alice.post(path)
        assert (response.status_code, response.json()["code"]) == (404, "not_found")
    assert alice.get(f"/accounts/{bob.user.accounts[0]}/alerts").status_code == 404
    seen = owner_rows(services, "SELECT acknowledged_at FROM alerts WHERE id = :i", i=theirs)
    assert seen == [(None,)]


def test_only_the_owner_acknowledges_and_only_with_the_csrf_token(
    make_keys: Any, services: Services
) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    path = f"/accounts/{account}/alerts/{raised(services, account)}/acknowledge"
    assert alice.http.post(f"/api/v1{path}", json={}).status_code == 403
    owner_execute(
        services,
        "UPDATE account_memberships SET role = 'viewer' WHERE user_id = :u",
        u=alice.user.id,
    )
    assert alice.post(path).status_code in (403, 404)
    assert alice.get(f"/accounts/{account}/alerts").json()["items"][0]["acknowledged_at"] is None


def test_an_unavailable_database_is_503_not_an_empty_list(
    make_keys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = make_keys()
    path = f"/accounts/{alice.user.accounts[0]}/alerts"

    def down(*_: object) -> None:
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    monkeypatch.setattr(routes, "account_tx", down)
    for response in (alice.get(path), alice.post(f"{path}/{uuid.uuid4()}/acknowledge")):
        assert (response.status_code, response.json()["code"]) == (503, "unavailable")
