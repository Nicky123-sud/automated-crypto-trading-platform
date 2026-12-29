"""S4-17 Part A and S4-18 (#297, #298): the risk state and open positions, with the database.

Prices and amounts are synthetic. The account is a practice account of 10,000 USDT.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from tradeapi.risk_read import routes

from ..auth.conftest import Services, owner_execute

RISK_TOML = Path(__file__).resolve().parents[3] / "config" / "risk.toml"


def capital(services: Services, account: uuid.UUID, user: uuid.UUID, label: str) -> None:
    owner_execute(
        services,
        "INSERT INTO capital_floor_state (account_id, starting_capital, label, floor,"
        " high_water_equity, set_by) VALUES (:a, 10000, :l, 9000, 10000, :by)",
        a=account,
        l=label,
        by=user,
    )


def snapshot(services: Services, account: uuid.UUID, value: str, *, age: int = 1) -> None:
    owner_execute(
        services,
        "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day, source)"
        " SELECT :a, 'periodic', CAST(:v AS numeric), t, (t AT TIME ZONE 'UTC')::date, 'simulated'"
        " FROM (SELECT clock_timestamp() - make_interval(secs => :age) AS t) x",
        a=account,
        v=value,
        age=age,
    )


def day_start(services: Services, account: uuid.UUID, value: str, *, minutes: int = 0) -> None:
    today = datetime.now(UTC).date()
    owner_execute(
        services,
        "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day, source)"
        " VALUES (:a, 'start_of_day', CAST(:v AS numeric), :at, :d, 'simulated')",
        a=account,
        v=value,
        at=datetime.combine(today, time(0, 0, 1), tzinfo=UTC) + timedelta(minutes=minutes),
        d=today,
    )


def mark(services: Services, pair: str, bid: str, *, age: int = 1) -> None:
    owner_execute(
        services,
        "INSERT INTO practice_marks AS m (symbol, bid, marked_at) VALUES"
        " (:s, CAST(:b AS numeric), clock_timestamp() - make_interval(secs => :age))"
        " ON CONFLICT (symbol) DO UPDATE SET bid = excluded.bid, marked_at = excluded.marked_at",
        s=pair,
        b=bid,
        age=age,
    )


def compared(
    services: Services, account: uuid.UUID, outcome: str = "clean", *, age: int = 1
) -> None:
    owner_execute(
        services,
        "INSERT INTO reconciliation_runs (account_id, run_trigger, source, outcome, differences,"
        " balances, fills_through, started_at, finished_at) SELECT :a, 'timer', 'simulated', :o,"
        " CAST(:d AS jsonb), '{}', 0, t, t"
        " FROM (SELECT clock_timestamp() - make_interval(secs => :age) AS t) x",
        a=account,
        o=outcome,
        d="[]" if outcome == "clean" else '[{"reason": "synthetic"}]',
        age=age,
    )


def heard(services: Services, account: uuid.UUID, *, age: int = 1) -> None:
    for statement in (
        "INSERT INTO bot_heartbeats (account_id, heard_at)"
        " VALUES (:a, clock_timestamp() - make_interval(secs => :age))",
        "INSERT INTO practice_order_lists (account_id, listed_at, taken_at) SELECT :a, t, t"
        " FROM (SELECT clock_timestamp() - make_interval(secs => :age) AS t) x",
    ):
        owner_execute(services, statement, a=account, age=age)


def approval(
    services: Services, account: uuid.UUID, pair: str, quantity: str, price: str
) -> uuid.UUID:
    found = uuid.uuid4()
    owner_execute(
        services,
        "INSERT INTO risk_approvals (id, account_id, request_id, contract_version, strategy,"
        " config_version, symbol, side, entry_price, stop_price, signal_ts, decision, reasons,"
        " quantity, client_order_id, risk_amount) VALUES (:id, :a, gen_random_uuid(), 'v1',"
        " 'trend', '3', :s, 'buy', CAST(:p AS numeric), 1, now(), 'approve', '{}',"
        " CAST(:q AS numeric), :cid, 15)",
        id=found,
        a=account,
        s=pair,
        p=price,
        q=quantity,
        cid=f"x-{found.hex[:30]}",
    )
    return found


def fill(services: Services, account: uuid.UUID, side: str, quantity: str, price: str) -> None:
    """One simulated fill with the books' own fee of 0.1%."""
    owner_execute(
        services,
        "INSERT INTO practice_fills (account_id, fill_ref, approval_id, symbol, side, quantity,"
        " price, fee, filled_at) VALUES (:a, :ref, :ap, 'BTC/USDT', :side, CAST(:q AS numeric),"
        " CAST(:p AS numeric), CAST(:q AS numeric) * CAST(:p AS numeric) * 0.001, now())",
        a=account,
        ref=str(uuid.uuid4()),
        ap=approval(services, account, "BTC/USDT", quantity, price) if side == "buy" else None,
        side=side,
        q=quantity,
        p=price,
    )


