"""S4-02: the risk service against PostgreSQL, as ``risk_login`` (member of ``risk_app``).

Every request gets a recorded refusal; a repeated request returns its first decision; invalid
requests are recorded with only allow-listed fields; a database failure answers 503 refuse.
Needs ``DATABASE_URL`` (an owner connection; CI provides it); skips without it unless
``REQUIRE_DB=1``.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import sys
import uuid
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from db import roles
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY, paper, signing_client
from riskengine import app as risk_app
from riskengine import pipeline
from riskengine.app import create_app
from riskengine.auth import signed_headers
from riskengine.capital import read_capital
from riskengine.equity import Balance, Mark
from riskengine.gate import GateConfig, GateInputs
from riskengine.gate import evaluate as evaluate_gate
from riskengine.halt import Halt, read_halt, set_halt
from riskengine.snapshots import latest_equity, start_of_day_equity, take_snapshot
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

# S4-06 Part A: with every gate threshold unset and no input wired, the production gate refuses
# with each check's reason (riskengine.gate); the old single "permission_gate_not_implemented" is
# gone.
# S4-23: no configuration is approved for the accounts here, so the gate says that too.
GATE_REFUSES = evaluate_gate(GateConfig(), GateInputs(config_effective=False))
GATE = "<the production gate refusal>"


OWNER_URL = os.environ.get("DATABASE_URL")
if not OWNER_URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; risk service DB tests run in CI", allow_module_level=True)

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "db" / "alembic.ini"
BACKEND: dict[str, Any] = (
    {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
)
DEAD_URL = "postgresql+psycopg://nobody:placeholder@127.0.0.1:1/none"
# S4-05: the service decides at a frozen moment, noon UTC of the current day, so a test can
# take an on-time start-of-day snapshot (just after 00:00 UTC) and a fresh one at NOW.
TODAY = datetime.now(UTC).date()
NOW = datetime.combine(TODAY, time(12, 0), tzinfo=UTC)
SOD = datetime.combine(TODAY, time(0, 0, 30), tzinfo=UTC)


@pytest.fixture(scope="module")
def owner() -> Iterator[Engine]:
    assert OWNER_URL is not None
    command.upgrade(Config(str(ALEMBIC_INI)), "head")
    engine = create_engine(OWNER_URL)
    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def risk_url(owner: Engine) -> str:
    assert OWNER_URL is not None
    password = secrets.token_urlsafe(24)
    plain = OWNER_URL.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(plain) as conn, conn.cursor() as cur:
        roles.provision_login(cur, password, roles.LOGINS["provision-risk-login"])
    return (
        make_url(OWNER_URL)
        .set(username="risk_login", password=password)
        .render_as_string(hide_password=False)
    )


def new_account(owner: Engine, *, reconciled: bool = True) -> uuid.UUID:
    """A new account starts halted (0002); the table owner clears it so the pipeline is reached.
    S4-12: it also gets a clean start run (``reconciled``), or the service refuses every entry
    with ``reconciliation_pending`` before the check a test is about."""
    account_id = uuid.uuid4()
    with owner.begin() as conn:
        conn.execute(
            text("INSERT INTO accounts (id, display_name) VALUES (:a, 'risk probe')"),
            {"a": account_id},
        )
        set_scope(conn, account_id)
        conn.execute(
            text("UPDATE halt_state SET halted = FALSE, level = NULL WHERE account_id = :a"),
            {"a": account_id},
        )
        if reconciled:
            conn.execute(
                text(
                    "SELECT reconciliation_record(:a, 'start', 'testnet', 'clean', '[]',"
                    " CAST(:b AS jsonb), 0, now())"
                ),
                {"a": account_id, "b": '{"BTC": "0", "ETH": "0", "BNB": "0", "USDT": "0"}'},
            )
    return account_id


def set_scope(conn: Any, account_id: uuid.UUID | None) -> None:
    conn.execute(
        text(
            "SELECT set_config('app.account_id', :a, true),"
            " set_config('app.scope', 'platform', true)"
        ),
        {"a": "" if account_id is None else str(account_id)},
    )


@pytest.fixture
def account(owner: Engine) -> uuid.UUID:
    return new_account(owner)


@pytest.fixture
def platform_clear(owner: Engine) -> Iterator[None]:
    """The platform row starts halted; clear it for this test and restore it afterwards."""
    with owner.begin() as conn:
        set_scope(conn, None)
        before = conn.execute(
            text("SELECT halted, level, reason, set_by FROM halt_state WHERE account_id IS NULL")
        ).one()
        conn.execute(text("UPDATE halt_state SET halted = FALSE WHERE account_id IS NULL"))
    yield
    with owner.begin() as conn:
        set_scope(conn, None)
        conn.execute(
            text(
                "UPDATE halt_state SET halted = :h, level = :l, reason = :r, set_by = :s"
                " WHERE account_id IS NULL"
            ),
            {"h": before[0], "l": before[1], "r": before[2], "s": before[3]},
        )


@pytest.fixture
def client(risk_url: str, platform_clear: None) -> Iterator[TestClient]:
    app = create_app(
        create_async_engine(risk_url, poolclass=NullPool),
        TEST_KEY,
        environment=paper,
        now=lambda: NOW,
    )
    with signing_client(app, backend_options=BACKEND) as test_client:
        yield test_client


def service_at(risk_url: str, moment: datetime) -> Any:
    """A fresh service (as after a restart) whose clock reads ``moment``."""
    return signing_client(
        create_app(
            create_async_engine(risk_url, poolclass=NullPool),
            TEST_KEY,
            environment=paper,
            now=lambda: moment,
        ),
        backend_options=BACKEND,
    )


def rows(owner: Engine, account_id: uuid.UUID) -> list[dict[str, Any]]:
    with owner.begin() as conn:
        conn.execute(text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)})
        result = conn.execute(
            text(
                "SELECT id, request_id, decision, reasons, symbol, side, entry_price, quantity"
                " FROM risk_approvals WHERE account_id = :a ORDER BY decided_at"
            ),
            {"a": account_id},
        )
        return [dict(r._mapping) for r in result]


def request(account_id: uuid.UUID, **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "request_id": str(uuid.uuid4()),
        "account_id": str(account_id),
        "strategy": "ema_rsi_trend",
        "config_version": "v1.0.0",
        "symbol": "ETH/USDT",
        "side": "buy",
        "entry_price": "3100.05",
        "stop_price": "3050.00",
        "signal_ts": "2026-12-09T00:00:00+00:00",
    }
    fields.update(overrides)
    return fields


def test_a_valid_request_gets_a_recorded_refusal(
    client: TestClient, owner: Engine, account: uuid.UUID
) -> None:
    payload = request(account)
    response = client.post("/v1/approvals", json=payload)
    assert response.status_code == 200
    out = response.json()
    # S4-05: with no start-of-day snapshot, entries are refused before the capital check.
    assert (out["decision"], out["reasons"]) == ("refuse", ["start_of_day_unknown"])
    assert out["quantity"] is None and out["client_order_id"] is None
    (row,) = rows(owner, account)
    assert out["approval_id"] is None  # TD-19: a refusal never carries an approval id
    assert str(row["request_id"]) == payload["request_id"]
    assert (row["decision"], row["symbol"], str(row["entry_price"])) == (
        "refuse",
        "ETH/USDT",
        "3100.05",
    )


def test_a_repeated_request_returns_its_first_decision(
    client: TestClient, owner: Engine, account: uuid.UUID
) -> None:
    payload = request(account)
    first = client.post("/v1/approvals", json=payload).json()
    second = client.post("/v1/approvals", json=payload).json()
    assert second == first  # the first decision again (a refusal: no approval id, TD-19)
    assert len(rows(owner, account)) == 1


INVALID_CASES = [
    ({"side": "sell"}, "invalid:side", "sell"),
    ({"entry_price": 3100.05}, "invalid:entry_price", "buy"),
    ({"symbol": "DOGE/USDT"}, "invalid:symbol", "buy"),
]


@pytest.mark.parametrize("case", INVALID_CASES, ids=["sell", "float", "symbol"])
def test_an_invalid_request_is_a_recorded_refusal(
    client: TestClient,
    owner: Engine,
    account: uuid.UUID,
    case: tuple[dict[str, Any], str, str],
) -> None:
    override, reason, side = case
    out = client.post("/v1/approvals", json=request(account, **override)).json()
    assert out["decision"] == "refuse" and reason in out["reasons"]
    (row,) = rows(owner, account)
    assert row["decision"] == "refuse" and reason in row["reasons"]
    assert row["side"] == side
    assert row["entry_price"] is None  # only allow-listed fields of an invalid request are kept


def test_a_pipeline_exception_is_a_recorded_refusal(
    client: TestClient, owner: Engine, account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_: object) -> pipeline.Decision:
        raise RuntimeError("bug")

    monkeypatch.setattr(pipeline, "decide", boom)
    out = client.post("/v1/approvals", json=request(account)).json()
    assert (out["decision"], out["reasons"]) == ("refuse", ["pipeline_error"])
    assert rows(owner, account)[0]["reasons"] == ["pipeline_error"]


async def _active(*_: object) -> bool:
    """TD-38 K-4: stands in for the account status read, to reach the checks after it."""
    return True


def test_a_database_failure_is_503_refuse(account: uuid.UUID) -> None:
    app = create_app(create_async_engine(DEAD_URL), TEST_KEY, environment=paper)
    with signing_client(app, backend_options=BACKEND) as dead:
        response = dead.post("/v1/approvals", json=request(account))
        assert dead.get("/ready").status_code == 503
    assert response.status_code == 503
    assert response.json()["decision"] == "refuse"
    # TD-38 K-4: the account status is the first read, so its failure is the reason given.
    assert response.json()["reasons"] == ["internal_error"]


def test_a_database_failure_after_the_status_read_is_503_not_recorded(
    account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(risk_app, "_account_active", _active)
    app = create_app(create_async_engine(DEAD_URL), TEST_KEY)
    with signing_client(app, backend_options=BACKEND) as dead:
        response = dead.post("/v1/approvals", json=request(account))
    assert response.status_code == 503
    assert response.json()["decision"] == "refuse"
    assert "decision_not_recorded" in response.json()["reasons"]


def test_ready_with_the_database(client: TestClient) -> None:
    assert client.get("/ready").json() == {"status": "ok"}


def test_an_unknown_account_is_refused_before_a_decision(client: TestClient) -> None:
    """TD-38 K-4: an account that does not exist is not active (0022), in single-key mode too."""
    out = client.post("/v1/approvals", json=request(uuid.uuid4()))
    assert out.status_code == 403
    assert (out.json()["decision"], out.json()["reasons"]) == ("refuse", ["account_disabled"])


def test_an_unknown_account_cannot_be_recorded_and_is_refused(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(risk_app, "_account_active", _active)
    out = client.post("/v1/approvals", json=request(uuid.uuid4()))  # no such account (FK)
    assert out.status_code == 503
    assert out.json()["decision"] == "refuse"
    assert out.json()["reasons"][0] == "halt_unknown"  # no halt row: never read as "not halted"


# S4-07a: the persistent halt ----------------------------------------------------------------------


def halt_set(owner: Engine, account_id: uuid.UUID | None, level: str) -> None:
    with owner.begin() as conn:
        set_scope(conn, account_id)
        conn.execute(
            text(
                "UPDATE halt_state SET halted = TRUE, level = :l, reason = 'test', set_by = 'test'"
                " WHERE account_id IS NOT DISTINCT FROM CAST(:a AS uuid)"
            ),
            {"a": account_id, "l": level},
        )


def halt_of(owner: Engine, account_id: uuid.UUID) -> tuple[Any, ...]:
    with owner.begin() as conn:
        set_scope(conn, account_id)
        return tuple(
            conn.execute(
                text("SELECT halted, level, set_by FROM halt_state WHERE account_id = :a"),
                {"a": account_id},
            ).one()
        )


def test_s4_12_an_unreconciled_account_is_refused_and_another_is_not(
    client: TestClient, owner: Engine
) -> None:
    unreconciled, reconciled = new_account(owner, reconciled=False), new_account(owner)
    refused = client.post("/v1/approvals", json=request(unreconciled)).json()
    assert refused["reasons"] == ["reconciliation_pending"]
    other = client.post("/v1/approvals", json=request(reconciled)).json()
    assert "reconciliation_pending" not in other["reasons"]  # per account only
    assert other["reasons"] == ["start_of_day_unknown"]  # the next check (S4-05) answers


def test_s4_12_a_reconciliation_that_cannot_be_read_refuses(
    client: TestClient, account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object) -> object:
        raise RuntimeError("database down")

    monkeypatch.setattr(risk_app, "read_reconciliation", broken)
    answer = client.post("/v1/approvals", json=request(account)).json()
    assert answer["reasons"] == ["reconciliation_unknown"]


def test_a_halted_account_is_refused_and_the_refusal_recorded(
    client: TestClient, owner: Engine, account: uuid.UUID
) -> None:
    halt_set(owner, account, "L2")
    out = client.post("/v1/approvals", json=request(account)).json()
    assert (out["decision"], out["reasons"]) == ("refuse", ["account_halt:L2"])
    assert rows(owner, account)[0]["reasons"] == ["account_halt:L2"]


def test_the_platform_halt_refuses_every_account(client: TestClient, owner: Engine) -> None:
    first, second = new_account(owner), new_account(owner)
    halt_set(owner, None, "L2")  # restored by the platform_clear fixture
    for account_id in (first, second):
        out = client.post("/v1/approvals", json=request(account_id)).json()
        assert (out["decision"], out["reasons"]) == ("refuse", ["platform_halt:L2"])


def test_a_halt_on_one_account_does_not_touch_another(
    client: TestClient, owner: Engine, account: uuid.UUID
) -> None:
    other = new_account(owner)
    halt_set(owner, account, "L1")
    assert client.post("/v1/approvals", json=request(other)).json()["reasons"] == [
        "start_of_day_unknown"  # past the halt check, which is what this test proves
    ]


def test_an_unreadable_halt_is_a_refusal(
    client: TestClient, owner: Engine, account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object) -> object:
        raise RuntimeError("database gone")

    monkeypatch.setattr(risk_app, "read_halt", broken)
    out = client.post("/v1/approvals", json=request(account)).json()
    assert (out["decision"], out["reasons"]) == ("refuse", ["halt_unknown"])


def test_the_risk_service_sets_a_halt_it_cannot_clear(risk_url: str, owner: Engine) -> None:
    """As risk_login: set_halt raises L1 then L2, never lowers; a direct UPDATE is refused (R1)."""
    account_id = new_account(owner)
    engine = create_async_engine(risk_url)

    async def scenario() -> tuple[str, str, str, Halt | None, Exception | None]:
        async with engine.begin() as conn:
            first = await set_halt(conn, account_id, "L1", "daily loss limit")
        async with engine.begin() as conn:
            second = await set_halt(conn, account_id, "L2", "drawdown")
        async with engine.begin() as conn:
            third = await set_halt(conn, account_id, "L1", "lower")
        async with engine.begin() as conn:
            seen = await read_halt(conn, account_id)
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
                )
                await conn.execute(
                    text("UPDATE halt_state SET halted = FALSE WHERE account_id = :a"),
                    {"a": account_id},
                )
        except Exception as exc:
            refused: Exception | None = exc
        else:
            refused = None
        await engine.dispose()
        return first, second, third, seen, refused

    runner = asyncio.Runner(loop_factory=BACKEND.get("loop_factory"))
    try:
        first, second, third, seen, refused = runner.run(scenario())
    finally:
        runner.close()
    assert (first, second, third) == ("set", "set", "unchanged")
    assert seen is not None and (seen.account_halted, seen.account_level) == (True, "L2")
    assert refused is not None and "permission denied" in str(refused)  # R1: no direct UPDATE
    assert halt_of(owner, account_id) == (True, "L2", "risk service")


# TD-17: caller authentication ------------------------------------------------------------------


def test_an_unsigned_request_records_nothing(
    risk_url: str, owner: Engine, account: uuid.UUID
) -> None:
    app = create_app(create_async_engine(risk_url, poolclass=NullPool), TEST_KEY, environment=paper)
    with TestClient(app, backend_options=BACKEND) as unsigned:
        response = unsigned.post("/v1/approvals", json=request(account))
    assert response.status_code == 401
    assert response.json()["reasons"] == ["unauthenticated"]
    assert rows(owner, account) == []


def test_a_replayed_signed_request_returns_the_first_decision(
    risk_url: str, owner: Engine, account: uuid.UUID
) -> None:
    """The same signed bytes sent twice inside the window: one row, the same approval id."""
    app = create_app(create_async_engine(risk_url, poolclass=NullPool), TEST_KEY, environment=paper)
    data = json.dumps(request(account)).encode()
    headers = {"Content-Type": "application/json"} | signed_headers(
        TEST_KEY, "POST", "/v1/approvals", data
    )
    with TestClient(app, backend_options=BACKEND) as replayer:
        first = replayer.post("/v1/approvals", content=data, headers=headers).json()
        second = replayer.post("/v1/approvals", content=data, headers=headers).json()
    assert second == first
    assert len(rows(owner, account)) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"entry_price": "3100.06"},
        {"stop_price": "3049.99"},
        {"symbol": "BTC/USDT"},
        {"strategy": "other_strategy"},
        {"config_version": "v2"},
        {"signal_ts": "2026-12-09T00:00:01+00:00"},
    ],
)
def test_a_reused_request_id_with_another_body_is_refused(
    client: TestClient, owner: Engine, account: uuid.UUID, change: dict[str, str]
) -> None:
    payload = request(account)
    first = client.post("/v1/approvals", json=payload).json()
    reused = client.post("/v1/approvals", json={**payload, **change}).json()
    assert (reused["decision"], reused["reasons"]) == ("refuse", ["request_id_reuse"])
    assert reused["quantity"] is None and reused["client_order_id"] is None
    assert reused["approval_id"] is None and reused["risk_amount"] is None  # TD-19
    (row,) = rows(owner, account)  # recorded once: the first request only
    assert str(row["request_id"]) == payload["request_id"] and row["decision"] == first["decision"]


def test_the_same_body_in_another_notation_is_not_a_reuse(
    client: TestClient, owner: Engine, account: uuid.UUID
) -> None:
    """Equal values are the same request: 3100.050 is 3100.05, and +00:00 is Z."""
    payload = request(account)
    first = client.post("/v1/approvals", json=payload).json()
    again = client.post(
        "/v1/approvals",
        json={**payload, "entry_price": "3100.050", "signal_ts": "2026-12-09T00:00:00Z"},
    ).json()
    assert again == first  # the same decision, not a request_id_reuse
    assert len(rows(owner, account)) == 1


# S4-03: equity snapshots, the capital floor and the pipeline ------------------------------------

D = Decimal
USDT_ONLY = [Balance("USDT", D("1000.50"), D("0"))]


def run[T](risk_url: str, body: Callable[[AsyncConnection], Awaitable[T]]) -> T:
    """Run ``body`` in one risk_login transaction (committed) on the right event loop."""
    engine = create_async_engine(risk_url)

    async def scenario() -> T:
        try:
            async with engine.begin() as conn:
                return await body(conn)
        finally:
            await engine.dispose()

    runner = asyncio.Runner(loop_factory=BACKEND.get("loop_factory"))
    try:
        return runner.run(scenario())
    finally:
        runner.close()


def a_user(owner: Engine) -> str:
    """A stand-in for ``set_by``: an erased user (no email to open), so the API suites that list
    every user (``/platform/users``) and share this database never meet an unreadable email."""
    with owner.begin() as conn:
        return str(
            conn.execute(
                text(
                    "INSERT INTO users (password_hash, erased_at)"
                    " VALUES ('not-a-real-hash', now()) RETURNING id"
                )
            ).scalar_one()
        )


def set_capital(owner: Engine, account_id: uuid.UUID, c0: str, **extra: Any) -> None:
    """As the table owner (the API path is the platform owner's ``capital_set_starting``)."""
    with owner.begin() as conn:
        set_scope(conn, account_id)
        conn.execute(
            text(
                "INSERT INTO capital_floor_state (account_id, starting_capital, label, floor,"
                " high_water_equity, ratchet_enabled, ratchet_fraction, set_by)"
                " VALUES (:a, :c, 'testnet', :c * 0.90, :c, :on, :f, :u)"
            ),
            {
                "a": account_id,
                "c": D(c0),
                "on": extra.get("ratchet", False),
                "f": extra.get("fraction"),
                "u": a_user(owner),
            },
        )


def snapshot(risk_url: str, account_id: uuid.UUID, now: datetime, **kw: Any) -> Any:
    balances = kw.get("balances", USDT_ONLY)
    marks = kw.get("marks", {})
    return run(
        risk_url,
        lambda conn: take_snapshot(conn, account_id, balances, marks, now, source="testnet"),
    )


def owner_rows(owner: Engine, account_id: uuid.UUID, sql: str) -> list[tuple[Any, ...]]:
    with owner.begin() as conn:
        set_scope(conn, account_id)
        return [tuple(r) for r in conn.execute(text(sql), {"a": account_id})]


# The pipeline -------------------------------------------------------------------------------------


def test_with_c0_and_fresh_equity_the_service_still_refuses_until_s4_04(
    client: TestClient, owner: Engine, risk_url: str, account: uuid.UUID
) -> None:
    set_capital(owner, account, "1000")
    snapshot(risk_url, account, SOD)
    snapshot(risk_url, account, NOW)
    out = client.post("/v1/approvals", json=request(account)).json()
    assert (out["decision"], out["reasons"]) == ("refuse", list(GATE_REFUSES))


def test_stale_equity_is_unknown_and_refuses(
    client: TestClient, owner: Engine, risk_url: str, account: uuid.UUID
) -> None:
    set_capital(owner, account, "1000")
    snapshot(risk_url, account, SOD)
    snapshot(risk_url, account, NOW - timedelta(minutes=5))
    out = client.post("/v1/approvals", json=request(account)).json()
    # S4-05: unknown equity counts as a daily-loss breach (it pauses the day).
    assert out["reasons"] == ["daily_loss_limit"]


def test_no_snapshot_at_all_is_unknown_equity(
    client: TestClient, owner: Engine, account: uuid.UUID
) -> None:
    set_capital(owner, account, "1000")
    assert client.post("/v1/approvals", json=request(account)).json()["reasons"] == [
        "start_of_day_unknown"  # S4-05: no snapshot means no start of day either
    ]


def test_equity_at_or_below_the_floor_refuses(
    client: TestClient, owner: Engine, risk_url: str, account: uuid.UUID
) -> None:
    set_capital(owner, account, "1111.67")  # floor 1000.503 > 1000.50
    snapshot(risk_url, account, SOD)
    snapshot(risk_url, account, NOW)
    out = client.post("/v1/approvals", json=request(account)).json()
    assert out["reasons"] == ["capital_floor_breached"]


def test_unreadable_capital_refuses(
    client: TestClient, risk_url: str, account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object) -> object:
        raise RuntimeError("database gone")

    monkeypatch.setattr(risk_app, "read_capital", broken)
    snapshot(risk_url, account, SOD)
    assert client.post("/v1/approvals", json=request(account)).json()["reasons"] == [
        "capital_unknown"
    ]


# Snapshots (A44: the day turns at 00:00 UTC) ---------------------------------------------------


def test_start_of_day_is_the_first_snapshot_at_or_after_midnight_utc(
    owner: Engine, risk_url: str
) -> None:
    account_id = new_account(owner)
    set_capital(owner, account_id, "1000")
    last_moment = datetime(2026, 12, 10, 23, 59, 59, 999999, tzinfo=UTC)
    midnight = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)
    before = snapshot(risk_url, account_id, last_moment, balances=[Balance("USDT", D("1"), D(0))])
    at = snapshot(risk_url, account_id, midnight, balances=[Balance("USDT", D("2"), D(0))])
    later = snapshot(
        risk_url,
        account_id,
        midnight + timedelta(seconds=1),
        balances=[Balance("USDT", D("3"), D(0))],
    )
    assert (before.trading_day, before.start_of_day) == (date(2026, 12, 10), True)
    assert (at.trading_day, at.start_of_day) == (date(2026, 12, 11), True)
    assert (later.trading_day, later.start_of_day) == (date(2026, 12, 11), False)
    day1 = run(risk_url, lambda c: start_of_day_equity(c, account_id, date(2026, 12, 10)))
    day2 = run(risk_url, lambda c: start_of_day_equity(c, account_id, date(2026, 12, 11)))
    assert (day1, day2) == (D("1"), D("2"))
    stored = owner_rows(
        owner,
        account_id,
        "SELECT kind, equity, trading_day FROM equity_snapshots WHERE account_id = :a"
        " ORDER BY taken_at, kind",
    )
    assert [r[0] for r in stored].count("periodic") == 3 and len(stored) == 5


