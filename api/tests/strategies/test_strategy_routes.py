"""S3-09a: strategy configuration routes through the real app, database and Redis.

Users sign in with password and TOTP and confirm with software keys that sign for real. Nothing
here starts trading: the loader (engine) runs only configurations in force."""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest

from ..auth.conftest import Services, owner_execute, owner_rows, require_services
from ..owner.conftest import KeyClient

require_services()

APPROVE = "strategy_config.approve"
WITHDRAW = "strategy_config.withdraw"
CONFIG = {
    "pairs": ["BTC/USDT"],
    "allocation": "0.25",
    "params": {"stop_distance": "0.02"},
    "timeframe": "1h",
}


@pytest.fixture(autouse=True)
def platform_running(services: Services) -> Iterator[None]:
    """A risk-increasing approval is refused while the platform is halted (it starts halted, 0001):
    clear it for each test and put the previous state back afterwards."""
    before = owner_rows(services, "SELECT halted FROM halt_state WHERE account_id IS NULL")[0][0]
    owner_execute(services, "UPDATE halt_state SET halted = FALSE WHERE account_id IS NULL")
    yield
    owner_execute(
        services, "UPDATE halt_state SET halted = :h WHERE account_id IS NULL", h=bool(before)
    )


def set_account_halt(services: Services, account: object, *, halted: bool) -> None:
    owner_execute(
        services,
        "UPDATE halt_state SET halted = :h, level = CASE WHEN :h THEN 'L2' END"
        " WHERE account_id = :a",
        h=halted,
        a=account,
    )


def owner_client(make_keys: Any, services: Services) -> KeyClient:
    client: KeyClient = make_keys()
    assert client.register("k1").status_code == 201
    set_account_halt(services, client.user.accounts[0], halted=False)  # new accounts start halted
    return client


def propose(
    client: KeyClient, body: dict[str, Any], strategy: str = "ema_rsi_trend"
) -> httpx.Response:
    return client.post(f"/strategies/{strategy}/configs", body)


def approve(client: KeyClient, proposed: dict[str, Any], **override: Any) -> httpx.Response:
    payload = {
        "config_id": proposed["config_id"],
        "config_hash": proposed["config_hash"],
        **override,
    }
    proof = client.proof("k1", APPROVE, payload)
    return client.post(
        f"/configs/{proposed['config_id']}/approve", {"payload": payload, "step_up": proof}
    )


def audit(services: Services, account: object) -> list[str]:
    rows = owner_rows(
        services,
        "SELECT action FROM audit_log WHERE account_id = :a AND action LIKE"
        " 'account.strategy_config.%' ORDER BY chain_seq",
        a=account,
    )
    return [r[0] for r in rows]


