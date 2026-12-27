"""S6-16 (#334), S6-12 (#302): the account's alerts, read and marked as seen, with the database."""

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
    for tail in ("", "/history", "/count"):
        assert alice.get(f"/accounts/{bob.user.accounts[0]}/alerts{tail}").status_code == 404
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
    reads = [alice.get(path + tail) for tail in ("", "/history", "/count")]
    for response in (*reads, alice.post(f"{path}/{uuid.uuid4()}/acknowledge")):
        assert (response.status_code, response.json()["code"]) == (503, "unavailable")


def past(services: Services, account: uuid.UUID, minutes_ago: int, kind: str = "halted") -> str:
    """An alert that is over and seen."""
    alert = str(uuid.uuid4())
    owner_execute(
        services,
        "INSERT INTO alerts"
        " (id, account_id, kind, severity, resolved_at, acknowledged_at, opened_at)"
        " VALUES (:id, :a, :k, 'critical', now(), now(),"
        " date_trunc('minute', now()) - :m * interval '1 minute')",
        id=alert,
        a=account,
        k=kind,
        m=minutes_ago,
    )
    return alert


def test_history_holds_what_is_over_and_seen_newest_first_in_pages(
    make_keys: Any, services: Services
) -> None:
    alice, bob = make_keys(), make_keys()
    account = alice.user.accounts[0]
    live, unseen = raised(services, account), raised(services, account, "halted", over=True)
    # Two opened at the same moment: the id decides, so no page repeats or skips one.
    same = sorted((past(services, account, 5), past(services, account, 5)), reverse=True)
    expected = [past(services, account, 1), *same, past(services, account, 9)]
    past(services, bob.user.accounts[0], 2)
    path = f"/accounts/{account}/alerts"
    assert {i["id"] for i in alice.get(path).json()["items"]} == {live, unseen}
    found, cursor, pages = [], "", 0
    while pages == 0 or cursor:
        response = alice.get(f"{path}/history?limit=1" + (f"&cursor={cursor}" if cursor else ""))
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        body = response.json()
        found += [i["id"] for i in body["items"]]
        cursor, pages = body["next_cursor"], pages + 1
    assert (found, pages) == (expected, 4)
    whole = alice.get(f"{path}/history").json()
    assert ([i["id"] for i in whole["items"]], whole["next_cursor"]) == (expected, None)
    assert alice.get(f"{path}/history?cursor=nonsense").status_code == 422


def test_the_count_is_of_what_nobody_has_seen(make_keys: Any, services: Services) -> None:
    alice, bob = make_keys(), make_keys()
    account = alice.user.accounts[0]
    path = f"/accounts/{account}/alerts"
    last_round(services, None)
    body = alice.get(f"{path}/count").json()
    assert (body["unseen"], body["critical"], body["watching"]) == (0, 0, "not_running")
    last_round(services, 5)
    first = raised(services, account)
    raised(services, account, "halted", over=True)
    owner_execute(services, "UPDATE alerts SET severity = 'warning' WHERE id = :i", i=first)
    past(services, account, 3)
    raised(services, bob.user.accounts[0])
    response = alice.get(f"{path}/count")
    body = response.json()
    assert response.headers["cache-control"] == "no-store"
    assert set(body) == {"watching", "unseen", "critical", "as_of"}
    assert (body["unseen"], body["critical"], body["watching"]) == (2, 1, "running")
    alice.post(f"{path}/{first}/acknowledge")
    assert alice.get(f"{path}/count").json()["unseen"] == 1


def test_alerts_about_the_machine_are_for_the_platform_owner(
    make_keys: Any, services: Services
) -> None:
    for role, shown in (("none", {"prices_stale"}), ("owner", {"prices_stale", *routes.MACHINE})):
        user = make_keys(platform_role=role)
        account = user.user.accounts[0]
        path = f"/accounts/{account}/alerts"
        for kind in ("prices_stale", *routes.MACHINE):
            raised(services, account, kind)
            past(services, account, 1, kind)
        assert {i["kind"] for i in user.get(path).json()["items"]} == shown
        assert {i["kind"] for i in user.get(f"{path}/history").json()["items"]} == shown
        assert user.get(f"{path}/count").json()["unseen"] == len(shown)


def test_no_delivery_channel_is_named_in_any_answer(make_keys: Any, services: Services) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    raised(services, account)
    past(services, account, 1)
    owner_execute(services, "UPDATE alerts SET notices = 2, notified_at = now()")
    for tail in ("", "/history", "/count"):
        answer = alice.get(f"/accounts/{account}/alerts{tail}").text.lower()
        for word in ("telegram", "chat", "token", "email", "recipient", "acknowledged_by"):
            assert word not in answer
        assert str(alice.user.id) not in answer
