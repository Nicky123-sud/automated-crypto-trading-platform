"""Migration 0023 and the weekly ledger job against a real database (S4-13 Part A, #71).

The exchange is a fake; nothing is sent anywhere. Each test runs in a transaction that is rolled
back, acting as ``trading_app`` or ``api_app`` (never the superuser, unless the test is about it).
"""

from __future__ import annotations

import itertools
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from engine.execution.client import ExchangeTrade, OutcomeUnknownError
from engine.ledger import store, weekly
from engine.ledger.sweep import RatioError
from sqlalchemy import Connection, create_engine, text

from .test_invitations import add_account, add_user
from .test_orders import act_as, an_account, one
from .test_reconciliation import T0, FakeExchange, halt_of, not_halted, raises

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

D = Decimal
HALF: Callable[[], Decimal | None] = lambda: D("0.5")  # noqa: E731 - an illustrative ratio, tests only
CONFIRM = (
    "SELECT result, instructed, difference FROM sweep_confirm(CAST(:u AS uuid),"
    " CAST(:a AS uuid), :i, CAST(:m AS numeric))"
)
_ids = itertools.count(1)


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


@dataclass
class Exchange(FakeExchange):
    locked: Decimal = Decimal(0)  # USDT held by open orders
    free_unreadable: bool = False

    def free_balance(self, asset: str) -> Decimal:
        if self.free_unreadable:
            raise OutcomeUnknownError("down")
        return self.balances_now.get(asset, D(0)) - (self.locked if asset == "USDT" else D(0))


def trade(  # noqa: PLR0913, PLR0917 - one filled order: on the exchange and in our rows
    conn: Connection,
    account: str,
    exchange: Exchange,
    side: str,
    quantity: str,
    price: str,
    *,
    fee: str = "0",
    fee_asset: str = "USDT",
    pair: str = "BTC/USDT",
) -> None:
    n = next(_ids)
    act_as(conn, account)
    (order_id,) = one(
        conn,
        "SELECT order_create(CAST(:a AS uuid), 'binance-spot-testnet', :c, 'platform', 's', :p,"
        " :s, 'market', CAST(:q AS numeric), NULL)",
        a=account,
        c=f"LEDGER{n}",
        p=pair,
        s=side,
        q=quantity,
    )
    one(
        conn,
        "SELECT order_transition(CAST(:a AS uuid), :o, 'submitted', :x, 'test')",
        a=account,
        o=order_id,
        x=f"X{n}",
    )
    one(
        conn,
        "SELECT fill_record(CAST(:a AS uuid), :o, :t, CAST(:q AS numeric), CAST(:p AS numeric),"
        " CAST(:f AS numeric), :fa, :at)",
        a=account,
        o=order_id,
        t=f"T{n}",
        q=quantity,
        p=price,
        f=fee,
        fa=fee_asset,
        at=T0 - timedelta(hours=1),
    )
    held, base = exchange.balances_now, pair.split("/", maxsplit=1)[0]
    sign = 1 if side == "buy" else -1
    held[base] = held.get(base, D(0)) + sign * D(quantity)
    held["USDT"] -= sign * D(quantity) * D(price)
    held[fee_asset] = held.get(fee_asset, D(0)) - D(fee)


def job(
    conn: Connection,
    account: str,
    exchange: Exchange,
    ratio: Callable[[], Decimal | None] = HALF,
    *,
    at: datetime = T0,
    **more: object,
) -> weekly.Weekly:
    act_as(conn, account)
    clock = iter(at + timedelta(seconds=i) for i in range(200))
    return weekly.run_weekly(
        conn,
        account,
        exchange,
        source="testnet",
        clock=lambda: next(clock),
        ratio=ratio,
        commit=lambda: None,
        **{"wait": lambda: None, **more},  # type: ignore[arg-type]
    )


def ledger(conn: Connection, account: str) -> list[tuple[str, Decimal, str]]:
    act_as(conn, account)
    return [(e.entry_type, e.amount, e.currency) for e in store.entries(conn, account)]