def test_unknown_equity_records_nothing(owner: Engine, risk_url: str) -> None:
    account_id = new_account(owner)
    held = [Balance("BTC", D("1"), D("0"))]
    assert snapshot(risk_url, account_id, datetime.now(UTC), balances=held) is None
    stale = {"BTC/USDT": Mark("BTC/USDT", D("50000"), datetime.now(UTC) - timedelta(minutes=1))}
    assert snapshot(risk_url, account_id, datetime.now(UTC), balances=held, marks=stale) is None
    assert (
        owner_rows(owner, account_id, "SELECT 1 FROM equity_snapshots WHERE account_id = :a") == []
    )


def test_latest_equity_takes_the_newest_fresh_periodic_row(owner: Engine, risk_url: str) -> None:
    account_id = new_account(owner)
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    snapshot(
        risk_url, account_id, now - timedelta(seconds=60), balances=[Balance("USDT", D("5"), D(0))]
    )
    snapshot(
        risk_url, account_id, now - timedelta(seconds=30), balances=[Balance("USDT", D("6"), D(0))]
    )
    assert run(risk_url, lambda c: latest_equity(c, account_id, now)) == D("6")
    later = now + timedelta(seconds=121)  # both older than 90 s
    assert run(risk_url, lambda c: latest_equity(c, account_id, later)) is None
    earlier = now - timedelta(seconds=45)  # the 30 s one is in the future then
    assert run(risk_url, lambda c: latest_equity(c, account_id, earlier)) == D("5")


