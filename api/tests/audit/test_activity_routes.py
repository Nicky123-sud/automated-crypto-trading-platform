"""S2-21 (#294): the activity log, read only, with the database.

Rows are written as the owner role with a marker in every field that must never be served, and each
response's text is searched for it.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, OperationalError

from tradeapi.audit import activity

from ..admin.conftest import admin_context
from ..auth.conftest import Services, owner_execute, owner_rows

HIDDEN = "MARKERNEVERSERVED"
ITEM = {"reference", "at", "type", "severity", "description", "by", "details"}


def write(
    services: Services,
    account: uuid.UUID | None,
    action: str,
    *,
    actor: str = "api",
    user: uuid.UUID | None = None,
    **details: Any,
) -> str:
    owner_execute(
        services,
        "INSERT INTO audit_log (account_id, actor, action, actor_user_id, details)"
        " VALUES (:a, :who, :action, :u, CAST(:d AS jsonb))",
        a=account,
        who=actor,
        action=action,
        u=user,
        d=json.dumps({**details, "unlisted": HIDDEN}),
    )
    return str(owner_rows(services, "SELECT max(id) FROM audit_log")[0][0])


def activity_of(client: Any, account: object, query: str = "") -> httpx.Response:
    response: httpx.Response = client.get(f"/accounts/{account}/activity{query}")
    return response


def references(response: httpx.Response) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["reference"] for item in response.json()["items"]]


def test_events_are_newest_first_described_and_carry_only_listed_details(
    make_keys: Any, services: Services
) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    halted = write(
        services, account, "halt.set", actor="risk service", level="L2", reason="drawdown"
    )
    stored = write(
        services, account, "account.exchange_key.stored", user=alice.user.id, result="created"
    )
    unknown = write(services, account, "something.new", actor=HIDDEN, reason="x")
    response = activity_of(alice, account)
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert set(body) == {"items", "next_cursor", "as_of"}
    assert all(set(item) == ITEM for item in body["items"])
    assert references(response) == [unknown, stored, halted]
    other, key, halt = body["items"]
    assert (halt["type"], halt["severity"], halt["by"]) == ("risk", "critical", "risk service")
    assert halt["details"] == {"level": "L2", "reason": "drawdown"}
    assert (key["type"], key["by"], key["details"]) == ("security", "you", {"result": "created"})
    assert (other["type"], other["by"], other["details"]) == ("system", "system", {})
    assert body["next_cursor"] is None


def test_nothing_identifying_is_ever_served(make_keys: Any, services: Services) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    write(
        services,
        account,
        "account.strategy_config.refused",
        user=uuid.UUID(str(alice.user.id)),
        reason="refused for 203.0.113.7 by person@example.org with secret=abc123",
        config_hash="ab" * 32,
    )
    write(services, account, "account.viewer.granted", viewer=str(uuid.uuid4()), result="not_found")
    shown = activity_of(alice, account).text
    rows = owner_rows(
        services,
        "SELECT encode(hash, 'hex'), encode(prev_hash, 'hex') FROM audit_log WHERE account_id = :a",
        a=account,
    )
    secrets = [HIDDEN, "203.0.113.7", "example.org", "abc123", "ab" * 32, "not_found"]
    for secret in [
        *secrets,
        str(alice.user.id),
        alice.user.email,
        *(h for row in rows for h in row),
    ]:
        assert secret not in shown


def test_an_account_sees_only_its_own_events(make_keys: Any, services: Services) -> None:
    alice, bob = make_keys(), make_keys()
    hers = write(services, alice.user.accounts[0], "halt.set", level="L1", reason="hers")
    his = write(services, bob.user.accounts[0], "halt.set", level="L1", reason="his")
    platform = write(services, None, "auth.login.success", user=alice.user.id)
    seen = references(activity_of(alice, alice.user.accounts[0]))
    assert hers in seen
    assert not {his, platform} & set(seen)
    for other in (bob.user.accounts[0], uuid.uuid4()):
        refused = activity_of(alice, other)
        assert refused.status_code == 404
        assert refused.json()["code"] == "not_found"


def test_only_the_platform_owner_sees_platform_events(make_keys: Any, services: Services) -> None:
    owner = make_keys(platform_role="owner")
    assert owner.get("/platform/activity").status_code == 403  # the account view
    account_row = write(services, owner.user.accounts[0], "halt.set", level="L1", reason="x")
    signed_in = write(services, None, "auth.login.failure", user=owner.user.id, stage="password")
    admin_context(owner)
    response = owner.get("/platform/activity?type=security&limit=100")
    seen = references(response)
    assert signed_in in seen
    assert account_row not in references(owner.get("/platform/activity?limit=100"))
    (item,) = [i for i in response.json()["items"] if i["reference"] == signed_in]
    assert set(item) == {*ITEM, "user_id"}
    assert (item["user_id"], item["details"]) == (str(owner.user.id), {"stage": "password"})
    assert HIDDEN not in response.text

    admin = make_keys(platform_role="admin")
    assert admin.get("/platform/activity").status_code == 403
    admin_context(admin)
    assert admin.get("/platform/activity").status_code == 403


def test_paging_walks_every_event_once(make_keys: Any, services: Services) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    rows = [write(services, account, "halt.set", level="L1", reason=str(n)) for n in range(5)]
    seen: list[str] = []
    cursor = ""
    for _ in range(5):
        response = activity_of(alice, account, f"?limit=2{cursor}")
        seen += references(response)
        if response.json()["next_cursor"] is None:
            break
        cursor = f"&cursor={response.json()['next_cursor']}"
    assert seen == rows[::-1]


def test_filters_by_type_and_time(make_keys: Any, services: Services) -> None:
    alice = make_keys()
    account = alice.user.accounts[0]
    halt = write(services, account, "halt.set", level="L1", reason="x")
    key = write(services, account, "account.exchange_key.deleted", result="deleted")
    unknown = write(services, account, "something.new")
    assert references(activity_of(alice, account, "?type=risk")) == [halt]
    assert references(activity_of(alice, account, "?type=security")) == [key]
    assert references(activity_of(alice, account, "?type=system")) == [unknown]
    assert references(activity_of(alice, account, "?type=capital")) == []
    times = {i["reference"]: i["at"] for i in activity_of(alice, account).json()["items"]}
    since = f"?since={times[key]}"
    assert references(activity_of(alice, account, since)) == [unknown, key]
    assert references(activity_of(alice, account, f"?until={times[key]}")) == [halt]


@pytest.mark.parametrize(
    "query",
    [
        "?limit=0",
        "?limit=101",
        "?type=everything",
        "?since=yesterday",
        "?since=2026-12-25T10:00:00",  # no time zone
        "?cursor=%21%21",
        "?cursor=LTE",  # -1
        "?cursor=OTk5OTk5OTk5OTk5OTk5OTk5OQ",  # above bigint
    ],
)
def test_a_bad_query_is_422(make_keys: Any, query: str) -> None:
    alice = make_keys()
    assert activity_of(alice, alice.user.accounts[0], query).status_code == 422


def test_an_unavailable_database_is_never_an_empty_log(
    make_keys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = make_keys()

    async def fails(*_: object, **__: object) -> None:
        raise OperationalError("SELECT", {}, Exception(HIDDEN))

    monkeypatch.setattr(activity, "_page", fails)
    response = activity_of(alice, alice.user.accounts[0])
    assert (response.status_code, response.json()["code"]) == (503, "unavailable")
    assert HIDDEN not in response.text


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO audit_log (actor, action) VALUES ('api', 'forged')",
        "UPDATE audit_log SET action = 'forged'",
        "DELETE FROM audit_log",
        "TRUNCATE audit_log",
    ],
)
def test_the_api_cannot_write_the_audit_log(services: Services, statement: str) -> None:
    engine = create_engine(services.api_url)
    try:
        with (
            engine.connect() as conn,
            pytest.raises(DBAPIError, match=r"permission denied for table audit_log"),
        ):
            conn.execute(text(statement))
    finally:
        engine.dispose()


def test_there_is_no_route_that_changes_an_event(make_keys: Any) -> None:
    alice = make_keys()
    path = f"/accounts/{alice.user.accounts[0]}/activity"
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert alice.http.request(method, f"/api/v1{path}").status_code == 405
