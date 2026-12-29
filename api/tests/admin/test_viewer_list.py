"""The account owner's list of who they gave read-only access to (TD-68, #448), over HTTP.

The list must never say whether an address has a login (owner decision, 8 Dec 2026), and ending a
line must really end the access.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest

from tradeapi.app import create_app
from tradeapi.rbac import Declaration
from tradeapi.rbac.deps import check_declarations

from ..auth.conftest import SeededUser, Services, owner_rows, require_services, seed_user
from ..conftest import LogCapture, make_settings
from ..owner.conftest import KeyClient
from .conftest import admin_context, step_up_post

require_services()


@pytest.fixture
def alice(make_keys: Any) -> KeyClient:
    client: KeyClient = make_keys()
    assert client.register("k1").status_code == 201
    return client


def path(client: KeyClient) -> str:
    return f"/accounts/{client.user.accounts[0]}/viewers"


def change(client: KeyClient, access: str, **what: str) -> tuple[int, bytes]:
    payload = {"account_id": str(client.user.accounts[0]), "access": access, **what}
    response = step_up_post(client, path(client), f"account.viewer.{access}", payload)
    return response.status_code, response.content


def entries(client: KeyClient) -> list[dict[str, Any]]:
    client.tick()
    response = client.http.get(f"/api/v1{path(client)}")
    assert response.status_code == 200, response.text
    assert response.headers.get_list("cache-control") == ["no-store"]
    body = response.json()
    assert set(body) == {"account_id", "entries"}
    found: list[dict[str, Any]] = body["entries"]
    return found


def read_as(client: KeyClient, account: object) -> int:
    client.tick()
    status: int = client.http.get(f"/api/v1/accounts/{account}/risk").status_code
    return status


def choose(client: KeyClient, account: object) -> int:
    status: int = client.post("/auth/account", {"account_id": str(account)}).status_code
    return status


def test_a_known_and_an_unknown_address_look_the_same(
    alice: KeyClient, services: Services, logs: LogCapture
) -> None:
    known = seed_user(services, accounts=0).email
    unknown = f"nobody-{uuid.uuid4().hex[:8]}@example.invalid"
    answers = {change(alice, "grant", email=e) for e in (known, unknown)}
    assert len(answers) == 1
    rows = entries(alice)
    assert {row["email"] for row in rows} == {known, unknown}
    for row in rows:
        assert set(row) == {"id", "email", "recorded", "granted_at"}
        assert row["recorded"] is True
    # Ending them answers the same too, and both lines are gone.
    ended = {change(alice, "revoke", entry_id=row["id"]) for row in rows}
    assert len(ended) == 1 and next(iter(ended))[0] == 202
    assert entries(alice) == []
    assert known not in logs.text and unknown not in logs.text


def test_the_address_is_stored_sealed(alice: KeyClient, services: Services) -> None:
    email = f"Sealed-{uuid.uuid4().hex[:8]}@Example.invalid"
    change(alice, "grant", email=email)
    [(ciphertext,)] = owner_rows(
        services,
        "SELECT email_ct FROM viewer_access WHERE account_id = :a",
        a=alice.user.accounts[0],
    )
    assert email.lower().encode() not in bytes(ciphertext)
    assert [row["email"] for row in entries(alice)] == [email.lower()]


def test_a_viewer_whose_access_ended_is_refused_on_the_next_request(
    alice: KeyClient, make_keys: Any
) -> None:
    bob: KeyClient = make_keys()
    account = alice.user.accounts[0]
    assert choose(bob, account) == 403
    change(alice, "grant", email=bob.user.email)
    assert choose(bob, account) == 200
    assert read_as(bob, account) == 200
    # A viewer never reads who else may look, and cannot give access.
    bob.tick()
    assert bob.http.get(f"/api/v1{path(alice)}").status_code == 403
    payload = {"account_id": str(account), "email": "x@example.invalid", "access": "grant"}
    assert bob.post(path(alice), {"payload": payload}).status_code == 403
    [entry] = entries(alice)
    change(alice, "revoke", entry_id=entry["id"])
    assert read_as(bob, account) == 403
    assert choose(bob, account) == 403


def test_another_accounts_list_and_lines_are_out_of_reach(
    alice: KeyClient, make_keys: Any, services: Services
) -> None:
    bob = seed_user(services, accounts=0)
    change(alice, "grant", email=bob.email)
    [entry] = entries(alice)
    mallory: KeyClient = make_keys()
    assert mallory.register("k1").status_code == 201
    mallory.tick()
    assert mallory.http.get(f"/api/v1{path(alice)}").status_code == 403
    assert entries(mallory) == []
    # With their own account in the path, a line of another account is simply not theirs.
    assert change(mallory, "revoke", entry_id=entry["id"])[0] == 202
    assert [row["id"] for row in entries(alice)] == [entry["id"]]
    assert owner_rows(
        services, "SELECT role FROM account_memberships WHERE user_id = :u", u=bob.id
    ) == [("viewer",)]


@pytest.mark.parametrize(
    "what",
    [
        {"access": "grant"},
        {"access": "revoke"},
        {"access": "grant", "entry_id": str(uuid.uuid4())},
        {"access": "revoke", "entry_id": str(uuid.uuid4()), "email": "x@example.invalid"},
        {"access": "revoke", "entry_id": "1"},
    ],
)
def test_a_change_names_exactly_one_thing(alice: KeyClient, what: dict[str, str]) -> None:
    payload = {"account_id": str(alice.user.accounts[0]), **what}
    response = alice.post(path(alice), {"payload": payload})
    assert (response.status_code, response.json()["code"]) == (422, "invalid_payload")


def test_ending_needs_the_security_key(alice: KeyClient) -> None:
    change(alice, "grant", email="someone@example.invalid")
    [entry] = entries(alice)
    payload = {
        "account_id": str(alice.user.accounts[0]),
        "access": "revoke",
        "entry_id": entry["id"],
    }
    assert alice.post(path(alice), {"payload": payload}).status_code == 403
    assert len(entries(alice)) == 1


def test_an_erased_person_leaves_a_line_without_an_address(
    alice: KeyClient, make_keys: Callable[..., KeyClient], services: Services
) -> None:
    bob: SeededUser = seed_user(services, accounts=0)
    change(alice, "grant", email=bob.email)
    platform = make_keys(platform_role="owner", accounts=0)
    assert platform.register("k1").status_code == 201
    admin_context(platform)
    payload = {"user_id": str(bob.id)}
    body = {"payload": payload, "step_up": platform.proof("k1", "user.erase", payload)}
    platform.tick()
    token = platform.auth.csrf_token or platform.auth.get_csrf()
    response = platform.http.post(
        f"/api/v1/admin/users/{bob.id}/erase",
        json=body,
        headers={"X-CSRF-Token": token, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert response.status_code == 200, response.text
    [entry] = entries(alice)
    assert entry["email"] is None and entry["recorded"] is True
    assert change(alice, "revoke", entry_id=entry["id"])[0] == 202
    assert entries(alice) == []


def test_no_route_that_changes_an_account_is_open_to_a_viewer() -> None:
    """``rbac/test_matrix.py`` calls every route as a viewer and gets 403 where the declaration
    says so. This names the only changing routes whose declaration lets a viewer in: they change
    the signed-in person's own sign-in, never an account."""
    routes = check_declarations(create_app(make_settings(), checks={}))
    closed = {Declaration.ACCOUNT_OWNER, Declaration.PLATFORM_ADMIN, Declaration.PLATFORM_OWNER}
    open_to_a_viewer = {
        route
        for route, declaration in routes.items()
        if route.split(" ")[0] not in {"GET", "WS"} and declaration not in closed
    }
    assert {route.split(" ")[1].split("/")[3] for route in open_to_a_viewer} <= {
        "auth",
        "webauthn",
        "owner",
    }
