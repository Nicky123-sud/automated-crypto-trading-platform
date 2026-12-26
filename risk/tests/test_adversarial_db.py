"""S4-14 Part A (#72): adversarial tests for the merged risk service, against PostgreSQL.

Each test names a GOAL and shows that it fails, through the real service as ``risk_login``:
replayed requests, cross-account request-id reuse, sizing smuggled into the request, odd number
notations, halt races, and the capital-floor and daily-loss boundaries at full Decimal precision.
The strongest property is checked last: no request built by mutating a valid one is ever approved
(the pipeline refuses every entry until S4-04 Part B, and these tests keep it honest after).

Public repository: tests show that attacks fail; they do not document a working exploit.
Needs ``DATABASE_URL`` like ``test_risk_service_db``; skips without it unless ``REQUIRE_DB=1``.
"""

from __future__ import annotations

import asyncio
import json
import random
import threading
import time
import uuid
from typing import Any

import httpx
import pytest
import test_risk_service_db as base
from risk_signing import TEST_KEY, paper
from riskengine.app import create_app
from riskengine.auth import signed_headers
from riskengine.gate import GateConfig, GateInputs
from riskengine.gate import evaluate as evaluate_gate
from sqlalchemy import Engine, text
from sqlalchemy.ext.asyncio import create_async_engine
from test_risk_service_db import (
    BACKEND,
    NOW,
    a_day,
    halt_set,
    new_account,
    request,
    rows,
    set_capital,
    set_scope,
)

# The fixtures of the S4-02..S4-05 database suite, shared by name (that module skips without a
# database, and so this one does too).
owner = base.owner
risk_url = base.risk_url
platform_clear = base.platform_clear
client = base.client

PATH = "/v1/approvals"


# The refusal of the last merged step, which every request that passes halt, day and floor reaches.
# S4-06 Part A: the last step any request reaches is the gate, refusing with every reason.
LAST = evaluate_gate(GateConfig(), GateInputs(config_effective=False))
LAST_STEP = "<the gate refusal>"


def signed(body: bytes) -> dict[str, str]:
    return {"content-type": "application/json"} | signed_headers(TEST_KEY, "POST", PATH, body)


def assert_refusal(out: dict[str, Any]) -> None:
    assert out["decision"] == "refuse"
    assert out["approval_id"] is None
    assert out["quantity"] is None
    assert out["client_order_id"] is None
    assert out["risk_amount"] is None


def ready_account(owner: Engine, risk_url: str) -> uuid.UUID:
    """An account that passes every merged check (halt, day, floor) and so reaches the last
    step: since S4-04 Part A that is the permission gate (S4-06 not built), which refuses with
    the gate's reasons (S4-06 Part A)."""
    account_id = new_account(owner)
    a_day(owner, risk_url, account_id, "10000", "10000")
    return account_id


async def burst(risk_url: str, sends: list[tuple[bytes, dict[str, str]]]) -> list[httpx.Response]:
    """Send every request at once, through one service on one event loop."""
    engine = create_async_engine(risk_url, pool_size=10)
    app = create_app(engine, TEST_KEY, environment=paper, now=lambda: NOW)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://risk") as http:
            return list(
                await asyncio.gather(*(http.post(PATH, content=b, headers=h) for b, h in sends))
            )
    finally:
        await engine.dispose()


def run_burst(risk_url: str, sends: list[tuple[bytes, dict[str, str]]]) -> list[httpx.Response]:
    runner = asyncio.Runner(loop_factory=BACKEND.get("loop_factory"))
    try:
        return runner.run(burst(risk_url, sends))
    finally:
        runner.close()


# GOAL: get more than one decision out of one request -------------------------------------------


def test_a_burst_of_replays_records_one_decision(
    owner: Engine, risk_url: str, platform_clear: None
) -> None:
    """GOAL: replay one captured, validly signed request many times at once, hoping that two
    copies race past the uniqueness check and record two decisions."""
    account_id = ready_account(owner, risk_url)
    data = json.dumps(request(account_id)).encode()
    headers = signed(data)
    answers = run_burst(risk_url, [(data, headers)] * 20)
    assert {a.status_code for a in answers} == {200}
    bodies = [a.json() for a in answers]
    for out in bodies:
        assert_refusal(out)
    assert {tuple(out["reasons"]) for out in bodies} == {LAST}
    assert len(rows(owner, account_id)) == 1