def stop(services: Services, account: uuid.UUID, quantity: str, price: str) -> None:
    owner_execute(
        services,
        "INSERT INTO practice_orders (account_id, order_ref, symbol, side, order_type, quantity,"
        " price, state, placed_at) VALUES (:a, :ref, 'BTC/USDT', 'sell', 'stop',"
        " CAST(:q AS numeric), CAST(:p AS numeric), 'submitted', now())",
        a=account,
        ref=str(uuid.uuid4()),
        q=quantity,
        p=price,
    )


@pytest.fixture
def desk(make_keys: Any, services: Services) -> Any:
    """A signed-in user with a practice account whose books and bot are up to date."""
    client = make_keys()
    settings = client.auth.client.app.state.settings
    client.auth.client.app.state.settings = settings.model_copy(update={"risk_config": RISK_TOML})
    account = client.user.accounts[0]
    capital(services, account, client.user.id, "simulated")
    compared(services, account)
    heard(services, account)
    return client


def read(client: Any, what: str) -> Any:
    response = client.get(f"/accounts/{client.user.accounts[0]}/{what}")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


# Risk --------------------------------------------------------------------------------------------


def test_the_risk_state_has_every_limit_and_its_use(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    day_start(services, account, "10000")
    snapshot(services, account, "9900")
    mark(services, "BTC/USDT", "50000")
    fill(services, account, "buy", "0.03", "50000")
    approval(services, account, "ETH/USDT", "0.5", "2000")  # approved, not filled yet
    body = read(desk, "risk")
    assert (body["source"], body["reason"]) == ("simulated", None)
    assert body["limits"] == {
        "status": "known",
        "reason": None,
        **{
            name: {"platform_maximum": maximum, "account_value": None, "in_force": in_force}
            for name, maximum, in_force in (
                ("risk_per_trade", "0.005", "0.005"),
                ("daily_loss", "0.02", "0.02"),
                ("max_drawdown", "0.10", "0.10"),
                ("pair_exposure", "0.30", "0.30"),
                ("total_exposure", "0.60", "0.60"),
            )
        },
        "waiting": None,
    }
    assert (body["equity"]["status"], body["equity"]["value"]) == ("known", "9900")
    daily = body["daily_loss"]
    assert (daily["loss_fraction"], daily["limit_used_fraction"]) == ("0.010000", "0.500000")
    assert (daily["status"], daily["paused"]) == ("known", False)
    assert daily["resets_at"].endswith("T00:00:00Z")
    assert body["capital"] | {"floor_updated_at": None} == {
        "status": "known",
        "reason": None,
        "starting": "10000",
        "floor": "9000",
        "floor_updated_at": None,
        "above_floor": "900.00000000",
        "drawdown_fraction": "0.010000",
    }
    exposure = body["exposure"]
    assert (exposure["total"], exposure["equity_fraction"]) == ("2500.00000000", "0.252526")
    pairs = {p["pair"]: (p["held"], p["pending"], p["equity_fraction"]) for p in exposure["pairs"]}
    assert pairs == {
        "BNB/USDT": ("0.00000000", "0.00000000", "0.000000"),
        "BTC/USDT": ("1500.00000000", "0.00000000", "0.151516"),
        "ETH/USDT": ("0.00000000", "1000.00000000", "0.101011"),
    }
    halts = desk.get("/halt").json()  # a new account starts halted until it is cleared
    assert (body["account_halt"], body["platform_halt"]) == (halts["account"], halts["platform"])


def test_nothing_unknown_is_shown_as_a_number(desk: Any, services: Services) -> None:
    body = read(desk, "risk")
    assert (body["equity"]["status"], body["equity"]["reason"]) == ("unknown", "no_equity")
    assert body["daily_loss"]["reason"] == "start_of_day_unknown"
    assert (body["capital"]["above_floor"], body["capital"]["reason"]) == (None, "equity_unknown")
    assert (body["exposure"]["total"], body["exposure"]["reason"]) == (None, "equity_unknown")

    account = desk.user.accounts[0]
    day_start(services, account, "10000", minutes=6)  # a late start of the day decides nothing
    snapshot(services, account, "9900", age=100)
    body = read(desk, "risk")
    equity = body["equity"]
    assert (equity["reason"], equity["value"]) == ("equity_stale", None)
    assert equity["taken_at"] is not None
    assert body["daily_loss"]["limit_used_fraction"] is None

    snapshot(services, account, "10100")
    fill(services, account, "buy", "0.03", "50000")
    mark(services, "BTC/USDT", "50000", age=40)
    body = read(desk, "risk")
    assert body["equity"]["value"] == "10100"
    assert body["daily_loss"]["reason"] == "start_of_day_unknown"
    assert (body["exposure"]["reason"], body["exposure"]["pairs"]) == ("price_stale", [])


def test_a_gain_uses_nothing_of_the_daily_limit(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    day_start(services, account, "10000")
    snapshot(services, account, "10100")
    daily = read(desk, "risk")["daily_loss"]
    assert (daily["loss_fraction"], daily["limit_used_fraction"]) == ("-0.010000", "0.000000")


def test_without_the_limits_file_what_is_in_force_is_unknown(desk: Any, services: Services) -> None:
    app = desk.auth.client.app
    day_start(services, desk.user.accounts[0], "10000")
    snapshot(services, desk.user.accounts[0], "9900")
    for path in (None, Path("/nowhere/risk.toml")):
        app.state.settings = app.state.settings.model_copy(update={"risk_config": path})
        body = read(desk, "risk")
        assert (body["limits"]["status"], body["limits"]["reason"]) == (
            "unknown",
            "limits_unreadable",
        )
        assert body["limits"]["daily_loss"] == {
            "platform_maximum": "0.02",
            "account_value": None,
            "in_force": None,
        }
        assert body["daily_loss"]["limit_used_fraction"] is None


def test_a_pause_and_the_risk_events_are_shown(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    owner_execute(
        services,
        "INSERT INTO daily_loss_pauses (account_id, trading_day, reason, start_equity, equity,"
        " daily_loss, limit_fraction) VALUES (:a, (now() AT TIME ZONE 'UTC')::date,"
        " 'daily_loss_limit', 10000, 9800, 0.02, 0.02)",
        a=account,
    )
    owner_execute(
        services,
        "INSERT INTO risk_events (account_id, event_type, severity, details) VALUES"
        " (:a, 'entry_refused', 'warning', CAST(:d AS jsonb))",
        a=account,
        d='{"pair": "BTC/USDT", "reasons": ["max_exposure", "Free text 9,800 USDT"], "x": "y"}',
    )
    body = read(desk, "risk")
    daily = body["daily_loss"]
    assert (daily["paused"], daily["pause_reason"]) == (True, "daily_loss_limit")
    newest = body["events"][0]
    assert newest | {"at": None} == {
        "at": None,
        "type": "entry_refused",
        "severity": "warning",
        "pair": "BTC/USDT",
        "reasons": ["max_exposure"],  # words only: other details stay in the database
    }


# Positions ---------------------------------------------------------------------------------------


def test_a_position_has_its_cost_value_and_confirmed_stop(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    assert read(desk, "positions")["positions"] == []
    fill(services, account, "buy", "0.01", "40000")
    fill(services, account, "sell", "0.01", "41000")  # flat: the cost starts again
    fill(services, account, "buy", "0.02", "50000")
    fill(services, account, "buy", "0.02", "52000")
    fill(services, account, "sell", "0.01", "53000")
    mark(services, "BTC/USDT", "50000")
    stop(services, account, "0.03", "48500")
    body = read(desk, "positions")
    assert (body["source"], body["reason"]) == ("simulated", None)
    (position,) = body["positions"]
    stopped = position.pop("stop")
    assert position | {"opened_at": None, "price_at": None} == {
        "pair": "BTC/USDT",
        "quantity": "0.03",
        "average_cost": "51051.00000000",  # (1000 + 1 + 1040 + 1.04) / 0.04
        "cost": "1531.53000000",
        "opened_at": None,
        "price_status": "known",
        "price": "50000",
        "price_at": None,
        "value": "1500.00000000",
        "unrealised_pnl": "-31.53000000",
        "unrealised_pnl_fraction": "-0.020588",
    }
    assert (stopped["status"], stopped["price"], stopped["quantity"]) == (
        "confirmed",
        "48500",
        "0.03",
    )


def test_a_stop_is_never_confirmed_without_a_source(desk: Any, services: Services) -> None:
    account = desk.user.accounts[0]
    fill(services, account, "buy", "0.03", "50000")
    mark(services, "BTC/USDT", "50000", age=40)

    def state() -> tuple[str, str | None]:
        (position,) = read(desk, "positions")["positions"]
        assert (position["price_status"], position["value"]) == ("unknown", None)
        assert position["unrealised_pnl"] is None
        return position["stop"]["status"], position["stop"]["reason"]

    assert state() == ("missing", "no_stop")
    stop(services, account, "0.02", "48500")
    assert state() == ("missing", "part_uncovered")
    stop(services, account, "0.01", "48400")
    assert state() == ("confirmed", None)
    owner_execute(
        services,
        "UPDATE practice_order_lists SET taken_at = now() - interval '3 minutes'"
        " WHERE account_id = :a",
        a=account,
    )
    assert state() == ("unknown", "orders_not_listed")  # although the bot is heard
    owner_execute(
        services,
        "UPDATE practice_order_lists SET taken_at = NULL WHERE account_id = :a",
        a=account,
    )
    assert state() == ("unknown", "orders_not_listed")
    owner_execute(
        services,
        "UPDATE bot_heartbeats SET heard_at = now() - interval '3 minutes' WHERE account_id = :a",
        a=account,
    )
    assert state() == ("unknown", "bot_not_heard")


@pytest.mark.parametrize(
    ("outcome", "age", "reason"),
    [
        ("unexplained", 1, "reconciliation_unexplained"),
        ("clean", 130, "reconciliation_stale"),
        (None, 0, "reconciliation_pending"),
    ],
)
def test_books_that_are_not_trusted_are_not_shown(
    make_keys: Any, services: Services, outcome: str | None, age: int, reason: str
) -> None:
    client = make_keys()
    account = client.user.accounts[0]
    capital(services, account, client.user.id, "simulated")
    heard(services, account)
    snapshot(services, account, "10000")
    if outcome is not None:
        compared(services, account, outcome, age=age)
    fill(services, account, "buy", "0.03", "50000")
    mark(services, "BTC/USDT", "50000")
    body = read(client, "positions")
    assert (body["source"], body["reason"], body["positions"]) == ("unavailable", reason, [])
    assert read(client, "risk")["exposure"]["reason"] == reason


@pytest.mark.parametrize(
    ("label", "source", "reason"),
    [
        (None, "unavailable", "no_starting_capital"),
        ("testnet", "testnet", "testnet_positions_not_built"),
    ],
)
def test_an_account_without_practice_books_has_no_positions(
    make_keys: Any, services: Services, label: str | None, source: str, reason: str
) -> None:
    client = make_keys()
    if label is not None:
        capital(services, client.user.accounts[0], client.user.id, label)
    body = read(client, "positions")
    assert (body["source"], body["reason"], body["positions"]) == ("unavailable", reason, [])
    risk = read(client, "risk")
    assert (risk["source"], risk["exposure"]["reason"]) == (source, reason)


# Both --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("what", ["risk", "positions"])
def test_another_account_is_not_found(make_keys: Any, desk: Any, what: str) -> None:
    bob = make_keys()
    for account in (desk.user.accounts[0], uuid.uuid4()):
        response = bob.get(f"/accounts/{account}/{what}")
        assert (response.status_code, response.json()["code"]) == (404, "not_found")


@pytest.mark.parametrize("what", ["risk", "positions"])
def test_an_unavailable_database_is_503(
    desk: Any, monkeypatch: pytest.MonkeyPatch, what: str
) -> None:
    async def down(*_: object) -> None:
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    monkeypatch.setattr(routes, "database_now", down)
    response = desk.get(f"/accounts/{desk.user.accounts[0]}/{what}")
    assert (response.status_code, response.json()["code"]) == (503, "unavailable")