# The floor (A4, A45) ------------------------------------------------------------------------------


def test_observations_raise_high_water_and_the_ratcheted_floor_only(
    owner: Engine, risk_url: str
) -> None:
    account_id = new_account(owner)
    set_capital(owner, account_id, "1000", ratchet=True, fraction=D("0.05"))
    now = datetime.now(UTC)
    snapshot(risk_url, account_id, now, balances=[Balance("USDT", D("2000"), D(0))])
    snapshot(
        risk_url, account_id, now + timedelta(seconds=1), balances=[Balance("USDT", D("10"), D(0))]
    )
    state = run(risk_url, lambda c: read_capital(c, account_id))
    assert state is not None
    assert (state.high_water_equity, state.floor) == (D("2000"), D("1900.00"))
    events = owner_rows(
        owner,
        account_id,
        "SELECT details->>'floor' FROM risk_events WHERE account_id = :a"
        " AND event_type = 'floor_raised'",
    )
    assert events == [("1900.00",)]


def test_without_the_ratchet_the_floor_stays_at_c0_x_090(owner: Engine, risk_url: str) -> None:
    account_id = new_account(owner)
    set_capital(owner, account_id, "1000")
    snapshot(risk_url, account_id, datetime.now(UTC), balances=[Balance("USDT", D("5000"), D(0))])
    state = run(risk_url, lambda c: read_capital(c, account_id))
    assert state is not None and (state.high_water_equity, state.floor) == (D("5000"), D("900.00"))


