"""ADR-017 against PostgreSQL, as ``risk_login``: the practice books, their endpoint, and every
limit deciding on them through the real service (S4-20, S4-21; A72).

The permission gate has no approved threshold, so these tests stub it open through ``adjust``,
which the production factory never passes. Prices are synthetic.
"""

from __future__ import annotations

import asyncio
import functools
import json
import secrets
import threading
import uuid
from collections.abc import Awaitable, Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import psycopg
import pytest
from db import roles
from engine.practicefeed.__main__ import Feed, Tick, public_bids
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY, paper, signing_client
from riskengine import auth, practice
from riskengine.app import create_app
from riskengine.checks import PreTrade
from riskengine.contracts import PAIRS
from riskengine.equity import Mark
from riskengine.exchange_rules import Published, write_rules
from riskengine.limits import load_limits
from riskengine.snapshots import newest_equity, take_snapshot
from sqlalchemy import Engine, make_url, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool
from test_pre_trade import BOUNDS
from test_risk_service_db import new_account, owner, risk_url, set_scope  # noqa: F401

from tradecore.money import SymbolRules

D = Decimal
ROOT = Path(__file__).resolve().parents[2]
PRICES = {"BTC/USDT": "50000", "ETH/USDT": "2000", "BNB/USDT": "500"}
assert set(PRICES) == set(PAIRS)
LIMITS = load_limits(ROOT / "config" / "risk.toml")
FILTERS = practice.load_filters(ROOT / "config" / "practice_filters.toml")


def open_gate(pre: PreTrade) -> PreTrade:
    return replace(pre, gate_stub_pass=True, stop_bounds=BOUNDS)


@functools.cache
def feed_url(owner_url: str) -> str:
    """TD-42: the connection of the practice feed, ``feed_login`` (member of ``feed_app``)."""
    password = secrets.token_urlsafe(24)
    plain = owner_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(plain) as conn, conn.cursor() as cur:
        roles.provision_login(cur, password, roles.LOGINS["provision-feed-login"])
    login = make_url(owner_url).set(username="feed_login", password=password)
    return login.render_as_string(hide_password=False)


def published(at: datetime, rules: Mapping[str, SymbolRules] = FILTERS) -> dict[str, Published]:
    """What the exchange says when its rules are ``rules``."""
    return {
        pair: Published(at, one.tick_size, one.step_size, one.min_qty, one.min_notional)
        for pair, one in rules.items()
    }


