"""S6-05 Part A (#87): a stop from the dashboard outlives a restart of the API.

The halt is a row in the database, so a second app with its own engine and Redis client, which is
what a restarted process has, must answer "halted" to the same session.
"""

from __future__ import annotations

from typing import Any

from ..auth.conftest import AuthFactory, Services, require_services
from .test_halt_routes import STOP, STOP_PLATFORM, owner_client, platform_owner, post, unhalt

require_services()


def read_halt(client: Any) -> dict[str, Any]:
    response = client.get("/api/v1/halt")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_an_account_stop_is_still_there_after_a_restart(
    make_keys: Any, make_auth: AuthFactory, services: Services
) -> None:
    alice = owner_client(make_keys)
    account = alice.user.accounts[0]
    unhalt(services, account)
    assert read_halt(alice.http)["account"]["halted"] is False
    payload = {"account_id": str(account), "reason": "Emergency stop from the dashboard"}
    assert post(alice, "/halt/stop", STOP, payload).json()["result"] == "set"

    restarted = make_auth()
    restarted.use_cookies(dict(alice.http.cookies))
    row = read_halt(restarted.client)["account"]
    assert (row["halted"], row["level"]) == (True, "L2")


def test_a_platform_stop_is_still_there_after_a_restart(
    make_keys: Any, make_auth: AuthFactory, services: Services
) -> None:
    alice = owner_client(make_keys)
    unhalt(services, None)
    assert read_halt(alice.http)["platform"]["halted"] is False
    payload = {"reason": "Emergency stop from the dashboard"}
    stop = post(platform_owner(make_keys), "/halt/platform/stop", STOP_PLATFORM, payload)
    assert stop.json()["result"] == "set"

    restarted = make_auth()
    restarted.use_cookies(dict(alice.http.cookies))
    row = read_halt(restarted.client)["platform"]
    assert (row["halted"], row["level"]) == (True, "L2")