def warnings(conn: Connection, account: str) -> list[tuple[str, str]]:
    conn.execute(text("RESET ROLE"))
    rows = conn.execute(
        text(
            "SELECT event_type, details->>'reason' AS reason FROM risk_events"
            " WHERE account_id = :a AND severity = 'warning' ORDER BY id"
        ),
        {"a": account},
    ).all()
    return [(r.event_type, r.reason) for r in rows]


def opened(conn: Connection, usdt: str = "1000") -> tuple[str, Exchange]:
    """An account whose first run confirmed its opening balances."""
    conn.execute(text("RESET ROLE"))
    account = an_account(conn)
    not_halted(conn, account)
    exchange = Exchange(balances_now={"USDT": D(usdt)})
    assert job(conn, account, exchange).reason == "no_opening"
    return account, exchange


def won(conn: Connection) -> tuple[str, Exchange]:
    """Buy 1 at 100 (fee 0.1), sell it at 120 (fee 0.12): realised 19.78."""
    account, exchange = opened(conn)
    trade(conn, account, exchange, "buy", "1", "100", fee="0.1")
    trade(conn, account, exchange, "sell", "1", "120", fee="0.12")
    return account, exchange


# Postings and the balance check ------------------------------------------------------------------


def test_fills_are_posted_once_and_the_balances_agree(conn: Connection) -> None:
    account, exchange = won(conn)
    out = job(conn, account, exchange)
    assert (out.run.outcome, out.reason, out.amount) == ("clean", "instructed", D("9.89"))
    expected = [
        ("fee", D("-0.1"), "USDT"),
        ("realised_pnl", D("19.78"), "USDT"),
        ("fee", D("-0.12"), "USDT"),
        ("sweep_instruction", D("9.89"), "USDT"),
    ]
    assert ledger(conn, account) == expected
    again = job(conn, account, exchange)
    assert (again.reason, again.amount) == ("already_instructed", None)
    assert ledger(conn, account) == expected  # a rerun posts nothing


def test_base_and_third_asset_fees_keep_the_balances_equal(conn: Connection) -> None:
    account, exchange = opened(conn)
    exchange.balances_now["BNB"] = D(0)
    trade(conn, account, exchange, "buy", "2", "10", pair="BNB/USDT")
    trade(conn, account, exchange, "buy", "1", "100", fee="0.001", fee_asset="BTC")
    trade(conn, account, exchange, "sell", "0.5", "130", fee="0.01", fee_asset="BNB")
    out = job(conn, account, exchange, rate=lambda asset, at: D(10))
    assert out.run.outcome == "clean"
    assert halt_of(conn, account)[0] is False


def test_a_ledger_to_balance_difference_raises_l2_for_that_account_only(conn: Connection) -> None:
    account, exchange = won(conn)
    other, _ = opened(conn)
    assert job(conn, account, exchange).run.outcome == "clean"
    # A row nobody can explain: the reconciler itself agrees with the exchange, the ledger does not.
    act_as(conn, account)
    store.insert(conn, account, "deposit", D(5), "USDT", "probe:1", {})
    out = job(conn, account, exchange, at=T0 + timedelta(days=7))
    assert (out.run.outcome, out.amount, out.reason) == (
        "unexplained",
        None,
        "reconciliation_unexplained",
    )
    act_as(conn, account)
    (differences,) = one(
        conn, "SELECT differences FROM reconciliation_runs WHERE id = :i", i=out.run.run_id
    )
    assert isinstance(differences, list)
    assert [(d["kind"], d["subject"], D(d["difference"])) for d in differences] == [
        ("ledger_difference", "USDT", D(-5))
    ]
    assert halt_of(conn, account) == (True, "L2", "reconciler")
    assert halt_of(conn, other)[0] is False