def test_the_risk_service_cannot_write_the_floor_or_another_accounts_rows(
    owner: Engine, risk_url: str
) -> None:
    mine, theirs = new_account(owner), new_account(owner)
    set_capital(owner, mine, "1000")

    async def attempts(conn: AsyncConnection) -> list[str]:
        outcomes = []
        await conn.execute(text("SELECT set_config('app.account_id', :a, true)"), {"a": str(mine)})
        for sql, params in (
            ("UPDATE capital_floor_state SET floor = 1 WHERE account_id = :a", {"a": mine}),
            ("DELETE FROM capital_floor_state WHERE account_id = :a", {"a": mine}),
            (
                "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day,"
                " source) VALUES (:a, 'periodic', 1, now(), (now() AT TIME ZONE 'UTC')::date,"
                " 'testnet')",
                {"a": theirs},
            ),
            ("SELECT capital_observe(:a, 5)", {"a": theirs}),
        ):
            try:
                async with conn.begin_nested():
                    await conn.execute(text(sql), params)
            except Exception as exc:
                outcomes.append(str(exc).split("\n")[0])
            else:
                outcomes.append("allowed")
        return outcomes

    outcomes = run(risk_url, attempts)
    assert "permission denied" in outcomes[0] and "permission denied" in outcomes[1]
    assert "row-level security" in outcomes[2]
    assert "session account only" in outcomes[3]