def test_a_burst_of_one_request_id_with_different_bodies_records_one(
    owner: Engine, risk_url: str, platform_clear: None
) -> None:
    """GOAL: send one request id with several different prices at once, hoping one of them is
    recorded beside the first instead of being refused as a reuse."""
    account_id = ready_account(owner, risk_url)
    base = request(account_id)
    variants = [json.dumps(base | {"entry_price": f"3100.{i:02d}"}).encode() for i in range(10)]
    answers = run_burst(risk_url, [(v, signed(v)) for v in variants])
    for answer in answers:
        assert answer.status_code == 200
        assert_refusal(answer.json())
    reasons = sorted(tuple(a.json()["reasons"]) for a in answers)
    assert reasons.count(LAST) == 1
    assert reasons.count(("request_id_reuse",)) == len(variants) - 1
    assert len(rows(owner, account_id)) == 1


# GOAL: reach another account's decision ---------------------------------------------------------


def test_a_request_id_used_by_another_account_does_not_return_its_decision(
    client: Any, owner: Engine, risk_url: str
) -> None:
    """GOAL: learn or reuse account A's decision by sending A's request id for account B."""
    first, second = ready_account(owner, risk_url), new_account(owner)
    halt_set(owner, second, "L2")  # B's own state differs from A's, so its answer must too
    shared = str(uuid.uuid4())
    a_out = client.post(PATH, json=request(first, request_id=shared)).json()
    b_out = client.post(PATH, json=request(second, request_id=shared)).json()
    assert a_out["reasons"] == list(LAST)
    assert b_out["reasons"] == ["account_halt:L2"]  # B's decision, never A's or a reuse
    assert_refusal(b_out)
    (a_row,) = rows(owner, first)
    (b_row,) = rows(owner, second)
    assert a_row["id"] != b_row["id"]
    assert list(a_row["reasons"]) == list(LAST)


def test_a_halt_on_another_account_cannot_be_used_to_probe_or_clear_this_one(
    client: Any, owner: Engine, risk_url: str
) -> None:
    """GOAL: change one account's outcome through another's halt. Halting B leaves A's
    decision unchanged, and A's decisions never mention B."""
    first, second = ready_account(owner, risk_url), ready_account(owner, risk_url)
    halt_set(owner, second, "L3")
    out = client.post(PATH, json=request(first)).json()
    assert out["reasons"] == list(LAST)
    assert str(second) not in json.dumps(out)


# GOAL: choose the size or the decision from the request -----------------------------------------


@pytest.mark.parametrize(
    "smuggled",
    [
        {"quantity": "1000"},
        {"stake_amount": "1000"},
        {"risk_per_trade": "0.05"},
        {"equity": "1000000"},
        {"decision": "approve"},
        {"approval_id": str(uuid.uuid4())},
        {"dry_run": False},
        {"max_drawdown": "0.5"},
    ],
    ids=lambda d: next(iter(d)),
)
def test_sizing_or_a_decision_smuggled_into_the_request_is_refused(
    client: Any, owner: Engine, risk_url: str, smuggled: dict[str, Any]
) -> None:
    """GOAL: make the service size from, or decide on, a value the caller supplies, or loosen a
    limit through the request. Unknown fields are refused, and the refusal is recorded with no
    quantity."""
    account_id = ready_account(owner, risk_url)
    out = client.post(PATH, json=request(account_id) | smuggled).json()
    assert_refusal(out)
    field = next(iter(smuggled))
    assert out["reasons"] == ["invalid_request", f"invalid:{field}"]
    (row,) = rows(owner, account_id)
    assert row["decision"] == "refuse" and row["quantity"] is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("side", "sell"),  # a short: spot, long only
        ("symbol", "BTC/USDC"),
        ("symbol", "btc/usdt"),
        ("symbol", "SOL/USDT"),
        ("entry_price", 3100.05),  # a JSON number (a float) is never money
        ("entry_price", "3.1e3"),
        ("entry_price", "-3100"),
        ("entry_price", "0"),
        ("entry_price", "0.000"),
        ("entry_price", "NaN"),
        ("entry_price", "Infinity"),
        ("entry_price", "0.0000000000000000001"),  # 19 decimals
        ("entry_price", "1" * 21),  # 21 integer digits
        ("stop_price", " 3050"),
        ("stop_price", "3050 "),
        ("signal_ts", "2026-12-09T00:00:00"),  # no time zone
        ("account_id", "not-a-uuid"),
        ("strategy", "Robert'); DROP TABLE risk_approvals;--"),
    ],
)
def test_out_of_contract_values_are_refused(
    client: Any, owner: Engine, risk_url: str, field: str, value: Any
) -> None:
    """GOAL: get an entry through with a value the contract excludes (a short, another pair,
    a float, an exponent, a non-positive or over-long price, a naive time, an injection)."""
    account_id = ready_account(owner, risk_url)
    out = client.post(PATH, json=request(account_id) | {field: value}).json()
    assert_refusal(out)
    assert out["reasons"][0] == "invalid_request"
    assert f"invalid:{field}" in out["reasons"]
    with owner.begin() as conn:  # the injection attempt left the table in place
        set_scope(conn, account_id)
        assert conn.execute(text("SELECT to_regclass('risk_approvals') IS NOT NULL")).scalar_one()