class Practice:
    """One practice account of 10,000 USDT, its feed driven by hand, and the real service."""

    def __init__(self, db: Engine, url: str, label: str = "simulated") -> None:
        self.owner, self.url = db, url
        self.feed_url = feed_url(db.url.render_as_string(hide_password=False))
        self.account = new_account(db, reconciled=False)
        with db.begin() as conn:
            conn.execute(text("SELECT set_config('app.scope', 'platform', true)"))
            conn.execute(
                text("UPDATE halt_state SET halted = FALSE, level = NULL WHERE account_id IS NULL")
            )
            set_scope(conn, self.account)
            user = conn.execute(
                text(
                    "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash)"
                    " VALUES (encode(sha256(gen_random_uuid()::text::bytea), 'hex'),"
                    " '\\x01', decode(repeat('00', 12), 'hex'), 'not-a-real-hash') RETURNING id"
                )
            ).scalar_one()
            conn.execute(
                text(
                    "INSERT INTO capital_floor_state (account_id, starting_capital, label, floor,"
                    " high_water_equity, set_by) VALUES (:a, 10000, :l, 9000, 10000, :u)"
                ),
                {"a": self.account, "l": label, "u": user},
            )
        self.prices = dict(PRICES)
        self.engine = create_async_engine(url, poolclass=NullPool)  # leaves no connection open
        self.app = create_app(
            self.engine,
            TEST_KEY,
            environment=paper,
            limits=LIMITS,
            practice_filters=FILTERS,
            adjust=open_gate,
        )
        self.client: TestClient = signing_client(self.app)

    def run(self, work: Callable[[AsyncConnection], Awaitable[Any]], url: str = "") -> Any:
        async def once() -> Any:
            engine = create_async_engine(url or self.url)
            try:
                async with engine.begin() as conn:
                    return await work(conn)
            finally:
                await engine.dispose()

        return asyncio.run(once())

    def feed(self, trigger: str = "timer", at: datetime | None = None) -> Decimal | None:
        """What one tick of the practice feed does."""
        now = at or datetime.now(UTC)

        async def work(conn: AsyncConnection) -> Any:
            marks = {p: Mark(p, D(v), now) for p, v in self.prices.items()}
            await practice.write_marks(conn, marks)
            await write_rules(conn, published(now))
            await practice.reconcile(conn, self.account, trigger)
            balances = await practice.read_balances(conn, self.account)
            return await take_snapshot(conn, self.account, balances, marks, now, source="simulated")

        found = self.run(work, self.feed_url)
        return None if found is None else D(found.equity)

    def start(self) -> Practice:
        midnight = datetime.combine(datetime.now(UTC).date(), time(0, 0, 0, 1), tzinfo=UTC)
        self.feed("start", midnight)  # as a feed that was up at 00:00 UTC
        self.feed()
        return self

    def ask(self, pair: str = "BTC/USDT", stop: str = "0.97", **changes: Any) -> dict[str, Any]:
        price = D(self.prices[pair])
        request = {
            "request_id": str(uuid.uuid4()),
            "account_id": str(self.account),
            "strategy": "test_only",
            "config_version": "test",
            "symbol": pair,
            "side": "buy",
            "entry_price": f"{price:.2f}",
            "stop_price": f"{price * D(stop):.2f}",
            "signal_ts": datetime.now(UTC).isoformat(),
        }
        answer = self.client.post("/v1/approvals", json=request | changes)
        assert answer.status_code == 200, answer.text
        found: dict[str, Any] = answer.json()
        return found

    def report(
        self, client: TestClient | None = None, **changes: Any
    ) -> tuple[int, dict[str, Any]]:
        """One fill; ``fill_ref`` and the order's own fields go into its order."""
        fill = {
            "fill_ref": f"dry_run_{uuid.uuid4()}",
            "client_order_id": None,
            "symbol": "BTC/USDT",
            "side": "sell",
            "quantity": "0.1",
            "price": "50000",
            "filled_at": datetime.now(UTC).isoformat(),
        } | changes
        fields = ("client_order_id", "symbol", "side", "quantity", "price")
        order = self.order(fill["fill_ref"], **{name: fill[name] for name in fields})
        order |= {"quantity": fill.pop("order_quantity", order["quantity"])}
        body = {
            "account_id": str(self.account),
            "order": order,
            **{name: fill[name] for name in ("quantity", "price", "filled_at")},
            "reported_at": datetime.now(UTC).isoformat(),
        }
        answer = (client or self.client).post("/v1/practice/fills", json=body)
        return answer.status_code, answer.json()

    def order(self, ref: str, **changes: Any) -> dict[str, Any]:
        return {
            "order_ref": ref,
            "client_order_id": None,
            "symbol": "BTC/USDT",
            "side": "buy",
            "order_type": "limit",
            "quantity": "0.1",
            "price": "50000",
            "placed_at": datetime.now(UTC).isoformat(),
        } | changes

    def report_open(self, *orders: dict[str, Any], at: str = "") -> tuple[int, dict[str, Any]]:
        listed_at = at or datetime.now(UTC).isoformat()
        body = {"account_id": str(self.account), "listed_at": listed_at, "open_orders": [*orders]}
        answer = self.client.post("/v1/practice/orders", json=body)
        return answer.status_code, answer.json()

    def report_closed(self, order: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        reported_at = datetime.now(UTC).isoformat()
        body = {"account_id": str(self.account), "order": order, "reported_at": reported_at}
        answer = self.client.post("/v1/practice/closed-orders", json=body)
        return answer.status_code, answer.json()

    def buy(self, pair: str = "BTC/USDT", stop: str = "0.97") -> dict[str, Any]:
        approval = self.ask(pair, stop)
        assert approval["decision"] == "approve", approval
        fill = {
            "fill_ref": f"dry_run_{uuid.uuid4()}",
            "client_order_id": approval["client_order_id"],
            "symbol": pair,
            "side": "buy",
            "quantity": approval["quantity"],
            "price": self.prices[pair],
        }
        assert self.report(**fill) == (200, {"recorded": True, "result": "recorded"})
        return fill

    def balances(self) -> dict[str, Decimal]:
        books = self.run(lambda conn: practice.read_books(conn, self.account))
        return {b.asset: b.total for b in books.balances}

    def halt(self) -> tuple[bool, str | None]:
        with self.owner.begin() as conn:
            set_scope(conn, self.account)
            row = conn.execute(
                text("SELECT halted, level FROM halt_state WHERE account_id = :a"),
                {"a": self.account},
            ).one()
        return row[0], row[1]


@pytest.fixture
def desk(owner: Engine, risk_url: str) -> Iterator[Practice]:  # noqa: F811
    yield Practice(owner, risk_url).start()


# The books ---------------------------------------------------------------------------------------


def test_balances_are_the_starting_capital_plus_every_fill_and_fee(desk: Practice) -> None:
    assert desk.balances() == {"USDT": D(10000), "BTC": D(0), "ETH": D(0), "BNB": D(0)}
    bought = desk.buy()
    quantity = D(bought["quantity"])
    cost = quantity * 50000
    assert desk.balances()["BTC"] == quantity
    assert desk.balances()["USDT"] == 10000 - cost * D("1.001")
    desk.prices["BTC/USDT"] = "51000"
    assert desk.feed() == 10000 - cost * D("1.001") + quantity * 51000
    status, _ = desk.report(quantity=str(quantity), price="51000")
    assert status == 200
    after = desk.balances()
    assert after["BTC"] == 0
    assert after["USDT"] == 10000 - cost * D("1.001") + quantity * 51000 * D("0.999")


def test_a_repeated_report_changes_nothing(desk: Practice) -> None:
    fill = desk.buy()
    before = desk.balances()
    assert desk.report(**fill) == (200, {"recorded": True, "result": "duplicate"})
    assert desk.balances() == before and desk.halt() == (False, None)


def from_now(**delta: float) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"client_order_id": "NOSUCHAPPROVAL"}, "unapproved"),
        ({"client_order_id": None}, "unapproved"),
        ({"symbol": "ETH/USDT"}, "unapproved"),
        ({"quantity": "1"}, "above_approved_quantity"),
        ({"price": "50050.01"}, "above_approved_price"),
        ({"filled_at": "2099-01-01T00:00:00+00:00"}, "in_future"),
        ({"filled_at": from_now(minutes=-2)}, "outside_approved_time"),
        ({"side": "sell", "client_order_id": None}, "insufficient_holding"),
    ],
)
def test_a_fill_the_books_do_not_explain_halts_the_account(
    desk: Practice, change: dict[str, Any], reason: str
) -> None:
    approval = desk.ask()
    fill = {
        "client_order_id": approval["client_order_id"],
        "side": "buy",
        "quantity": approval["quantity"],
        "price": "50000",
    }
    before = desk.balances()
    assert desk.report(**(fill | change)) == (409, {"recorded": False, "reasons": [reason]})
    assert desk.balances() == before
    assert desk.halt() == (True, "L2")
    assert desk.ask()["reasons"] == ["account_halt:L2"]