@pytest.mark.parametrize("ledger_is_off", [True, False])
def test_g1_an_unconfirmed_difference_instructs_nothing(
    conn: Connection, ledger_is_off: bool
) -> None:
    """The first pass sees a trade we have not recorded, so the ledger is first compared on the
    second, where a difference is only ``unconfirmed`` (an "explained" run)."""
    account, exchange = won(conn)
    assert job(conn, account, exchange, lambda: None).run.outcome == "clean"
    act_as(conn, account)
    if ledger_is_off:
        store.insert(conn, account, "deposit", D(5), "USDT", "probe:1", {})
    (order_id,) = one(
        conn, "SELECT exchange_order_id FROM orders WHERE account_id = :a LIMIT 1", a=account
    )
    late = ExchangeTrade("BTC/USDT", "LATE", str(order_id), T0 - timedelta(minutes=5))

    def reread() -> None:
        exchange.trades_now = {}
        if not ledger_is_off:  # the other way: the balance itself moves between the passes
            exchange.balances_now["USDT"] += 7

    exchange.trades_now = {"BTC/USDT": [late]}
    week = T0 + timedelta(days=7)
    out = job(conn, account, exchange, at=week, wait=reread)
    assert (out.run.outcome, out.amount) == ("explained", None)
    assert out.reason == "reconciliation_unconfirmed"
    assert "sweep_instruction" not in {e[0] for e in ledger(conn, account)}
    # The next run decides: the difference is real, so it halts and still instructs nothing.
    again = job(conn, account, exchange, at=week + timedelta(minutes=5))
    assert (again.run.outcome, again.amount) == ("unexplained", None)
    assert halt_of(conn, account) == (True, "L2", "reconciler")


def test_an_accepted_rounding_is_posted_as_an_adjustment(conn: Connection) -> None:
    account, exchange = opened(conn)
    exchange.balances_now["USDT"] += D("0.00000001")
    assert job(conn, account, exchange).run.outcome == "explained"
    assert job(conn, account, exchange).run.outcome == "clean"
    assert ledger(conn, account) == [("reconciliation_adjustment", D("1E-8"), "USDT")]


def test_a_reversal_is_a_new_row_and_happens_once(conn: Connection) -> None:
    account, exchange = won(conn)
    job(conn, account, exchange, lambda: None)
    before = ledger(conn, account)
    act_as(conn, account)
    pnl = next(e for e in store.entries(conn, account) if e.entry_type == "realised_pnl")
    assert store.reverse(conn, account, pnl.id, "test") is not None
    assert store.reverse(conn, account, pnl.id, "test") is None
    assert ledger(conn, account) == [*before, ("reversal", D("-19.78"), "USDT")]
    # The reversal counts as P&L taken back: the ledger no longer matches the exchange.
    assert job(conn, account, exchange, at=T0 + timedelta(days=7)).run.outcome == "unexplained"
    act_as(conn, account)
    with pytest.raises(ValueError, match="only a posting"):
        store.reverse(conn, account, store.entries(conn, account)[-1].id, "test")
    with pytest.raises(LookupError):
        store.reverse(conn, account, 10**9, "test")


def test_coins_with_no_known_cost_or_fee_block_the_postings(conn: Connection) -> None:
    account = an_account(conn)
    not_halted(conn, account)
    exchange = Exchange(balances_now={"USDT": D(1000), "BTC": D(1)})
    job(conn, account, exchange)
    trade(conn, account, exchange, "sell", "1", "100")  # it was there before the platform
    out = job(conn, account, exchange)
    assert (out.reason, out.amount) == ("unknown_cost", None)
    assert ledger(conn, account) == []  # no invented profit
    assert warnings(conn, account) == [("ledger_blocked", "unknown_cost")]


def test_a_posted_row_that_no_longer_matches_its_fill_blocks(conn: Connection) -> None:
    account, exchange = won(conn)
    job(conn, account, exchange, lambda: None)
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("UPDATE capital_ledger SET amount = 999 WHERE account_id = :a AND amount > 0"),
        {"a": account},
    )
    assert job(conn, account, exchange).reason == "posting_changed"


# The instruction ---------------------------------------------------------------------------------