# S4-05: the daily loss limit and the L1 pause ----------------------------------------------------


def usdt(amount: str) -> list[Balance]:
    return [Balance("USDT", Decimal(amount), Decimal("0"))]


def a_day(  # noqa: PLR0913 - the account, its two balances and the two moments
    owner: Engine,
    risk_url: str,
    account_id: uuid.UUID,
    start: str,
    now_equity: str,
    *,
    start_at: datetime = SOD,
    now: datetime = NOW,
) -> None:
    """C0 at the start of day; an on-time start-of-day snapshot; a fresh one at ``now``."""
    with owner.begin() as conn:
        set_scope(conn, account_id)
        found = conn.execute(
            text("SELECT 1 FROM capital_floor_state WHERE account_id = :a"), {"a": account_id}
        ).first()
    if found is None:
        set_capital(owner, account_id, start)
    snapshot(risk_url, account_id, start_at, balances=usdt(start))
    snapshot(risk_url, account_id, now, balances=usdt(now_equity))


def pauses(owner: Engine, account_id: uuid.UUID) -> list[tuple[Any, ...]]:
    return owner_rows(
        owner,
        account_id,
        "SELECT CAST(trading_day AS text), reason, daily_loss::text, expired_at IS NOT NULL"
        " FROM daily_loss_pauses WHERE account_id = :a ORDER BY trading_day",
    )