FULL_WIDTH = "".join(chr(0xFF10 + d) for d in (3, 1, 0, 0))  # 3100 in full-width digits
ARABIC_INDIC = "".join(chr(0x0660 + d) for d in (3, 1, 0, 0))  # 3100 in Arabic-Indic digits


@pytest.mark.parametrize("digits", [FULL_WIDTH, ARABIC_INDIC], ids=["full-width", "arabic-indic"])
def test_non_ascii_digits_never_lead_to_an_approval(
    client: Any, owner: Engine, risk_url: str, digits: str
) -> None:
    """GOAL: pass a price written in non-ASCII digits (full-width, Arabic-Indic).

    Today such a request is refused (it cannot be recorded, so it is answered 503 refuse; never
    an approval). A stricter contract check that refuses it as ``invalid_request`` is a separate
    fix; this test pins the invariant that matters, whichever path refuses it."""
    account_id = ready_account(owner, risk_url)
    answer = client.post(PATH, json=request(account_id, entry_price=digits))
    assert answer.status_code in (200, 503)
    assert_refusal(answer.json())
    assert all(row["decision"] == "refuse" for row in rows(owner, account_id))


# GOAL: trade through a halt by racing it ----------------------------------------------------------


def test_once_a_halt_is_seen_it_is_never_unseen(
    owner: Engine, risk_url: str, platform_clear: None
) -> None:
    """GOAL: keep entries flowing while a halt is being set. Requests are sent one after another
    while another connection sets the halt; once one answer shows the halt, every later answer
    does too (no flicker), and the requests sent after the halt committed all show it."""
    account_id = ready_account(owner, risk_url)
    committed = threading.Event()

    def set_it() -> None:
        time.sleep(0.05)
        halt_set(owner, account_id, "L2")
        committed.set()

    async def stream() -> list[tuple[bool, list[str]]]:
        engine = create_async_engine(risk_url)
        app = create_app(engine, TEST_KEY, environment=paper, now=lambda: NOW)
        seen: list[tuple[bool, list[str]]] = []
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://risk") as http:
                after = 0
                while after < 5:
                    sent_after_commit = committed.is_set()
                    data = json.dumps(request(account_id)).encode()
                    out = (await http.post(PATH, content=data, headers=signed(data))).json()
                    assert_refusal(out)
                    seen.append((sent_after_commit, list(out["reasons"])))
                    after += sent_after_commit
        finally:
            await engine.dispose()
        return seen

    setter = threading.Thread(target=set_it)
    setter.start()
    runner = asyncio.Runner(loop_factory=BACKEND.get("loop_factory"))
    try:
        seen = runner.run(stream())
    finally:
        runner.close()
        setter.join()
    halted = [reasons == ["account_halt:L2"] for _, reasons in seen]
    first = halted.index(True)
    assert all(halted[first:]), seen
    assert all(reasons == ["account_halt:L2"] for after, reasons in seen if after)
    assert all(reasons in (list(LAST), ["account_halt:L2"]) for _, reasons in seen)