def test_the_same_fill_with_other_values_is_a_conflict(desk: Practice) -> None:
    fill = desk.buy()
    assert desk.report(**(fill | {"price": "49999"}))[1]["reasons"] == ["conflict"]
    assert desk.halt() == (True, "L2")


def test_an_exit_is_recorded_even_while_the_account_is_halted(desk: Practice) -> None:
    fill = desk.buy()
    desk.report(quantity="5")  # unexplained: halts
    assert desk.halt() == (True, "L2")
    assert desk.report(quantity=fill["quantity"])[0] == 200
    assert desk.balances()["BTC"] == 0


def test_the_books_are_append_only_and_only_the_function_writes_them(
    desk: Practice,
    owner: Engine,  # noqa: F811
) -> None:
    desk.buy()
    insert = (
        "INSERT INTO practice_fills (account_id, fill_ref, symbol, side, quantity, price, fee,"
        " filled_at) VALUES (app_account_id(), 'x', 'BTC/USDT', 'sell', 1, 1, 1, now())"
    )
    for statement in (insert, "DELETE FROM practice_fills", "UPDATE practice_fills SET price = 1"):

        async def work(conn: AsyncConnection, sql: str = statement) -> None:
            await conn.execute(
                text("SELECT set_config('app.account_id', :a, true)"), {"a": str(desk.account)}
            )
            await conn.execute(text(sql))

        with pytest.raises(DBAPIError, match="permission denied"):
            desk.run(work)
    with owner.begin() as conn, pytest.raises(DBAPIError, match="append-only"):
        set_scope(conn, desk.account)
        conn.execute(text("UPDATE practice_fills SET price = 1"))


def test_a_changed_past_is_found_by_the_check_and_halts(
    desk: Practice,
    owner: Engine,  # noqa: F811
) -> None:
    desk.buy()
    with owner.begin() as conn:  # only the database owner could do this
        set_scope(conn, desk.account)
        conn.execute(text("ALTER TABLE practice_fills DISABLE TRIGGER practice_fills_append_only"))
        conn.execute(
            text("UPDATE practice_fills SET price = price / 2 WHERE account_id = :a"),
            {"a": desk.account},
        )
        conn.execute(text("ALTER TABLE practice_fills ENABLE TRIGGER practice_fills_append_only"))
    checked = desk.run(lambda conn: practice.reconcile(conn, desk.account, "timer"))
    assert checked == "unexplained" and desk.halt() == (True, "L2")


# Accounts ----------------------------------------------------------------------------------------