def reasons(client: TestClient, account_id: uuid.UUID) -> list[str]:
    out = client.post("/v1/approvals", json=request(account_id)).json()
    assert out["decision"] == "refuse" and out["quantity"] is None
    return list(out["reasons"])


@pytest.mark.parametrize(
    ("equity", "expected"),
    [
        ("9801", GATE),  # 1.99%: just under
        ("9800", "daily_loss_limit"),  # 2.00%: at the limit
        ("9799.99", "daily_loss_limit"),  # just over
    ],
)
def test_the_daily_loss_boundary_through_the_service(  # noqa: PLR0913, PLR0917 - fixtures and the case
    client: TestClient,
    owner: Engine,
    risk_url: str,
    account: uuid.UUID,
    equity: str,
    expected: str,
) -> None:
    a_day(owner, risk_url, account, "10000", equity)
    assert reasons(client, account) == (list(GATE_REFUSES) if expected == GATE else [expected])
    paused = pauses(owner, account)
    if expected == "daily_loss_limit":
        loss = str((Decimal("10000") - Decimal(equity)) / Decimal("10000"))
        assert paused == [(TODAY.isoformat(), "daily_loss_limit", loss, False)]
    else:
        assert paused == []


def test_the_pause_holds_after_a_recovery_and_a_restart(
    client: TestClient, owner: Engine, risk_url: str, account: uuid.UUID
) -> None:
    a_day(owner, risk_url, account, "10000", "9700")
    assert reasons(client, account) == ["daily_loss_limit"]
    later = NOW + timedelta(hours=6)
    snapshot(risk_url, account, later, balances=usdt("10500"))  # recovered above the start
    with service_at(risk_url, later) as restarted:
        assert reasons(restarted, account) == ["daily_loss_limit"]
    events = owner_rows(
        owner,
        account,
        "SELECT severity FROM risk_events WHERE account_id = :a"
        " AND event_type = 'daily_loss_pause'",
    )
    assert events == [("critical",)]  # one pause, written once
    audit = owner_rows(
        owner,
        account,
        "SELECT action FROM audit_log WHERE account_id = :a AND action LIKE 'risk.daily_loss.%'",
    )
    assert audit == [("risk.daily_loss.paused",)]