def test_o1_undecided_warns_and_instructs_nothing(conn: Connection) -> None:
    account, exchange = won(conn)
    act_as(conn, account)
    out = weekly.run_weekly(  # the repository's own configuration: no ratio is set
        conn,
        account,
        exchange,
        source="testnet",
        clock=lambda: T0,
        commit=lambda: None,
        wait=lambda: None,
    )
    assert (out.reason, out.amount) == ("O1 undecided", None)
    assert warnings(conn, account) == [("sweep_not_instructed", "O1 undecided")]
    assert "sweep_instruction" not in {e[0] for e in ledger(conn, account)}


def test_a_refused_ratio_instructs_nothing(conn: Connection) -> None:
    account, exchange = won(conn)

    def refused() -> Decimal | None:
        raise RatioError("no")

    assert job(conn, account, exchange, refused).amount is None
    assert warnings(conn, account) == [
        ("sweep_not_instructed", "profit_split_ratio outside (0, 1]")
    ]


def test_only_free_usdt_counts(conn: Connection) -> None:
    account, exchange = won(conn)
    exchange.locked = exchange.balances_now["USDT"] - D("3.219")  # the rest is in open orders
    assert job(conn, account, exchange).amount == D("3.21")


def test_an_open_position_is_never_profit(conn: Connection) -> None:
    account, exchange = opened(conn)
    trade(conn, account, exchange, "buy", "1", "100")  # worth more or less now: not realised
    assert job(conn, account, exchange).reason == "nothing_to_sweep"
    trade(conn, account, exchange, "sell", "1", "90")  # a loss
    assert job(conn, account, exchange).reason == "nothing_to_sweep"


@pytest.mark.parametrize("what", ["down", "free_unreadable"])
def test_an_unreadable_exchange_instructs_nothing(conn: Connection, what: str) -> None:
    account, exchange = won(conn)
    setattr(exchange, what, True)
    assert job(conn, account, exchange).amount is None
    assert "sweep_instruction" not in {e[0] for e in ledger(conn, account)}


# The owner's confirmation ------------------------------------------------------------------------


def as_user(conn: Connection, user: object, account: str) -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("SELECT set_config('app.user_id', :u, true), set_config('app.account_id', :a, true)"),
        {"u": str(user), "a": account},
    )
    conn.execute(text("SET LOCAL ROLE api_app"))


def owner_of(conn: Connection, account: str) -> object:
    conn.execute(text("RESET ROLE"))
    (user,) = one(
        conn,
        "SELECT user_id FROM account_memberships WHERE account_id = :a AND role = 'account_owner'",
        a=account,
    )
    return user


def instructed(conn: Connection) -> tuple[str, Exchange, int]:
    account, exchange = won(conn)
    entry = job(conn, account, exchange).entry_id
    assert entry is not None
    return account, exchange, entry


def test_the_owner_confirms_once_and_the_difference_shows(conn: Connection) -> None:
    account, exchange, entry = instructed(conn)
    user = owner_of(conn, account)
    as_user(conn, user, account)
    assert one(conn, CONFIRM, u=user, a=account, i=entry, m="9") == (
        "confirmed",
        D("9.89"),
        D("-0.89"),
    )
    assert one(conn, CONFIRM, u=user, a=account, i=entry, m="9")[0] == "already_confirmed"
    row = one(conn, "SELECT id, instructed, moved, source FROM sweep_instructions()")
    assert row == (entry, D("9.89"), D(9), "testnet")
    assert ledger(conn, account)[-1] == ("sweep_confirmed", D(-9), "USDT")
    conn.execute(text("RESET ROLE"))
    (details,) = one(
        conn,
        "SELECT details FROM audit_log WHERE account_id = :a"
        " AND action = 'capital.sweep.confirmed'",
        a=account,
    )
    assert details == {
        "instruction_id": entry,
        "instructed": "9.890000000000000000",
        "moved": "9",
        "difference": "-0.890000000000000000",
    }
    # The swept profit is not instructed again; only what was earned since.
    exchange.balances_now["USDT"] -= 9
    act_as(conn, account)
    entries = store.entries(conn, account)
    assert weekly._profit(entries, weekly._swept_through(entries)) == 0