def test_one_account_never_reads_or_writes_anothers_books(
    desk: Practice,
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    other = Practice(owner, risk_url).start()
    approval = desk.ask()
    stolen = {"client_order_id": approval["client_order_id"], "side": "buy", "quantity": "0.01"}
    assert other.report(**stolen)[1]["reasons"] == ["unapproved"]
    assert desk.halt() == (False, None) and other.halt() == (True, "L2")
    desk.buy("ETH/USDT")
    assert other.balances()["USDT"] == 10000

    async def cross(conn: AsyncConnection) -> None:
        await conn.execute(
            text("SELECT set_config('app.account_id', :a, true)"), {"a": str(other.account)}
        )
        seen = await conn.execute(text("SELECT count(*) FROM practice_fills"))
        assert seen.scalar_one() == 0
        await conn.execute(text("SELECT * FROM practice_balances(:a)"), {"a": desk.account})

    with pytest.raises(DBAPIError, match="session account only"):
        desk.run(cross)


def test_with_per_account_keys_a_bot_reports_for_its_own_account_only(desk: Practice) -> None:
    key = b"k" * 40
    caller = auth.CallerKey(account_id=uuid.uuid4(), current=key, previous=None)
    app = create_app(desk.engine, TEST_KEY, environment=paper, key_map={"bot-1": caller})
    client = TestClient(app)

    def sign(request: Any) -> None:
        request.headers.update(
            auth.signed_headers(key, "POST", request.url.path, request.content, key_id="bot-1")
        )

    client.event_hooks["request"] = [sign]
    assert desk.report(client) == (403, {"recorded": False, "reasons": ["account_mismatch"]})


@pytest.mark.parametrize("label", ["testnet"])
def test_a_testnet_account_has_no_practice_books(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
    label: str,
) -> None:
    desk = Practice(owner, risk_url, label)
    assert desk.report() == (403, {"recorded": False, "reasons": ["not_a_practice_account"]})
    assert desk.halt() == (False, None)
    for work in (
        lambda conn: practice.read_books(conn, desk.account),
        lambda conn: practice.reconcile(conn, desk.account, "start"),
    ):
        with pytest.raises(DBAPIError, match="not a practice account"):
            desk.run(work)


def test_the_endpoint_refuses_unsigned_malformed_and_oversized_reports(desk: Practice) -> None:
    unsigned = TestClient(desk.app)
    assert desk.report(unsigned) == (401, {"recorded": False, "reasons": ["unauthenticated"]})
    assert desk.report(quantity="1e3") == (400, {"recorded": False, "reasons": ["invalid_request"]})
    big = desk.client.post("/v1/practice/fills", content=b"x" * 20_000)
    assert (big.status_code, big.json()["reasons"]) == (413, ["body_too_large"])
    down = signing_client(create_app(None, TEST_KEY))
    assert desk.report(down) == (503, {"recorded": False, "reasons": ["internal_error"]})


# Every limit, through the running service --------------------------------------------------------


def test_the_pair_cap_counts_holdings_and_pending_entries(desk: Practice) -> None:
    desk.buy()  # a 3% stop: about 15.6% of equity
    desk.feed()
    assert desk.ask()["reasons"] == ["exposure_cap_pair"]
    # Another pair still fits; while it is only approved it already counts.
    assert desk.ask("ETH/USDT")["decision"] == "approve"
    assert desk.ask("ETH/USDT")["reasons"] == ["exposure_cap_pair"]


def test_the_total_cap_counts_every_pair(desk: Practice) -> None:
    for pair in ("BTC/USDT", "ETH/USDT"):
        desk.buy(pair, "0.982")  # an 1.8% stop: about 25% of equity
        desk.feed()
    refused = desk.ask("BNB/USDT", "0.982")
    assert refused["reasons"] == ["exposure_cap_total"]
    assert desk.ask("BNB/USDT", "0.95")["decision"] == "approve"  # about 9.5%: still fits


def test_a_single_entry_above_30_percent_is_refused(desk: Practice) -> None:
    assert desk.ask(stop="0.988")["reasons"] == ["exposure_cap_pair"]


def test_an_approval_never_risks_more_than_half_a_percent(desk: Practice) -> None:
    approved = desk.ask()
    entry, stop = D(50000), D(48500)
    quantity = D(approved["quantity"])
    at_stop = quantity * (entry - stop) + quantity * (entry + stop) * D("0.001")
    assert D(approved["risk_amount"]) == at_stop <= D(50)
    assert D(approved["entry_price"]) == entry  # TD-37: the bot may not enter above it
    assert at_stop > D("49.5")  # and it is not simply tiny


@pytest.mark.parametrize(
    ("lost", "reasons"),
    [("199", None), ("200", ["daily_loss_limit"]), ("201", ["daily_loss_limit"])],
)
def test_the_daily_loss_at_1_99_2_00_and_2_01_percent(
    desk: Practice, lost: str, reasons: list[str] | None
) -> None:
    quantity = D(desk.buy()["quantity"])
    cash = desk.balances()["USDT"]
    # The price at which equity is exactly 10,000 minus the loss.
    desk.prices["BTC/USDT"] = str((10000 - D(lost) - cash) / quantity)
    equity = desk.feed()
    assert equity is not None and abs(equity - (10000 - D(lost))) < D("1e-15")
    desk.prices["BTC/USDT"] = str(desk.prices["BTC/USDT"])
    answer = desk.ask("ETH/USDT")
    assert (answer["decision"], answer["reasons"]) == (
        ("approve", []) if reasons is None else ("refuse", reasons)
    )
    if reasons:  # the pause holds for the day even if the price recovers
        desk.prices["BTC/USDT"] = "50000"
        desk.feed()
        assert desk.ask("ETH/USDT")["reasons"] == ["daily_loss_limit"]


def test_the_10_percent_floor_refuses_on_a_day_that_lost_nothing(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    desk = Practice(owner, risk_url)
    with owner.begin() as conn:  # yesterday's losses: the day starts at the floor itself
        set_scope(conn, desk.account)
        for kind, late in (("start_of_day", timedelta(seconds=5)), ("periodic", None)):
            now = datetime.now(UTC)
            moment = (
                now if late is None else datetime.combine(now.date(), time(0, 0), tzinfo=UTC) + late
            )
            conn.execute(
                text(
                    "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day,"
                    " source, lateness) VALUES (:a, :k, 9000, :t, :d, 'simulated', :l)"
                ),
                {"a": desk.account, "k": kind, "t": moment, "d": moment.date(), "l": late},
            )
    desk.run(lambda conn: practice.reconcile(conn, desk.account, "start"))
    assert desk.ask()["reasons"] == ["capital_floor_breached"]


def test_a_stale_price_or_a_missing_feed_refuses(desk: Practice) -> None:
    desk.buy()
    desk.feed()
    old = datetime.now(UTC) - timedelta(seconds=31)
    with desk.owner.begin() as conn:
        conn.execute(text("UPDATE practice_marks SET marked_at = :t"), {"t": old})
    assert desk.ask("ETH/USDT")["reasons"] == ["exposure_unknown"]


def test_entries_wait_for_the_first_check_after_a_start(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    desk = Practice(owner, risk_url)
    assert desk.ask()["reasons"] == ["reconciliation_pending"]


def test_after_the_service_starts_only_a_later_check_lets_an_entry_through(desk: Practice) -> None:
    """S6-14: the whole stack stopped and is back within two minutes. The last check still looks
    fresh, but nothing has been compared since, so the entry waits."""
    assert desk.ask()["decision"] == "approve"
    engine = create_async_engine(desk.url, poolclass=NullPool)
    restarted = create_app(
        engine,
        TEST_KEY,
        environment=paper,
        limits=LIMITS,
        practice_filters=FILTERS,
        adjust=open_gate,
        since=datetime.now(UTC),
    )
    desk.client = signing_client(restarted)
    assert desk.ask()["reasons"] == ["reconciliation_pending"]
    desk.run(lambda conn: practice.reconcile(conn, desk.account, "timer"))
    assert desk.ask("ETH/USDT")["decision"] == "approve"  # the first one took BTC's room


def test_two_entries_at_once_never_both_take_the_last_exposure(desk: Practice) -> None:
    """Eight identical entries at the same moment; the pair cap has room for one."""
    with ThreadPoolExecutor(8) as pool:
        clients = [Practice.__new__(Practice) for _ in range(8)]
        for clone in clients:
            clone.__dict__.update(desk.__dict__)
            engine = create_async_engine(desk.url, poolclass=NullPool)
            clone.client = signing_client(
                create_app(
                    engine,
                    TEST_KEY,
                    environment=paper,
                    limits=LIMITS,
                    practice_filters=FILTERS,
                    adjust=open_gate,
                )
            )
        answers = list(pool.map(lambda d: d.ask(), clients))
    assert sorted(a["decision"] for a in answers) == ["approve"] + ["refuse"] * 7
    assert {r for a in answers for r in a["reasons"]} == {"exposure_cap_pair"}


def test_a_repeated_request_gets_its_first_answer(desk: Practice) -> None:
    request = str(uuid.uuid4())
    stamp = datetime.now(UTC).isoformat()
    first = desk.ask(request_id=request, signal_ts=stamp)
    again = desk.ask(request_id=request, signal_ts=stamp)
    assert first["decision"] == "approve" and again == first


def test_without_the_test_hook_the_same_account_is_refused_at_the_gate(desk: Practice) -> None:
    production = create_app(
        desk.engine, TEST_KEY, environment=paper, limits=LIMITS, practice_filters=FILTERS
    )
    desk.client = signing_client(production)
    answer = desk.ask()
    assert answer["decision"] == "refuse"
    assert "strategy_pause_not_configured" in answer["reasons"]


def age_approvals(desk: Practice, minutes: int) -> None:
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        conn.execute(text("ALTER TABLE risk_approvals DISABLE TRIGGER USER"))
        conn.execute(
            text(
                "UPDATE risk_approvals SET decided_at = decided_at - make_interval(mins => :m)"
                " WHERE account_id = :a"
            ),
            {"m": minutes, "a": desk.account},
        )
        conn.execute(text("ALTER TABLE risk_approvals ENABLE TRIGGER USER"))


def test_a_fill_after_its_reservation_ended_never_passes_the_caps(desk: Practice) -> None:
    """The old entry no longer counts as exposure, so a second one is approved. Then the old one
    fills: booking it would put 50% into one pair."""
    old = desk.ask(stop="0.982")
    age_approvals(desk, 16)
    desk.buy(stop="0.982")
    held = desk.balances()
    late = {"client_order_id": old["client_order_id"], "quantity": old["quantity"], "side": "buy"}
    assert desk.report(**late) == (409, {"recorded": False, "reasons": ["outside_approved_time"]})
    assert desk.balances() == held and desk.halt() == (True, "L2")


def test_a_timely_fill_reported_late_is_booked(desk: Practice) -> None:
    """The report waits for an outage; the fill itself was in time."""
    approval = desk.ask()
    age_approvals(desk, 20)
    fill = {"client_order_id": approval["client_order_id"], "quantity": approval["quantity"]}
    assert desk.report(**fill, side="buy", filled_at=from_now(minutes=-19))[0] == 200


def test_a_refused_fill_halts_again_after_the_halt_is_cleared(desk: Practice) -> None:
    """ADR-017: there is no way back for these books; the bot repeats the report every loop."""
    lost: dict[str, Any] = {"client_order_id": None, "side": "buy", "fill_ref": "lost"}
    assert desk.report(**lost)[0] == 409
    with desk.owner.begin() as conn:
        conn.execute(text("SELECT set_config('app.scope', 'platform', true)"))
        set_scope(conn, desk.account)
        conn.execute(
            text("UPDATE halt_state SET halted = FALSE, level = NULL WHERE account_id = :a"),
            {"a": desk.account},
        )
    assert desk.halt()[0] is False
    assert desk.report(**lost)[0] == 409
    assert desk.halt() == (True, "L2")


# The feed ----------------------------------------------------------------------------------------


class Bids:
    """What the public price request answers."""

    def __init__(self) -> None:
        self.marks: dict[str, Mark] = {}
        self.down = False

    def put(self, pair: str, bid: str, at: datetime) -> None:
        self.marks[pair] = Mark(pair, D(bid), at)

    async def __call__(self) -> dict[str, Mark]:
        if self.down:
            raise OSError("no answer")
        return self.marks


def test_the_feed_records_equity_marks_and_a_check_a_minute(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    desk = Practice(owner, risk_url)
    midnight = datetime.combine(datetime.now(UTC).date(), time(0, 0, 1), tzinfo=UTC)
    clock = [midnight]
    bids = Bids()

    async def run() -> list[Tick]:
        engine = create_async_engine(desk.feed_url)
        feed = Feed(engine, bids, desk.account, now=lambda: clock[0])
        found = [await feed.tick()]  # no price needed while nothing is held
        clock[0] = midnight + timedelta(seconds=59)
        found.append(await feed.tick())
        clock[0] = datetime.now(UTC)
        bids.put("BTC/USDT", "50000", clock[0])
        found.append(await feed.tick())
        await engine.dispose()
        return found

    ticks = asyncio.run(run())
    assert [t.equity for t in ticks] == [D(10000)] * 3
    assert [t.reconciled for t in ticks] == ["clean", None, "clean"]
    assert desk.ask()["decision"] == "approve"  # every input the service needs is there


@pytest.mark.parametrize("down", [False, True])
def test_the_feed_records_nothing_when_a_held_coin_has_no_fresh_price(
    desk: Practice, down: bool
) -> None:
    desk.buy()
    bids = Bids()
    bids.put("BTC/USDT", "50000", datetime.now(UTC) - timedelta(seconds=31))
    bids.down = down

    async def run() -> Tick:
        engine = create_async_engine(desk.feed_url)
        found = await Feed(engine, bids, desk.account).tick()
        await engine.dispose()
        return found

    assert asyncio.run(run()).equity is None


def test_the_feed_refuses_an_account_that_is_not_a_practice_account(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    desk = Practice(owner, risk_url, "testnet")

    async def run() -> None:
        engine = create_async_engine(desk.feed_url)
        try:
            await Feed(engine, Bids(), desk.account).tick()
        finally:
            await engine.dispose()

    with pytest.raises(LookupError, match="not a practice account"):
        asyncio.run(run())


@pytest.fixture
def market() -> Iterator[str]:
    """A local ``bookTicker`` server, so the feed's own HTTP request is what is tested."""
    bids = {"BTCUSDT": "50000", "ETHUSDT": "2000", "BNBUSDT": "500"}
    body = json.dumps([{"symbol": s, "bidPrice": p} for s, p in bids.items()]).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            return None

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}"
    http.shutdown()
    http.server_close()


def test_the_real_feed_knows_the_equity_while_a_coin_is_held(desk: Practice, market: str) -> None:
    """The bids are requested after the tick began, so their time is later than its start."""
    desk.buy()

    async def run() -> list[Decimal | None]:
        engine = create_async_engine(desk.feed_url)
        feed = Feed(engine, public_bids(market), desk.account)
        found = [(await feed.tick()).equity for _ in range(3)]
        await engine.dispose()
        return found

    held = desk.balances()
    assert asyncio.run(run()) == [held["USDT"] + held["BTC"] * 50000] * 3


# TD-42: a fill's price against the latest bid, and what the feed's own role may do --------------


def test_a_purchase_or_sale_at_an_impossible_price_is_refused(desk: Practice) -> None:
    """The two prices of the review of #341: a purchase at 1 USDT, a sale at 5,000,000 USDT."""
    bought = desk.buy()
    before = desk.balances()
    refused = (409, {"recorded": False, "reasons": ["price_far_from_market"]})
    assert desk.report(quantity=bought["quantity"], price="5000000") == refused
    assert desk.balances() == before and desk.halt() == (True, "L2")


def test_a_cheap_purchase_is_refused_too(desk: Practice) -> None:
    approval = desk.ask()
    fill = {"side": "buy", **{k: approval[k] for k in ("client_order_id", "quantity")}}
    assert desk.report(**fill, price="1")[1]["reasons"] == ["price_far_from_market"]
    assert desk.halt() == (True, "L2") and desk.balances()["BTC"] == 0


@pytest.mark.parametrize(
    ("age", "price", "taken"),
    [
        (0, "25000", True),  # half the bid of 50,000
        (0, "24999.99", False),
        (0, "100000", True),  # twice the bid
        (0, "100000.01", False),
        (0, "48500", True),  # a stop a little below the bid
        (59, "24999.99", False),
        (61, "24999.99", True),  # an old bid never loses a real exit
        (7200, "5000", True),  # a tenth
        (7200, "4999.99", False),
        (7200, "500000", True),  # ten times
        (7200, "500000.01", False),
    ],
)
def test_a_sale_price_is_checked_against_the_latest_bid(
    desk: Practice, age: int, price: str, taken: bool
) -> None:
    bought = desk.buy()
    at = datetime.now(UTC)
    with desk.owner.begin() as conn:
        conn.execute(
            text("UPDATE practice_marks SET marked_at = :t"), {"t": at - timedelta(seconds=age)}
        )
    status, answer = desk.report(quantity=bought["quantity"], price=price, filled_at=at.isoformat())
    assert (status, answer.get("reasons")) == (
        (200, None) if taken else (409, ["price_far_from_market"])
    )
    assert desk.halt()[0] is not taken
    assert (desk.balances()["BTC"] == 0) is taken


def test_without_any_bid_a_real_exit_is_still_booked(desk: Practice) -> None:
    bought = desk.buy()
    with desk.owner.begin() as conn:
        conn.execute(text("DELETE FROM practice_marks"))
    assert desk.report(quantity=bought["quantity"], price="40000")[0] == 200


def test_the_feeds_role_has_exactly_the_rights_it_uses(desk: Practice) -> None:
    with desk.owner.begin() as conn:
        tables = conn.execute(
            text(
                "SELECT table_name, privilege_type FROM information_schema.role_table_grants"
                " WHERE grantee = 'feed_app'"
            )
        ).all()
        columns = conn.execute(
            text(
                "SELECT table_name, column_name, privilege_type"
                " FROM information_schema.role_column_grants WHERE grantee = 'feed_app'"
                " AND (table_name, privilege_type) IN"
                " (('equity_snapshots', 'SELECT'), ('practice_marks', 'UPDATE'))"
            )
        ).all()
        functions = conn.execute(
            text(
                "SELECT p.proname FROM pg_proc p, aclexplode(p.proacl) g"
                " WHERE g.grantee = 'feed_app'::regrole"
            )
        ).scalars()
        assert {tuple(r) for r in tables} == {
            ("capital_floor_state", "SELECT"),
            ("practice_marks", "SELECT"),
            ("practice_marks", "INSERT"),
            ("equity_snapshots", "INSERT"),
            ("market_books", "SELECT"),  # 0039 (S4-28)
            ("market_rules", "SELECT"),  # 0044 (TD-69)
            ("market_rules", "INSERT"),
            ("market_books", "INSERT"),
            ("market_rounds", "SELECT"),
        }
        assert {tuple(r) for r in columns} == {
            ("equity_snapshots", name, "SELECT")
            for name in ("id", "account_id", "kind", "trading_day")
        } | {("practice_marks", name, "UPDATE") for name in ("bid", "marked_at")}
        assert sorted(functions) == [
            "capital_observe",
            "practice_balances",
            "practice_lock",
            "practice_reconcile",
        ]


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO risk_approvals (account_id) VALUES (app_account_id())",
        "SELECT * FROM risk_approvals",
        "SELECT * FROM practice_fills",
        "SELECT * FROM practice_orders",
        "UPDATE halt_state SET halted = FALSE",
        "UPDATE capital_floor_state SET floor = 0",
        "DELETE FROM practice_marks",
        "SELECT practice_fill_record(app_account_id(), 'x', NULL, 'BTC/USDT', 'sell', 1, 1, 1,"
        " now())",
        "SELECT practice_report_seen(app_account_id(), now())",
    ],
)
def test_the_feed_cannot_write_or_read_what_it_does_not_use(desk: Practice, statement: str) -> None:
    async def work(conn: AsyncConnection) -> None:
        await practice.read_balances(conn, desk.account)
        await conn.execute(text(statement))

    with pytest.raises(DBAPIError, match="permission denied"):
        desk.run(work, desk.feed_url)


def test_the_feed_reaches_only_the_sessions_account(desk: Practice, risk_url: str) -> None:  # noqa: F811
    other = Practice(desk.owner, risk_url).start()

    def as_desk(statement: str) -> Any:
        async def work(conn: AsyncConnection) -> Any:
            await practice.read_balances(conn, desk.account)
            return (await conn.execute(text(statement), {"b": other.account})).all()

        return desk.run(work, desk.feed_url)

    for function in ("practice_balances(:b)", "practice_reconcile(:b, 'timer')"):
        with pytest.raises(DBAPIError, match="session account only"):
            as_desk(f"SELECT * FROM {function}")  # noqa: S608 - fixed names
    assert as_desk("SELECT id FROM equity_snapshots WHERE account_id = :b") == []
    assert as_desk("SELECT floor FROM capital_floor_state WHERE account_id = :b") == []
    with pytest.raises(DBAPIError, match="row-level security"):
        as_desk(
            "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day, source)"
            " VALUES (:b, 'periodic', 1, now(), current_date, 'simulated')"
        )


# TD-62: equity from before a fill -----------------------------------------------------------------


def pauses(desk: Practice) -> list[str]:
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        rows = conn.execute(
            text("SELECT reason FROM daily_loss_pauses WHERE account_id = :a"), {"a": desk.account}
        )
        return [r[0] for r in rows]


def test_a_loss_the_equity_does_not_show_yet_refuses_the_next_entry(desk: Practice) -> None:
    """The sale passes the 2% limit between two rounds of the feed."""
    fill = desk.buy("BTC/USDT", "0.98")
    desk.feed()
    desk.prices["BTC/USDT"] = "45000"  # a fall far below the stop: a loss of more than 2%
    with desk.owner.begin() as conn:  # the market moved, and no round of the feed has seen it
        conn.execute(text("UPDATE practice_marks SET bid = 45000 WHERE symbol = 'BTC/USDT'"))
    assert desk.report(quantity=fill["quantity"], price="45000")[0] == 200
    assert desk.balances()["USDT"] < D("9800")
    assert desk.ask("ETH/USDT")["reasons"] == ["equity_older_than_fill"]
    assert pauses(desk) == []  # a wait of seconds, never a pause of the day
    desk.feed()
    assert desk.ask("ETH/USDT")["reasons"] == ["daily_loss_limit"]
    assert pauses(desk) == ["daily_loss_limit"]


def test_an_entry_waits_for_the_equity_after_a_buy_too(desk: Practice) -> None:
    desk.buy("BTC/USDT")
    assert desk.ask("ETH/USDT")["reasons"] == ["equity_older_than_fill"]
    desk.feed()
    assert desk.ask("ETH/USDT")["decision"] == "approve"


def test_a_fill_at_the_very_time_of_the_equity_counts_as_newer(desk: Practice) -> None:
    desk.buy("BTC/USDT")
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        at = conn.execute(text("SELECT max(recorded_at) FROM practice_fills")).scalar_one()
    desk.feed(at=at)
    assert desk.ask("ETH/USDT")["reasons"] == ["equity_older_than_fill"]


def test_a_round_of_the_feed_between_the_two_reads_does_not_hide_the_fill(
    desk: Practice, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The equity read is the one from before the fill, whatever the feed commits right after."""
    desk.buy("BTC/USDT")
    real = newest_equity

    async def then_the_feed(*args: Any) -> Any:
        found = await real(*args)
        await asyncio.to_thread(desk.feed)
        return found

    monkeypatch.setattr("riskengine.app.newest_equity", then_the_feed)
    assert desk.ask("ETH/USDT")["reasons"] == ["equity_older_than_fill"]


def test_a_fill_between_the_first_decision_and_the_lock_refuses(
    desk: Practice, monkeypatch: pytest.MonkeyPatch
) -> None:
    fill = desk.buy("BTC/USDT")
    desk.feed()
    real = practice.lock
    sold: list[str] = []

    def sell() -> None:
        with desk.owner.begin() as conn:
            set_scope(conn, desk.account)
            conn.execute(
                text(
                    "INSERT INTO practice_fills (account_id, fill_ref, symbol, side, quantity,"
                    " price, fee, filled_at) VALUES (:a, 'late', 'BTC/USDT', 'sell', :q, 40000,"
                    " :q * 40, now())"
                ),
                {"a": desk.account, "q": D(fill["quantity"])},
            )

    async def after_a_sale(conn: AsyncConnection, account_id: uuid.UUID) -> None:
        if not sold:
            sold.append("late")
            await asyncio.to_thread(sell)
        await real(conn, account_id)

    monkeypatch.setattr(practice, "lock", after_a_sale)
    assert desk.ask("ETH/USDT")["reasons"] == ["equity_older_than_fill"]
    assert sold == ["late"]


def exchange_says(desk: Practice, at: datetime | None = None, **changes: Any) -> None:
    """The feed's newest answer: our rules, with ``changes`` for BTC/USDT."""
    found = published(at or datetime.now(UTC))
    found["BTC/USDT"] = replace(found["BTC/USDT"], **changes)
    desk.run(lambda conn: write_rules(conn, found), desk.feed_url)


@pytest.mark.parametrize("change", [{"step_size": D("0.0001")}, {"min_notional": None}])
def test_a_changed_order_rule_stops_the_entries_of_its_pair_only(
    desk: Practice, change: dict[str, Any]
) -> None:
    """TD-69: through the real service and the real feed role."""
    assert desk.ask()["decision"] == "approve"
    exchange_says(desk, **change)
    answer = desk.ask()
    assert (answer["decision"], answer["reasons"]) == ("refuse", ["exchange_rules_changed"])
    assert desk.ask("ETH/USDT")["decision"] == "approve"
    exchange_says(desk)
    assert desk.ask("BTC/USDT")["reasons"] != ["exchange_rules_changed"]


def test_order_rules_that_are_absent_or_old_refuse(desk: Practice) -> None:
    with desk.owner.begin() as conn:
        conn.execute(text("DELETE FROM market_rules"))
    assert desk.ask()["reasons"] == ["exchange_rules_unknown"]
    exchange_says(desk, datetime.now(UTC) - timedelta(seconds=31))
    assert desk.ask()["reasons"] == ["exchange_rules_unknown"]
    exchange_says(desk)
    assert desk.ask()["decision"] == "approve"


def test_changed_order_rules_never_keep_a_sale_out_of_the_books(desk: Practice) -> None:
    """An exit asks for no approval; its report is accepted whatever the rules say."""
    bought = desk.buy()
    exchange_says(desk, step_size=None, tick_size=None, min_qty=None, min_notional=None)
    before = desk.run(lambda conn: practice.read_balances(conn, desk.account))
    sale = bought | {"fill_ref": "sale", "client_order_id": None, "side": "sell"}
    assert desk.report(**sale) == (200, {"recorded": True, "result": "recorded"})
    after = desk.run(lambda conn: practice.read_balances(conn, desk.account))
    held = [{b.asset: b.total for b in found}.get("BTC", D(0)) for found in (before, after)]
    assert held[0] > 0 == held[1]
