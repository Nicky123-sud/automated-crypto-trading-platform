"""Part-filled orders, every refusal, and proof that each check matters (S7-09, #335).

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:<port>/<throwaway db> \\
    uv run --locked python risk/e2e/practice_refusals.py

The real risk service, practice feed and PostgreSQL on ``practice_run``'s made-up market. No bot
runs: this script reports through the bot's own signed client, because the pinned Freqtrade never
fills a dry-run order in part (an order there is filled whole or not at all).

Every case has a new practice account. Each then runs a second time with one safety check switched
off (:data:`MUTATIONS`) and must fail there: a case that still passes would prove nothing. Exit
code 0 only if every case passed and every switched-off check was noticed.
"""

from __future__ import annotations

import itertools
import json
import os
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from engine.strategy.risk_client import EntryRequest, RiskDecision  # noqa: E402
from engine.strategy.risk_http import (  # noqa: E402
    APPROVALS_PATH,
    FilledOrder,
    HttpRiskClient,
    PlacedOrder,
    approval_body,
)
from practice_app import BREAKS  # noqa: E402
from practice_bot import STRATEGY  # noqa: E402
from practice_cases import Cases  # noqa: E402
from practice_run import CAPITAL, Run, say  # noqa: E402
from sqlalchemy import text  # noqa: E402

D = Decimal
PRICES: Final = {"BTCUSDT": D("50000"), "ETHUSDT": D("2000"), "BNBUSDT": D("500")}
SERVICE_WORD: Final = "PRACTICE_BREAK"

# One database check each, as (function, its text, the text without the check).
IN_DATABASE: Final = {
    "part_fill": (
        "practice_closed_state",
        ">= practice_closed_state.quantity",
        "> 0",
    ),
    "filled_quantity": (
        "practice_fill_record",
        "already + practice_fill_record.quantity > approval.quantity",
        "FALSE",
    ),
    "order_reuse": (
        "practice_order_record",
        "AND o.approval_id = approval.id",
        "AND FALSE",
    ),
    "oversell": (
        "practice_fill_record",
        "ELSIF practice_fill_record.quantity\n          > (",
        "ELSIF practice_fill_record.quantity\n          > 1000000 + (",
    ),
}