def test_an_unconfirmed_instruction_is_replaced_and_then_refused(conn: Connection) -> None:
    account, exchange, entry = instructed(conn)
    trade(conn, account, exchange, "buy", "1", "100")
    trade(conn, account, exchange, "sell", "1", "110")
    later = job(conn, account, exchange, at=T0 + timedelta(days=7))
    assert later.amount == D("14.89")  # both weeks' profit: nothing was confirmed as moved
    user = owner_of(conn, account)
    as_user(conn, user, account)
    assert one(conn, CONFIRM, u=user, a=account, i=entry, m="9")[0] == "superseded"
    assert one(conn, CONFIRM, u=user, a=account, i=later.entry_id, m="14.89")[0] == "confirmed"


def test_only_the_accounts_own_owner_confirms(conn: Connection) -> None:
    account, _, entry = instructed(conn)
    conn.execute(text("RESET ROLE"))
    stranger, _ = add_user(conn)
    theirs = str(add_account(conn, stranger))
    as_user(conn, stranger, account)
    raises(conn, "account owner only", CONFIRM, u=stranger, a=account, i=entry, m="9")
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :u, 'viewer')"
        ),
        {"a": account, "u": stranger},
    )
    as_user(conn, stranger, account)
    raises(conn, "account owner only", CONFIRM, u=stranger, a=account, i=entry, m="9")
    owner = owner_of(conn, account)
    raises(conn, "session user", CONFIRM, u=owner, a=account, i=entry, m="9")
    # Another account's owner, in their own session, neither sees nor confirms it.
    as_user(conn, stranger, theirs)
    assert one(conn, CONFIRM, u=stranger, a=theirs, i=entry, m="9")[0] == "not_found"
    assert one(conn, "SELECT count(*) FROM sweep_instructions()") == (0,)
    raises(conn, "session user", CONFIRM, u=stranger, a=account, i=entry, m="9")


@pytest.mark.parametrize("moved", ["0", "-1", "NaN", "Infinity"])
def test_the_amount_moved_must_be_a_positive_number(conn: Connection, moved: str) -> None:
    account, _, entry = instructed(conn)
    user = owner_of(conn, account)
    as_user(conn, user, account)
    raises(conn, "above zero", CONFIRM, u=user, a=account, i=entry, m=moved)


def test_the_trading_role_cannot_confirm_change_or_repeat_a_row(conn: Connection) -> None:
    account, _, entry = instructed(conn)
    act_as(conn, account)
    insert = (
        "INSERT INTO capital_ledger (account_id, entry_type, amount, currency, reference)"
        " VALUES (:a, :t, -9, 'USDT', :r)"
    )
    raises(conn, "row-level security", insert, a=account, t="sweep_confirmed", r="x")
    raises(
        conn,
        "duplicate key",
        insert,
        a=account,
        t="fee",
        r=one(conn, "SELECT reference FROM capital_ledger WHERE entry_type = 'fee' LIMIT 1")[0],
    )
    raises(conn, "permission denied", "UPDATE capital_ledger SET amount = 0")
    raises(conn, "permission denied", "DELETE FROM capital_ledger")
    raises(conn, "permission denied", CONFIRM, u=account, a=account, i=entry, m="9")
    act_as(conn, account, "api_app")
    raises(conn, "permission denied", "SELECT 1 FROM capital_ledger")


def test_the_functions_run_with_a_pinned_search_path(conn: Connection) -> None:
    rows = conn.execute(
        text(
            "SELECT prosecdef, proconfig FROM pg_proc"
            " WHERE proname IN ('sweep_confirm', 'sweep_instructions')"
        )
    ).all()
    assert [tuple(r) for r in rows] == [(True, ["search_path=pg_catalog, public"])] * 2