def test_propose_approve_and_list(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    response = propose(alice, CONFIG)
    assert response.status_code == 201, response.text
    proposed = response.json()
    assert proposed["risk_increasing"] is True  # from cash to trading
    assert proposed["takes_effect"] == "24 hours after approval"
    listed = alice.get("/strategies").json()
    assert listed["configs"][0]["state"] == "proposed" and listed["in_force"] == {}
    approved = approve(alice, proposed)
    assert approved.status_code == 200, approved.text
    listed = alice.get("/strategies").json()
    assert listed["configs"][0]["state"] == "pending" and listed["in_force"] == {}
    assert audit(services, account) == [
        "account.strategy_config.proposed",
        "account.strategy_config.approved",
    ]


def test_a_decrease_takes_effect_at_once(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    first = propose(alice, CONFIG).json()
    assert approve(alice, first).status_code == 200
    # Make the first one in force without waiting: the table owner moves its times back.
    _backdate(services, alice.user.accounts[0], first["config_id"])
    smaller = propose(alice, {**CONFIG, "allocation": "0.10"}).json()
    assert smaller["risk_increasing"] is False and smaller["takes_effect"] == "on approval"
    approved = approve(alice, smaller)
    assert approved.status_code == 200 and approved.json()["risk_increasing"] is False
    listed = alice.get("/strategies").json()
    assert listed["in_force"]["ema_rsi_trend"] == smaller["config_id"]
    larger = propose(alice, {**CONFIG, "allocation": "0.50"}).json()
    assert larger["risk_increasing"] is True


def _backdate(services: Services, account: object, config: str) -> None:
    owner_execute(
        services,
        "UPDATE config_approvals SET approved_at = approved_at - interval '25 hours',"
        " effective_at = effective_at - interval '25 hours'"
        " WHERE config_id = :c AND account_id = :a",
        c=config,
        a=account,
    )


def test_cancel_inside_the_window(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    path = f"/configs/{proposed['config_id']}/cancel"
    assert alice.post(path, {}).status_code == 409  # not approved yet
    assert approve(alice, proposed).status_code == 200
    response = alice.post(path, {})
    assert response.status_code == 200 and response.json()["result"] == "cancelled"
    listed = alice.get("/strategies").json()
    assert listed["configs"][0]["state"] == "cancelled" and listed["in_force"] == {}


def test_the_approval_is_bound_to_the_hash(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    wrong = approve(alice, proposed, config_hash="0" * 64)
    assert wrong.status_code == 409 and wrong.json()["code"] == "config_changed"
    assert approve(alice, proposed).status_code == 200
    assert approve(alice, proposed).status_code == 409  # already approved


def test_approval_needs_the_step_up(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    payload = {"config_id": proposed["config_id"], "config_hash": proposed["config_hash"]}
    path = f"/configs/{proposed['config_id']}/approve"
    assert alice.post(path, {"payload": payload}).status_code == 403
    other = {**payload, "config_id": "00000000-0000-0000-0000-000000000000"}
    assert alice.post(path, {"payload": other}).status_code == 422  # payload must name the path


def test_the_client_cannot_set_the_risk_flag_or_bad_values(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys, services)
    for body in (
        {**CONFIG, "risk_increasing": False},  # the server computes it
        {**CONFIG, "pairs": ["DOGE/USDT"]},
        {**CONFIG, "allocation": 0.25},  # a JSON number
        {**CONFIG, "params": {"risk_per_trade": "0.01"}},  # risk limits are not configured here
        {**CONFIG, "timeframe": "1m"},  # recorded, but not a size a strategy may trade on
        {k: v for k, v in CONFIG.items() if k != "timeframe"},
    ):
        response = propose(alice, body)
        assert response.status_code == 422, body
    assert propose(alice, CONFIG, strategy="Bad-Name").status_code == 422
    assert audit(services, alice.user.accounts[0]).count("account.strategy_config.refused") == 7


def test_another_accounts_configuration_is_not_found(make_keys: Any, services: Services) -> None:
    alice, bob = owner_client(make_keys, services), owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    assert approve(bob, proposed).status_code == 404
    assert bob.post(f"/configs/{proposed['config_id']}/cancel", {}).status_code == 404
    assert bob.get("/strategies").json()["configs"] == []


def _delay(response: httpx.Response) -> timedelta:
    body = response.json()
    return datetime.fromisoformat(body["effective_at"]) - datetime.fromisoformat(
        body["approved_at"]
    )


def test_a_stale_proposal_gets_the_full_delay(make_keys: Any, services: Services) -> None:
    """Review of #197: 0.5 proposed while 0.5 was in force, then the active value cut to 0.05.
    Approving the 0.5 proposal is judged against 0.05: an increase, 24 hours."""
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    first = propose(alice, {**CONFIG, "allocation": "0.5"}).json()
    assert approve(alice, first).status_code == 200
    _backdate(services, account, first["config_id"])
    stale = propose(alice, {**CONFIG, "allocation": "0.5"}).json()
    assert stale["risk_increasing"] is False  # true when it was proposed
    cut = propose(alice, {**CONFIG, "allocation": "0.05"}).json()
    assert _delay(approve(alice, cut)) == timedelta(0)
    approved = approve(alice, stale)
    assert approved.status_code == 200, approved.text
    assert approved.json()["risk_increasing"] is True
    assert _delay(approved) == timedelta(hours=24)
    listed = alice.get("/strategies").json()
    assert listed["in_force"]["ema_rsi_trend"] == cut["config_id"]  # 0.5 is pending, not in force


def test_a_risk_increase_is_refused_while_the_account_is_halted(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    proposed = propose(alice, CONFIG).json()
    set_account_halt(services, account, halted=True)
    refused = approve(alice, proposed)
    assert refused.status_code == 409 and refused.json()["code"] == "halted"
    assert audit(services, account)[-1] == "account.strategy_config.refused"
    set_account_halt(services, account, halted=False)
    assert approve(alice, proposed).status_code == 200  # not consumed by the refusal


def test_a_stored_config_that_no_longer_validates_is_refused(
    make_keys: Any, services: Services
) -> None:
    """Revalidated at approval under today's rules (here: a risk-limit name in the stored row)."""
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    proposed = propose(alice, CONFIG).json()
    owner_execute(
        services,
        'UPDATE strategy_configs SET params = \'{"risk_per_trade": "0.01"}\''
        " WHERE id = :c AND account_id = :a",
        c=proposed["config_id"],
        a=account,
    )
    refused = approve(alice, proposed)
    assert refused.status_code == 409 and refused.json()["code"] == "config_invalid"
    rows = owner_rows(
        services,
        "SELECT details->>'result' FROM audit_log WHERE account_id = :a"
        " AND action = 'account.strategy_config.refused' ORDER BY chain_seq DESC LIMIT 1",
        a=account,
    )
    assert rows == [("config_invalid",)]
    approvals = owner_rows(
        services,
        "SELECT count(*) FROM config_approvals WHERE config_id = :c",
        c=proposed["config_id"],
    )
    assert approvals == [(0,)]


# Second review of #197: an older pending increase never becomes active after a newer reduction


def _review_sequence(alice: KeyClient, services: Services) -> tuple[str, dict[str, Any], str]:
    """v1 at 0.05 in force; v2 at 0.5 approved (pending 24 hours); v3 at 0.04 approved (at once)."""
    account = alice.user.accounts[0]
    v1 = propose(alice, {**CONFIG, "allocation": "0.05"}).json()
    assert approve(alice, v1).status_code == 200
    _backdate(services, account, v1["config_id"])
    v2 = propose(alice, {**CONFIG, "allocation": "0.5"}).json()
    assert _delay(approve(alice, v2)) == timedelta(hours=24)
    v3 = propose(alice, {**CONFIG, "allocation": "0.04"}).json()
    assert _delay(approve(alice, v3)) == timedelta(0)
    return v1["config_id"], v2, v3["config_id"]


def test_a_newer_reduction_supersedes_the_pending_increase(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    v1, v2, v3 = _review_sequence(alice, services)
    listed = alice.get("/strategies").json()
    states = {c["config_id"]: c for c in listed["configs"]}
    assert states[v2["config_id"]]["state"] == "superseded"
    assert states[v2["config_id"]]["superseded_by"] == v3
    assert states[v3]["state"] == "effective"
    assert listed["in_force"]["ema_rsi_trend"] == v3
    trail = audit(services, account)
    assert trail[-2:] == ["account.strategy_config.superseded", "account.strategy_config.approved"]
    # A day later (every stored time moved back 25 hours), v2's effective_at is past: still v3.
    for config in (v1, v2["config_id"], v3):
        owner_execute(
            services,
            "UPDATE config_approvals SET approved_at = approved_at - interval '25 hours',"
            " effective_at = effective_at - interval '25 hours',"
            " superseded_at = superseded_at - interval '25 hours'"
            " WHERE config_id = :c AND account_id = :a",
            c=config,
            a=account,
        )
    later = alice.get("/strategies").json()
    assert later["in_force"]["ema_rsi_trend"] == v3
    assert {c["config_id"]: c["state"] for c in later["configs"]}[v2["config_id"]] == "superseded"


def test_a_superseded_configuration_cannot_be_approved_again(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    _, v2, v3 = _review_sequence(alice, services)
    refused = approve(alice, v2)
    assert refused.status_code == 409 and refused.json()["code"] == "config_superseded"
    assert audit(services, account)[-1] == "account.strategy_config.refused"
    cancel = alice.post(f"/configs/{v2['config_id']}/cancel", {})
    assert cancel.status_code == 409 and cancel.json()["code"] == "not_cancellable"
    # The way back to 0.5 is a fresh proposal, judged against v3 (0.04): the full 24 hours.
    again = propose(alice, {**CONFIG, "allocation": "0.5"}).json()
    assert again["risk_increasing"] is True
    assert _delay(approve(alice, again)) == timedelta(hours=24)
    assert alice.get("/strategies").json()["in_force"]["ema_rsi_trend"] == v3


def test_a_configuration_in_force_that_no_longer_validates_counts_as_cash(
    make_keys: Any, services: Services
) -> None:
    """Fail closed: reported as invalid, absent from in_force, never the baseline, and the older
    (larger) configuration is not brought back."""
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    first = propose(alice, {**CONFIG, "allocation": "0.5"}).json()
    assert approve(alice, first).status_code == 200
    _backdate(services, account, first["config_id"])
    cut = propose(alice, {**CONFIG, "allocation": "0.25"}).json()
    assert _delay(approve(alice, cut)) == timedelta(0)
    owner_execute(
        services,
        'UPDATE strategy_configs SET params = \'{"leverage": "3"}\''
        " WHERE id = :c AND account_id = :a",
        c=cut["config_id"],
        a=account,
    )
    listed = alice.get("/strategies").json()
    assert listed["in_force"] == {}
    states = {c["config_id"]: c["state"] for c in listed["configs"]}
    assert states == {first["config_id"]: "inactive", cut["config_id"]: "invalid"}
    smaller = propose(alice, {**CONFIG, "allocation": "0.1"}).json()
    assert smaller["risk_increasing"] is True  # nothing valid in force: cash to trading


# TD-48 (#360): withdrawing, and TD-49 (#361): the candle size


def withdraw(client: KeyClient, config: str) -> httpx.Response:
    payload = {"config_id": config}
    proof = client.proof("k1", WITHDRAW, payload)
    return client.post(f"/configs/{config}/withdraw", {"payload": payload, "step_up": proof})


def _states(client: KeyClient) -> dict[str, str]:
    return {c["config_id"]: c["state"] for c in client.get("/strategies").json()["configs"]}


def test_a_withdrawal_means_cash_at_once_and_a_new_approval_waits_again(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    first = propose(alice, CONFIG).json()["config_id"], propose(alice, CONFIG).json()
    assert approve(alice, first[1]).status_code == 200
    _backdate(services, account, first[1]["config_id"])
    config = first[1]["config_id"]
    larger = propose(alice, {**CONFIG, "allocation": "0.5"}).json()
    assert approve(alice, larger).status_code == 200  # pending, compared with the one in force
    assert withdraw(alice, first[0]).json()["code"] == "not_in_force"  # never approved
    set_account_halt(services, account, halted=True)  # it only lowers risk
    done = withdraw(alice, config)
    assert done.status_code == 200, done.text
    assert done.json()["cancelled"] == [larger["config_id"]]
    set_account_halt(services, account, halted=False)
    assert alice.get("/strategies").json()["in_force"] == {}
    states = _states(alice)
    assert (states[config], states[larger["config_id"]]) == ("withdrawn", "cancelled")
    assert audit(services, account)[-2:] == [
        "account.strategy_config.cancelled",
        "account.strategy_config.withdrawn",
    ]
    again = withdraw(alice, config)
    assert again.status_code == 409 and again.json()["code"] == "not_in_force"
    assert audit(services, account)[-1] == "account.strategy_config.refused"
    assert approve(alice, first[1]).status_code == 409  # the same row is never approved again
    same = propose(alice, CONFIG).json()
    assert same["risk_increasing"] is True
    assert _delay(approve(alice, same)) == timedelta(hours=24)


def test_a_withdrawal_needs_its_own_step_up_and_the_accounts_owner(
    make_keys: Any, services: Services
) -> None:
    alice, bob = owner_client(make_keys, services), owner_client(make_keys, services)
    proposed = propose(alice, CONFIG).json()
    config = proposed["config_id"]
    assert approve(alice, proposed).status_code == 200
    _backdate(services, alice.user.accounts[0], config)
    path = f"/configs/{config}/withdraw"
    payload = {"config_id": config}
    assert alice.post(path, {"payload": payload}).status_code == 403
    wrong = alice.proof("k1", APPROVE, payload)
    assert alice.post(path, {"payload": payload, "step_up": wrong}).status_code == 403
    for bad in ({}, {"config_id": "00000000-0000-0000-0000-000000000000"}):
        assert alice.post(path, {"payload": bad}).status_code == 422
    assert withdraw(bob, config).status_code == 404
    assert _states(alice)[config] == "effective"


def test_another_candle_size_waits_24_hours(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    account = alice.user.accounts[0]
    first = propose(alice, CONFIG).json()
    assert approve(alice, first).status_code == 200
    _backdate(services, account, first["config_id"])
    listed = alice.get("/strategies").json()["configs"][0]
    assert listed["timeframe"] == "1h" and listed["state"] == "effective"
    changed = propose(alice, {**CONFIG, "timeframe": "4h", "allocation": "0.10"}).json()
    assert changed["risk_increasing"] is True  # although the allocation is smaller
    assert _delay(approve(alice, changed)) == timedelta(hours=24)
    assert alice.get("/strategies").json()["in_force"]["ema_rsi_trend"] == first["config_id"]


# Strategy tests that the approval makes count (S4-28, ADR-019) ------------------------------------

SETTINGS = {"stop_distance": "0.02"}


def strategy_test(
    services: Services, verdict: str = "pass", *, strategy: str, pair: str = "BTC/USDT", **row: Any
) -> dict[str, Any]:
    """One record, as ``g2_record_add`` leaves it (its own tests are in ``db/tests``)."""
    report = hashlib.sha256(secrets.token_bytes(8)).hexdigest()
    values = {"timeframe": "1h", "params": json.dumps(SETTINGS), "edge": "0.0125"} | row
    owner_execute(
        services,
        "WITH stored AS (INSERT INTO research_artifacts (sha256, kind, size_bytes, backend,"
        " object_key) VALUES (:r, 'report', 1, 'file', :r) RETURNING sha256), ran AS"
        " (INSERT INTO research_runs (strategy, run_kind, period_start, period_end, pairs,"
        " config_hash, inputs_hash, artifact_sha256, verdict) SELECT :s, 'walk_forward',"
        " now() - interval '1 day', now(), ARRAY[:p], :r, :r, sha256, :v FROM stored RETURNING id)"
        " INSERT INTO g2_records (run_id, report_sha256, strategy, timeframe, params_hash,"
        " code_sha256, pair, verdict, trades, expected_edge, record_hash, ran_at, created_at)"
        " SELECT id, :r, :s, :tf, g2_params_hash(CAST(:params AS jsonb)), repeat('c', 64), :p, :v,"
        " 48, CAST(:edge AS numeric), :r, clock_timestamp(), clock_timestamp() FROM ran",
        r=report,
        s=strategy,
        p=pair,
        v=verdict,
        tf=values["timeframe"],
        params=values["params"],
        edge=values["edge"],
    )
    ((record,),) = owner_rows(
        services, "SELECT id FROM g2_records WHERE report_sha256 = :r", r=report
    )
    return {"record_id": str(record), "record_hash": report}


def named() -> str:
    """A strategy of its own: records belong to no account, so every test sees them all."""
    return f"probe_{secrets.token_hex(6)}"


def test_one_key_press_approves_the_settings_and_their_test(
    make_keys: Any, services: Services
) -> None:
    alice = owner_client(make_keys, services)
    strategy = named()
    test = strategy_test(services, strategy=strategy)
    strategy_test(services, strategy=strategy, params='{"stop_distance": "0.03"}')
    strategy_test(services, strategy=strategy, pair="ETH/USDT")
    proposed = propose(alice, CONFIG, strategy).json()

    def shown() -> Any:
        return alice.get("/strategies").json()["configs"][0]["tests"]

    (seen,) = shown()  # not the test of other settings, nor of a pair it does not name
    created = seen.pop("created_at")
    assert created and seen == {
        **test,
        "pair": "BTC/USDT",
        "verdict": "pass",
        "trades": 48,
        "expected_edge": "0.0125",
        "stands": True,
        "approved": False,
    }
    assert approve(alice, proposed, tests=[test]).status_code == 200
    ((named_tests,),) = owner_rows(
        services,
        "SELECT details ->> 'strategy_tests' FROM audit_log WHERE account_id = :a"
        " AND action = 'account.strategy_config.approved'",
        a=alice.user.accounts[0],
    )
    assert named_tests == test["record_id"]  # the audit chain says which test was accepted
    assert [(t["approved"], t["stands"]) for t in shown()] == [(True, True)]
    # A newer pass does not take the approved one's place; a later fail ends it, and shows so.
    strategy_test(services, strategy=strategy)
    assert shown()[0]["record_id"] == test["record_id"]
    strategy_test(services, "fail", strategy=strategy)
    assert [(t["approved"], t["stands"]) for t in shown()] == [(True, False)]


@pytest.mark.parametrize("wrong", ["hash", "settings", "fail", "unknown"])
def test_a_test_that_does_not_count_approves_nothing(
    make_keys: Any, services: Services, wrong: str
) -> None:
    alice = owner_client(make_keys, services)
    strategy = named()
    proposed = propose(alice, CONFIG, strategy).json()
    test = strategy_test(
        services,
        "fail" if wrong == "fail" else "pass",
        strategy=strategy,
        params='{"stop_distance": "0.05"}' if wrong == "settings" else json.dumps(SETTINGS),
    )
    if wrong == "hash":
        test["record_hash"] = "0" * 64
    if wrong == "unknown":
        test["record_id"] = proposed["config_id"]
    refused = approve(alice, proposed, tests=[test])
    assert refused.status_code == 409 and refused.json()["code"] == "test_does_not_count"
    (listed,) = alice.get("/strategies").json()["configs"]
    assert listed["state"] == "proposed" and listed["approved_at"] is None
    assert audit(services, alice.user.accounts[0]) == [
        "account.strategy_config.proposed",
        "account.strategy_config.refused",
    ]
    assert approve(alice, proposed).status_code == 200  # still possible, without a test


def test_the_key_press_covers_the_tests_it_names(make_keys: Any, services: Services) -> None:
    alice = owner_client(make_keys, services)
    strategy = named()
    test = strategy_test(services, strategy=strategy)
    proposed = propose(alice, CONFIG, strategy).json()
    signed = {"config_id": proposed["config_id"], "config_hash": proposed["config_hash"]}
    proof = alice.proof("k1", APPROVE, signed)
    path = f"/configs/{proposed['config_id']}/approve"
    sent = {"payload": {**signed, "tests": [test]}, "step_up": proof}
    assert alice.post(path, sent).status_code == 403