def test_the_pause_ends_at_the_next_midnight_utc_and_the_end_is_recorded(
    owner: Engine, risk_url: str, account: uuid.UUID, platform_clear: None
) -> None:
    """Paused yesterday (by the database clock too); today decides again, and the service
    records that yesterday's pause ended (risk event and audit row)."""
    yesterday = TODAY - timedelta(days=1)
    y_sod = datetime.combine(yesterday, time(0, 0, 10), tzinfo=UTC)
    y_now = datetime.combine(yesterday, time(23, 59, 59, 999999), tzinfo=UTC)
    a_day(owner, risk_url, account, "10000", "9000", start_at=y_sod, now=y_now)
    with service_at(risk_url, y_now) as before_midnight:
        assert reasons(before_midnight, account) == ["daily_loss_limit"]
    a_day(owner, risk_url, account, "9500", "9500")  # above the floor (9000)
    with service_at(risk_url, NOW) as after_midnight:
        assert reasons(after_midnight, account) == list(GATE_REFUSES)
    assert pauses(owner, account) == [(yesterday.isoformat(), "daily_loss_limit", "0.1", True)]
    cleared = owner_rows(
        owner,
        account,
        "SELECT a.action FROM audit_log a WHERE a.account_id = :a"
        " AND a.action = 'risk.daily_loss.cleared'",
    )
    assert cleared == [("risk.daily_loss.cleared",)]


