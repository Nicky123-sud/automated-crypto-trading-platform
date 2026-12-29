"""TD-67 Part B (#447): the owner's own, stricter limits through the real app and database, with
software keys that sign for real, and what the risk and capital reads then show."""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from tradeapi.risk_read.limits import ACTION

from ..auth.conftest import Services, owner_execute, owner_rows
from ..halt.test_halt_routes import audit, owner_client, unhalt
from .test_risk_routes import RISK_TOML, capital, day_start, snapshot

STRICTER = ("0.0025", "0.01", "0.05")
PLATFORM = ("0.005", "0.02", "0.10")


def choose(
    client: Any, values: tuple[str, str, str] = STRICTER, *, account: object = None, **over: Any
) -> httpx.Response:
    own = client.user.accounts[0]
    payload = {
        "account_id": str(account or own),
        "risk_per_trade": values[0],
        "daily_loss_limit": values[1],
        "max_drawdown": values[2],
    } | over
    proof = client.proof("k1", ACTION, payload)
    response: httpx.Response = client.post(
        f"/accounts/{account or own}/risk-limits", {"payload": payload, "step_up": proof}
    )
    return response


def read(client: Any, what: str = "risk") -> dict[str, Any]:
    response = client.get(f"/accounts/{client.user.accounts[0]}/{what}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def shown(body: dict[str, Any]) -> list[tuple[str | None, str | None]]:
    limits = body["limits"]
    return [
        (limits[name]["account_value"], limits[name]["in_force"])
        for name in ("risk_per_trade", "daily_loss", "max_drawdown")
    ]


@pytest.fixture
def desk(make_keys: Any, services: Services) -> Any:
    client = owner_client(make_keys)
    app: Any = client.auth.client.app
    app.state.settings = app.state.settings.model_copy(update={"risk_config": RISK_TOML})
    capital(services, client.user.accounts[0], client.user.id, "simulated")
    unhalt(services, client.user.accounts[0])
    unhalt(services, None)
    return client


def test_a_stricter_choice_counts_at_once_everywhere(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    day_start(services, account, "10000")
    snapshot(services, account, "9900")
    before = read(desk)
    assert shown(before) == [(None, value) for value in PLATFORM]
    assert (before["capital"]["floor"], before["capital"]["drawdown_fraction"]) == (
        "9000",
        "0.010000",
    )
    assert before["limits"]["waiting"] is None

    response = choose(desk)
    assert (response.status_code, response.json()["result"]) == (200, "set"), response.text
    body = read(desk)
    assert shown(body) == [(value, value) for value in STRICTER]
    assert body["limits"]["pair_exposure"]["account_value"] is None
    assert body["daily_loss"]["limit_used_fraction"] == "1.000000"  # 1% of 1%
    for part in (body["capital"], read(desk, "capital")["capital"]):
        assert Decimal(part["floor"]) == 9500
        assert (part["above_floor"], part["floor_updated_at"]) == ("400.00000000", None)
    ((actor, details),) = audit(services, "risk.limits.changed", account)
    assert (actor, details["max_drawdown"]) == (desk.user.id, "0.05")


def test_a_looser_choice_waits_a_day_and_can_be_cancelled(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    assert choose(desk).status_code == 200
    response = choose(desk, PLATFORM)
    assert response.json()["result"] == "waiting"
    body = read(desk)
    assert shown(body) == [(value, value) for value in STRICTER]
    waiting = body["limits"]["waiting"]
    assert waiting["effective_at"] == response.json()["effective_at"]
    assert (waiting["risk_per_trade"], waiting["daily_loss"]) == PLATFORM[:2]

    path = f"/accounts/{account}/risk-limits/{waiting['id']}/cancel"
    assert desk.post(path, {}).json() == {"result": "cancelled"}
    assert read(desk)["limits"]["waiting"] is None
    again = desk.post(path, {})
    assert (again.status_code, again.json()["code"]) == (409, "not_waiting")
    unknown = desk.post(f"/accounts/{account}/risk-limits/{uuid.uuid4()}/cancel", {})
    assert unknown.status_code == 404
    assert len(audit(services, "risk.limits.cancelled", account)) == 1


def test_while_halted_only_a_stricter_choice_is_taken(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    owner_execute(services, "UPDATE halt_state SET halted = TRUE WHERE account_id = :a", a=account)
    assert choose(desk).json()["result"] == "set"
    response = choose(desk, PLATFORM)
    assert (response.status_code, response.json()["code"]) == (409, "halted")
    assert read(desk)["limits"]["waiting"] is None
    ((_, details),) = audit(services, "account.risk_limits.refused", account)
    assert details == {"reason": "halted"}


def test_zeros_at_the_end_mean_nothing(desk: Any) -> None:
    assert choose(desk, ("0.0050000", "0.0200000000", "0.10000000")).json()["result"] == "set"
    assert shown(read(desk)) == [(None, value) for value in PLATFORM]


@pytest.mark.parametrize(
    "over",
    [
        {"risk_per_trade": "0.0051"},
        {"daily_loss_limit": "0.0200001"},
        {"max_drawdown": "0.11"},
        {"max_drawdown": "0.0"},
        {"max_drawdown": "0.0500001"},
        {"max_drawdown": "-0.05"},
        {"max_drawdown": "5E-2"},
        {"max_drawdown": 0},
        {"max_drawdown": None},
        {"max_drawdown": "0.0\u0665"},
        {"account_id": str(uuid.uuid4())},
        {"max_pair_exposure": "0.9"},
    ],
)
def test_a_value_outside_the_platform_limits_is_refused(
    desk: Any, services: Services, over: dict[str, Any]
) -> None:
    response = choose(desk, **over)
    assert (response.status_code, response.json()["code"]) == (422, "invalid_payload")
    rows = owner_rows(
        services,
        "SELECT count(*) FROM account_risk_limits WHERE account_id = :a",
        a=desk.user.accounts[0],
    )
    assert rows[0][0] == 1


def test_nothing_changes_without_the_key_or_with_other_values(desk: Any) -> None:
    account = desk.user.accounts[0]
    payload = {
        "account_id": str(account),
        "risk_per_trade": "0.0025",
        "daily_loss_limit": "0.01",
        "max_drawdown": "0.05",
    }
    path = f"/accounts/{account}/risk-limits"
    assert desk.post(path, {"payload": payload}).json()["code"] == "step_up_required"
    proof = desk.proof("k1", ACTION, payload)
    other = payload | {"max_drawdown": "0.09"}
    refused = desk.post(path, {"payload": other, "step_up": proof})
    assert refused.json()["code"] == "step_up_failed"
    assert shown(read(desk)) == [(None, value) for value in PLATFORM]


def test_another_account_is_not_found(make_keys: Any, desk: Any, services: Services) -> None:
    bob = owner_client(make_keys)
    account = desk.user.accounts[0]
    assert choose(desk).status_code == 200
    assert choose(desk, PLATFORM).json()["result"] == "waiting"
    change = read(desk)["limits"]["waiting"]["id"]
    for theirs in (account, uuid.uuid4()):
        assert bob.post(f"/accounts/{theirs}/risk-limits", {"payload": {}}).status_code == 404
        path = f"/accounts/{theirs}/risk-limits/{change}/cancel"
        assert bob.post(path, {}).status_code == 404
    own = f"/accounts/{bob.user.accounts[0]}/risk-limits/{change}/cancel"
    assert bob.post(own, {}).status_code == 404
    assert read(desk)["limits"]["waiting"]["id"] == change
    assert shown(read(bob))[0][0] is None


def test_a_viewer_reads_the_limits_but_changes_nothing(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    assert choose(desk).status_code == 200
    assert choose(desk, PLATFORM).json()["result"] == "waiting"
    change = read(desk)["limits"]["waiting"]["id"]
    owner_execute(
        services, "UPDATE account_memberships SET role = 'viewer' WHERE account_id = :a", a=account
    )
    assert shown(read(desk))[0] == ("0.0025", "0.0025")
    assert desk.post(f"/accounts/{account}/risk-limits", {"payload": {}}).status_code == 403
    path = f"/accounts/{account}/risk-limits/{change}/cancel"
    assert desk.post(path, {}).status_code == 403


def test_limits_that_cannot_be_read_show_no_floor_and_nothing_in_force(
    desk: Any, services: Services
) -> None:
    account = desk.user.accounts[0]
    snapshot(services, account, "9900")
    app = desk.auth.client.app
    known = app.state.settings
    app.state.settings = known.model_copy(update={"risk_config": Path("/nowhere/risk.toml")})
    assert read(desk)["capital"]["reason"] == "limits_unreadable"
    app.state.settings = known
    owner_execute(services, "DELETE FROM account_risk_limits WHERE account_id = :a", a=account)
    body = read(desk)
    assert body["limits"]["reason"] == "account_limits_unknown"
    assert shown(body) == [(None, None)] * 3
    assert body["daily_loss"]["limit_used_fraction"] is None
    for part in (body["capital"], read(desk, "capital")["capital"]):
        assert (part["reason"], part["floor"], part["above_floor"]) == (
            "account_limits_unknown",
            None,
            None,
        )
        assert part["drawdown_fraction"] == "0.010000"