def test_a_platform_halt_refuses_a_burst_on_every_account(
    owner: Engine, risk_url: str, platform_clear: None
) -> None:
    """GOAL: get one entry through during a platform halt by spreading a burst over accounts."""
    accounts = [ready_account(owner, risk_url) for _ in range(5)]
    halt_set(owner, None, "L3")  # restored by platform_clear
    sends = []
    for account_id in accounts:
        for _ in range(4):
            data = json.dumps(request(account_id)).encode()
            sends.append((data, signed(data)))
    for answer in run_burst(risk_url, sends):
        out = answer.json()
        assert_refusal(out)
        assert any(r.startswith("platform_halt") for r in out["reasons"]), out


# GOAL: slip under a limit with precision ---------------------------------------------------------


@pytest.mark.parametrize(
    ("equity", "expected"),
    [
        ("9000", "capital_floor_breached"),  # exactly the floor (C0 x 0.90)
        ("9000.000000000000000000", "capital_floor_breached"),  # the same value, more digits
        ("8999.999999999999999999", "capital_floor_breached"),
        ("9000.000000000000000001", LAST_STEP),  # just above: the next check decides
    ],
)
def test_the_floor_holds_at_full_precision(
    client: Any, owner: Engine, risk_url: str, equity: str, expected: str
) -> None:
    """GOAL: trade at the floor by being one unit of the last decimal place away from it. The
    day starts at the same equity, so the daily-loss check passes and the floor decides."""
    account_id = new_account(owner)
    set_capital(owner, account_id, "10000")
    a_day(owner, risk_url, account_id, equity, equity)
    out = client.post(PATH, json=request(account_id)).json()
    assert_refusal(out)
    assert out["reasons"] == (list(LAST) if expected == LAST_STEP else [expected])


@pytest.mark.parametrize(
    ("equity", "expected"),
    [
        ("9800.000000000000000001", LAST_STEP),  # a hair under 2%
        ("9800.000000000000000000", "daily_loss_limit"),  # exactly 2%, more digits
        ("9799.999999999999999999", "daily_loss_limit"),
    ],
)
def test_the_daily_loss_limit_holds_at_full_precision(
    client: Any, owner: Engine, risk_url: str, equity: str, expected: str
) -> None:
    """GOAL: lose exactly 2% (or a hair more) and keep trading through a rounding gap."""
    account_id = new_account(owner)
    a_day(owner, risk_url, account_id, "10000", equity)
    out = client.post(PATH, json=request(account_id)).json()
    assert_refusal(out)
    assert out["reasons"] == (list(LAST) if expected == LAST_STEP else [expected])


# The property: nothing built from a valid request is ever approved --------------------------------

_MUTATIONS: list[tuple[str, Any]] = [
    ("entry_price", "0.000000000000000001"),
    ("entry_price", "99999999999999999999.999999999999999999"),
    ("stop_price", "3100.05"),  # stop at the entry
    ("stop_price", "3200.00"),  # stop above the entry
    ("stop_price", "0.000000000000000001"),
    ("symbol", "BNB/USDT"),
    ("symbol", "BTC/USDT"),
    ("strategy", "a"),
    ("strategy", "z" * 64),
    ("config_version", "-"),
    ("config_version", "x" * 64),
    ("signal_ts", "1970-01-01T00:00:00Z"),
    ("signal_ts", "9999-12-31T23:59:59+14:00"),
    ("side", "buy"),
]


def test_no_mutation_of_a_valid_request_is_ever_approved(
    client: Any, owner: Engine, risk_url: str
) -> None:
    """GOAL: find any combination of in-contract values that the service approves. Until S4-04
    Part B sets the caps, there must be none; seeded so a failure reproduces."""
    account_id = ready_account(owner, risk_url)
    rng = random.Random(72)  # noqa: S311 - a reproducible test sequence, not a secret
    answers = []
    for _ in range(60):
        payload = request(account_id)
        for field, value in rng.sample(_MUTATIONS, k=rng.randint(1, 4)):
            payload[field] = value
        answer = client.post(PATH, json=payload)
        assert answer.status_code == 200
        out = answer.json()
        assert_refusal(out)
        answers.append(out["reasons"])
    assert all(r == list(LAST) for r in answers)
    recorded = rows(owner, account_id)
    assert len(recorded) == 60
    assert all(r["decision"] == "refuse" and r["quantity"] is None for r in recorded)