def test_unknown_equity_pauses_the_day(
    client: TestClient, owner: Engine, risk_url: str, account: uuid.UUID
) -> None:
    set_capital(owner, account, "10000")
    snapshot(risk_url, account, SOD, balances=usdt("10000"))  # no fresh snapshot at NOW
    assert reasons(client, account) == ["daily_loss_limit"]
    assert pauses(owner, account) == [(TODAY.isoformat(), "equity_unknown", None, False)]


def test_the_service_down_over_midnight_refuses_until_the_next_valid_start(
    owner: Engine, risk_url: str, account: uuid.UUID, platform_clear: None
) -> None:
    """The first observation of the day comes at 00:10 UTC: too late to be the start of day. Every
    entry is refused all day, with no pause; the next day's on-time snapshot restores them."""
    yesterday = TODAY - timedelta(days=1)
    late = datetime.combine(yesterday, time(0, 10), tzinfo=UTC)
    evening = datetime.combine(yesterday, time(18, 0), tzinfo=UTC)
    a_day(owner, risk_url, account, "10000", "10000", start_at=late, now=evening)
    with service_at(risk_url, evening) as down_at_midnight:
        assert reasons(down_at_midnight, account) == ["start_of_day_unknown"]
    lateness = owner_rows(
        owner,
        account,
        "SELECT CAST(lateness AS text) FROM equity_snapshots WHERE account_id = :a"
        " AND kind = 'start_of_day'",
    )
    assert lateness == [("00:10:00",)]
    a_day(owner, risk_url, account, "10000", "10000")
    with service_at(risk_url, NOW) as next_day:
        assert reasons(next_day, account) == list(GATE_REFUSES)
    assert pauses(owner, account) == []


@pytest.mark.parametrize(
    ("start_at", "expected"),
    [
        (time(0, 5, 0), GATE),  # exactly at the tolerance
        (time(0, 5, 1), "start_of_day_unknown"),  # one second past it
    ],
)
def test_the_start_of_day_tolerance_through_the_service(  # noqa: PLR0913, PLR0917 - fixtures and the case
    client: TestClient,
    owner: Engine,
    risk_url: str,
    account: uuid.UUID,
    start_at: time,
    expected: str,
) -> None:
    moment = datetime.combine(TODAY, start_at, tzinfo=UTC)
    a_day(owner, risk_url, account, "10000", "10000", start_at=moment)
    assert reasons(client, account) == (list(GATE_REFUSES) if expected == GATE else [expected])


def test_a_daily_loss_pause_never_touches_the_persistent_halt(
    client: TestClient, owner: Engine, risk_url: str, account: uuid.UUID
) -> None:
    before = halt_of(owner, account)
    a_day(owner, risk_url, account, "10000", "9000")
    assert reasons(client, account) == ["daily_loss_limit"]
    assert halt_of(owner, account) == before


def test_the_halt_still_comes_before_the_daily_loss(
    client: TestClient, owner: Engine, risk_url: str, account: uuid.UUID
) -> None:
    a_day(owner, risk_url, account, "10000", "9000")
    halt_set(owner, account, "L2")
    assert reasons(client, account) == ["account_halt:L2"]
    assert pauses(owner, account) == []  # refused by the halt; the daily check never ran


def test_a_pause_that_cannot_be_recorded_still_refuses(
    client: TestClient,
    owner: Engine,
    risk_url: str,
    account: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken(*_: object) -> str:
        raise RuntimeError("database gone")

    monkeypatch.setattr(risk_app, "pause", broken)
    a_day(owner, risk_url, account, "10000", "9000")
    assert reasons(client, account) == ["daily_loss_limit"]  # refused all the same
    assert pauses(owner, account) == []  # not recorded; the next decision computes it again


def test_s4_06_a_gate_refusal_is_recorded_in_risk_events_with_every_reason(
    client: TestClient, owner: Engine, risk_url: str, account: uuid.UUID
) -> None:
    """S4-06 Part A: with the day and capital passing, the gate refuses with each check's reason,
    and the service writes one info event with the strategy, the pair and every reason."""
    set_capital(owner, account, "10000")
    a_day(owner, risk_url, account, "10000", "10000")
    assert reasons(client, account) == list(GATE_REFUSES)
    with owner.begin() as conn:
        set_scope(conn, account)
        rows = conn.execute(
            text(
                "SELECT severity, details FROM risk_events WHERE account_id = :a"
                " AND event_type = 'permission_gate_refusal'"
            ),
            {"a": account},
        ).all()
    assert len(rows) == 1
    severity, details = rows[0]
    assert severity == "info"
    assert details == {
        "strategy": request(account)["strategy"],
        "pair": request(account)["symbol"],
        "reasons": list(GATE_REFUSES),
    }