class Refusals(Run):
    has_bot = False

    def __init__(self, owner_url: str) -> None:
        super().__init__(owner_url)
        self.numbers = itertools.count(1)
        self.missed: list[str] = []  # the failed checks of the present case
        self.steps: dict[str, tuple[Callable[[], None], tuple[str, ...]]] = {
            "an entry and an exit filled in parts": (self.in_parts, ("part_fill",)),
            "more than is held cannot be sold": (self.oversold, ("oversell",)),
            "above 0.5% risk": (self.above_the_risk, ("size", "filled_quantity")),
            "over the 30% pair cap": (self.pair_cap, ("pair_cap",)),
            "over the 60% total cap": (self.total_cap, ("total_cap",)),
            "at the 2% daily loss": (self.daily_loss, ("daily_loss",)),
            "at the 10% floor": (self.floor, ("floor",)),
            "above the account's own risk": (self.own_risk, ("own_risk",)),
            "at the account's own daily loss": (self.own_daily_loss, ("own_daily_loss",)),
            "at the account's own drawdown": (self.own_floor, ("own_floor",)),
            "a stale price": (self.stale_price, ("stale_price",)),
            "halted": (self.halted, ("halt",)),
            "a repeated request": (self.repeated_request, ("request_reuse",)),
            "a second order on one approval": (self.second_order, ("order_reuse",)),
        }
        mutations = [m for _, found in self.steps.values() for m in found]
        if sorted(mutations) != sorted(BREAKS.keys() | IN_DATABASE.keys()):
            raise SystemExit("every check must be switched off exactly once")
        self.cases = Cases(self, self.steps)
        self.noticed = Cases(self, (f"{m} switched off is noticed" for m in mutations))

    # The accounts ---------------------------------------------------------------------------

    def scenario(self) -> None:
        self.risk_answers()
        for name, (case, _) in self.steps.items():
            say(f"\n{name}")
            with self.cases.case(name):
                self.new_account()
                case()
        for case, mutations in self.steps.values():
            for mutation in mutations:
                self.must_notice(mutation, case)

    def new_account(self) -> None:
        """A new account on the approved configuration, with the feed on it."""
        self.stop("feed")
        self.market.prices = dict(PRICES)
        self.account = uuid.uuid4()
        self.open_account()
        self.approve("1")
        self.two_days_pass()
        self.practice_feed()
        self.current_equity()

    def check(self, what: str, ok: bool, detail: object = "") -> None:
        super().check(what, ok, detail)
        if not ok:
            self.missed.append(what)

    def current_equity(self) -> None:
        self.wait("equity is the books at the market", self.equity_is_current, 40)

    def must_notice(self, mutation: str, case: Callable[[], None]) -> None:
        name = f"{mutation} switched off is noticed"
        say(f"\n{name}: at least one FAIL must follow")
        with self.noticed.case(name), self.switched_off(mutation):
            self.new_account()
            before, self.missed = self.failed, []
            case()
            self.failed = before
            self.check("the run failed without this check", bool(self.missed), self.missed)

    @contextmanager
    def switched_off(self, mutation: str) -> Iterator[None]:
        """The risk service, or a function in the throwaway database, without one check."""
        if mutation not in IN_DATABASE:
            os.environ[SERVICE_WORD] = mutation
            self.restart_risk()
            yield
            del os.environ[SERVICE_WORD]
            self.restart_risk()
            return
        function, check, without = IN_DATABASE[mutation]
        definition = self.definition(function)
        if definition.count(check) != 1:
            raise SystemExit(f"the check to switch off is not in {function}")
        self.define(definition.replace(check, without))
        yield
        self.define(definition)
        if self.definition(function) != definition:
            raise SystemExit(f"{function} is not as it was")

    def definition(self, name: str) -> str:
        found = self.rows("SELECT pg_get_functiondef(oid) FROM pg_proc WHERE proname = :f", f=name)
        return str(found[0][0])

    def define(self, function: str) -> None:
        with self.db.begin() as conn:
            conn.exec_driver_sql(function.replace("%", "%%"))

    def restart_risk(self) -> None:
        self.stop("risk")
        self.risk_service()
        self.risk_answers()

    def risk_answers(self) -> None:
        self.wait("the risk service answers", lambda: self.client().configurations() is not None)

    # What a bot would do --------------------------------------------------------------------

    def ask(self, client: HttpRiskClient, pair: str, stop: str) -> RiskDecision:
        """An approval at the present price, with the stop at this fraction of it."""
        price = self.price(pair)
        at = datetime.now(UTC)
        self.asked.add(price * D(stop))
        return client.size(
            EntryRequest(pair, price, price * D(stop), D(0), D("0.001"), D(CAPITAL), at)
        )

    def price(self, pair: str) -> Decimal:
        return self.market.prices[pair.replace("/", "")]

    def reasons(self) -> list[str]:
        """Of the newest decision on record."""
        found = self.rows(
            "SELECT reasons FROM risk_approvals WHERE account_id = :a"
            " ORDER BY decided_at DESC LIMIT 1"
        )
        return list(found[0][0])

    def refused(self, what: str, decision: RiskDecision, reason: str) -> None:
        self.check(what, not decision.approved and self.reasons() == [reason], self.reasons())

    def entry(self, client: HttpRiskClient, pair: str, stop: str = "0.982") -> PlacedOrder:
        """An approved entry, as the bot would place it."""
        decision = self.ask(client, pair, stop)
        if not decision.approved or decision.quantity is None:
            raise SystemExit(f"an entry that must be possible was refused: {decision.reason}")
        return self.order(pair, "buy", decision.quantity, decision.client_order_id)

    def order(
        self, pair: str, side: str, quantity: Decimal, client_order_id: str | None = None
    ) -> PlacedOrder:
        return PlacedOrder(
            f"case-{next(self.numbers)}",
            client_order_id,
            pair,
            side,
            "limit",
            quantity,
            self.price(pair),
            datetime.now(UTC),
        )

    def fill(self, client: HttpRiskClient, order: PlacedOrder, quantity: Decimal) -> bool:
        """The order has closed with this much of it filled."""
        price = self.price(order.pair)
        return client.report_fill(FilledOrder(order, quantity, price, datetime.now(UTC)))

    def hold(self, client: HttpRiskClient, pair: str) -> Decimal:
        """Buy one approved position; its quantity."""
        order = self.entry(client, pair)
        self.check(f"{pair} is bought", self.fill(client, order, order.quantity))
        self.current_equity()
        return order.quantity

    def state(self, order: PlacedOrder) -> str:
        found = self.rows(
            "SELECT state FROM practice_orders WHERE account_id = :a AND order_ref = :r",
            r=order.order_ref,
        )
        return str(found[0][0]) if found else "unknown"

    def halt_reasons(self) -> list[str]:
        return [
            r[0]
            for r in self.rows("SELECT reason FROM halt_state WHERE account_id = :a AND halted")
        ]

    # The cases ------------------------------------------------------------------------------

    def in_parts(self) -> None:
        client = self.client()
        order = self.entry(client, "BTC/USDT")
        step = D("0.00001")
        part = (order.quantity * D("0.4")).quantize(step)
        listed = client.report_open_orders([order], datetime.now(UTC))
        self.check("the entry is on record as waiting", listed and self.state(order) == "submitted")
        self.refused(
            "while it waits, its whole size counts for the pair's cap",
            self.ask(client, "BTC/USDT", "0.965"),
            "exposure_cap_pair",
        )
        self.check("40% of it fills and the rest is cancelled", self.fill(client, order, part))
        self.check("the order is not called filled", self.state(order) == "cancelled")
        self.check("the books hold the filled part only", self.balances()["BTC"] == part)
        paid = part * self.price("BTC/USDT") * D("1.001")
        self.check("and paid for that part, fee included", self.cash_is(CAPITAL - paid))
        self.check("the same report again changes nothing", self.fill(client, order, part))
        self.check("it is on record once", len(self.fills()) == 1, self.fills())
        self.current_equity()
        self.check(
            "the room of the unfilled part is free again",
            self.ask(client, "BTC/USDT", "0.965").approved,
        )
        first = self.order("BTC/USDT", "sell", part)
        sold = (part * D("0.6")).quantize(step)
        self.check("60% of the exit fills", self.fill(client, first, sold))
        self.check("the rest is still held", self.balances()["BTC"] == part - sold)
        rest = self.order("BTC/USDT", "sell", part - sold)
        self.check("a second exit sells the rest", self.fill(client, rest, part - sold))
        self.check("both ends as they were", self.state(first) == "cancelled")
        self.check("the second is filled whole", self.state(rest) == "filled")
        got = part * self.price("BTC/USDT") * D("0.999")
        self.check("nothing is held, the cash is exact", self.cash_is(CAPITAL - paid + got))
        self.check("no coin is left", self.balances()["BTC"] == 0)
        self.check("nothing is halted", not self.halt_reasons(), self.halt_reasons())

    def cash_is(self, expected: Decimal) -> bool:
        return self.balances()["USDT"] == expected

    def oversold(self) -> None:
        client = self.client()
        held = self.hold(client, "BTC/USDT")
        order = self.order("BTC/USDT", "sell", held * 2)
        self.check("selling twice what is held is refused", not self.fill(client, order, held * 2))
        self.check("the books keep the position", self.balances()["BTC"] == held)
        self.check("the account is halted", len(self.halt_reasons()) == 1, self.halt_reasons())

    def above_the_risk(self) -> None:
        client = self.client()
        order = self.entry(client, "BTC/USDT", "0.955")
        risked = self.rows("SELECT max(risk_amount) FROM risk_approvals WHERE account_id = :a")
        self.check("an entry is sized to risk at most 0.5%", risked[0][0] <= CAPITAL * D("0.005"))
        more = order.quantity + D("0.00001")
        self.check("one step more than approved is refused", not self.fill(client, order, more))
        self.check("nothing entered the books", not self.fills())
        self.check("the account is halted", len(self.halt_reasons()) == 1, self.halt_reasons())

    def pair_cap(self) -> None:
        client = self.client()
        self.hold(client, "BTC/USDT")
        again = self.ask(client, "BTC/USDT", "0.98")
        self.refused("a second BTC entry is refused", again, "exposure_cap_pair")

    def total_cap(self) -> None:
        client = self.client()
        self.hold(client, "BTC/USDT")
        self.hold(client, "ETH/USDT")
        third = self.ask(client, "BNB/USDT", "0.98")
        self.refused("a third pair is refused", third, "exposure_cap_total")

    def crash(self, client: HttpRiskClient) -> None:
        """A gap far below the stop: the held position loses more than 10% of the capital."""
        self.hold(client, "BTC/USDT")
        self.market.prices["BTCUSDT"] = D("28000")
        self.current_equity()
        self.check("equity is below the floor", self.equity() < CAPITAL * D("0.9"), self.equity())

    def daily_loss(self) -> None:
        client = self.client()
        self.crash(client)
        entry = self.ask(client, "ETH/USDT", "0.95")
        self.refused("the day's loss refuses an entry", entry, "daily_loss_limit")

    def floor(self) -> None:
        """The loss was yesterday's: today starts below the floor, so only the floor refuses."""
        client = self.client()
        self.crash(client)
        self.rows(
            "UPDATE equity_snapshots SET taken_at = taken_at - interval '1 day',"
            " trading_day = trading_day - 1 WHERE account_id = :a AND kind = 'start_of_day'"
        )
        today = "SELECT 1 FROM equity_snapshots WHERE account_id = :a AND kind = 'start_of_day'"
        self.wait("a new day starts", lambda: len(self.rows(today)) == 2, 30)
        # It started now; the feed of a real day is there at midnight.
        self.rows(
            "UPDATE equity_snapshots SET lateness = interval '1 second',"
            " taken_at = trading_day::timestamp AT TIME ZONE 'UTC' + interval '1 second'"
            " WHERE account_id = :a AND kind = 'start_of_day'"
        )
        entry = self.ask(client, "ETH/USDT", "0.95")
        self.refused("equity at the floor refuses an entry", entry, "capital_floor_breached")

    def choose(self, risk: str, daily_loss: str, drawdown: str) -> None:
        """The account's own limits, through the database's own function (in use through the API
        with a security key)."""
        with self.db.begin() as conn:
            conn.execute(
                text(
                    "SELECT set_config('app.user_id', :u, true),"
                    " set_config('app.account_id', :a, true)"
                ),
                {"a": str(self.account), "u": str(self.user)},
            )
            result = conn.execute(
                text(
                    "SELECT result FROM account_risk_limits_set(:u, :a, :r, :d, :m,"
                    " repeat('0', 64))"
                ),
                {"u": self.user, "a": self.account}
                | {"r": D(risk), "d": D(daily_loss), "m": D(drawdown)},
            ).scalar_one()
        self.check("the stricter limits are in force at once", result == "set", result)

    def own_risk(self) -> None:
        client = self.client()
        whole = self.ask(client, "BTC/USDT", "0.965")
        self.choose("0.002", "0.02", "0.10")
        smaller = self.ask(client, "BTC/USDT", "0.965")
        sizes = (smaller.quantity, whole.quantity)
        both = smaller.approved and whole.approved
        self.check("both are approved", both, (smaller.reason, whole.reason))
        self.check("the second is smaller", D(sizes[0] or 0) < D(sizes[1] or 0), sizes)
        risked = self.rows(
            "SELECT risk_amount FROM risk_approvals WHERE account_id = :a"
            " ORDER BY decided_at DESC LIMIT 1"
        )[0][0]
        self.check(
            "it risks at most 0.2%", risked is not None and risked <= CAPITAL * D("0.002"), risked
        )

    def small_loss(self, client: HttpRiskClient) -> None:
        """A loss that no limit of the platform minds."""
        self.hold(client, "BTC/USDT")
        self.market.prices["BTCUSDT"] = D("48000")
        self.current_equity()
        lost = 1 - self.equity() / CAPITAL
        self.check("between 0.5% and 2% is lost", D("0.005") < lost < D("0.02"), lost)
        allowed = self.ask(client, "ETH/USDT", "0.95")
        self.check("the platform's limits allow an entry", allowed.approved, allowed.reason)

    def own_daily_loss(self) -> None:
        client = self.client()
        self.small_loss(client)
        self.choose("0.005", "0.005", "0.10")
        entry = self.ask(client, "ETH/USDT", "0.95")
        self.refused("the account's own daily loss refuses it", entry, "daily_loss_limit")

    def own_floor(self) -> None:
        client = self.client()
        self.small_loss(client)
        self.choose("0.005", "0.02", "0.005")
        entry = self.ask(client, "ETH/USDT", "0.95")
        self.refused("the account's own drawdown refuses it", entry, "capital_floor_breached")

    def stale_price(self) -> None:
        """The feed dies: its last order rules and its last price are too old before its last
        equity is. The rules refuse first; with fresh rules (TD-69) the old price still does."""
        client = self.client()
        self.hold(client, "BTC/USDT")
        self.stop("feed")
        time.sleep(32)
        entry = self.ask(client, "ETH/USDT", "0.982")
        self.refused("the exchange's order rules are too old", entry, "exchange_rules_unknown")
        self.rows("UPDATE market_rules SET seen_at = now()")
        entry = self.ask(client, "ETH/USDT", "0.982")
        self.practice_feed()
        self.refused("a held pair's price is too old", entry, "exposure_unknown")

    def halted(self) -> None:
        client = self.client()
        self.rows("SELECT halt_apply(:a, 'L2', 'end-to-end check', 'practice e2e', NULL)")
        entry = self.ask(client, "BTC/USDT", "0.982")
        self.refused("a halted account's entry is refused", entry, "account_halt:L2")

    def repeated_request(self) -> None:
        client, name = self.client(), str(uuid.uuid4())
        price = self.price("BTC/USDT")
        at = datetime.now(UTC)

        def send(stop: str) -> dict[str, object]:
            request = EntryRequest(
                "BTC/USDT", price, price * D(stop), D(0), D("0.001"), D(CAPITAL), at
            )
            body = approval_body(
                request,
                account_id=str(self.account),
                strategy=STRATEGY,
                config_version=str(self.version),
                request_id=name,
                code_sha256=self.code,
            )
            answer = client._post(APPROVALS_PATH, body or b"")
            return {} if isinstance(answer, str) else dict(json.loads(answer[1]))

        first = send("0.982")
        self.check("a request is approved", first.get("decision") == "approve")
        self.check("sent again it gets the same answer", send("0.982") == first)
        self.check(
            "changed under the same id it is refused",
            (found := send("0.97")).get("reasons") == ["request_id_reuse"],
            found.get("reasons"),
        )
        count = self.rows("SELECT count(*) FROM risk_approvals WHERE account_id = :a")[0][0]
        self.check("one decision is on record", count == 1, count)

    def second_order(self) -> None:
        client = self.client()
        order = self.entry(client, "BTC/USDT")
        copy = self.order("BTC/USDT", "buy", order.quantity, order.client_order_id)
        both = client.report_open_orders([order, copy], datetime.now(UTC))
        self.check("the second order is refused", not both)
        self.check("only the first is on record", len(self.orders()) == 1, self.orders())
        self.check("the account is halted", len(self.halt_reasons()) == 1, self.halt_reasons())

    def main(self) -> int:
        code = 1
        try:
            code = super().main()
        finally:
            say(self.cases.table())
            say(self.noticed.table())
        return code or int(not (self.cases.passed() and self.noticed.passed()))


if __name__ == "__main__":
    began = time.monotonic()
    code = Refusals(os.environ["DATABASE_URL"]).main()
    say(f"({timedelta(seconds=int(time.monotonic() - began))})")
    sys.exit(code)
