"""Every service killed at every step of a practice trade (S7-09, #335).

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:<port>/<throwaway db> \\
    uv run --locked python risk/e2e/practice_recovery.py

The same processes, made-up market and test strategy as ``practice_run``. The risk service, the
practice feed, the bot and PostgreSQL are each killed (SIGKILL, no goodbye) at five steps: when
the entry signal appears, while the entry waits, while the position is held, when the exit signal
appears, and while the exit waits. The market moves while the service is dead. After each one the
trade must have gone on once: no order twice or missing, the bot and the books equal, equity at the
market, nothing halted.

PostgreSQL must run in a container on this machine that publishes the port of ``DATABASE_URL``:
that container is killed and started again. Exit code 0 only if every case ran and passed.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Final

from practice_cases import Cases
from practice_run import BOT, Run, docker, say
from sqlalchemy import make_url
from sqlalchemy.exc import OperationalError

D = Decimal
SERVICES: Final = ("risk service", "price feed", "bot", "database")
STEPS: Final = (
    "the entry signal appears",
    "the entry waits",
    "the position is held",
    "the exit signal appears",
    "the exit waits",
)
PAIR_OF: Final = dict(zip(SERVICES, ("BTC", "ETH", "BNB", "BTC"), strict=True))
DEAD_SECONDS: Final = 8  # several loops of the bot, less than any silence that halts


class Recovery(Run):
    def __init__(self, owner_url: str) -> None:
        super().__init__(owner_url)
        self.cases = Cases(self, (f"{s} killed: {step}" for s in SERVICES for step in STEPS))
        port = make_url(owner_url).port
        found = docker("ps", "--quiet", "--filter", f"publish={port}").split()
        if len(found) != 1:
            raise SystemExit(f"one container must publish the database's port {port}")
        self.database = found[0]

    def scenario(self) -> None:
        ready = "SELECT 1 FROM equity_snapshots WHERE account_id = :a AND kind = 'periodic'"
        self.wait("the feed records equity", lambda: bool(self.rows(ready)))
        self.approve("1")
        self.two_days_pass()
        self.wait("the bot runs the approved version", lambda: self.reports(1))
        for number, service in enumerate(SERVICES, start=1):
            self.trade(service, PAIR_OF[service], number)

    # Killing and starting -------------------------------------------------------------------

    def kill(self, service: str) -> None:
        if service in ("bot", "database"):
            docker("kill", "--signal", "KILL", BOT if service == "bot" else self.database)
            return
        child = self.children.pop("risk" if service == "risk service" else "feed")
        child.kill()
        child.wait(20)

    def start(self, service: str) -> None:
        if service == "risk service":
            self.risk_service()
        elif service == "price feed":
            self.feed_process()
        elif service == "bot":
            starts = self.said("Changing state to: RUNNING")
            docker("start", BOT)
            self.wait(
                "the bot runs again", lambda: self.said("Changing state to: RUNNING") > starts
            )
        else:
            docker("start", self.database)
            self.wait("the database answers again", self.database_answers)

    def database_answers(self) -> bool:
        try:
            return self.rows("SELECT 1") == [(1,)]
        except OperationalError:
            self.db.dispose()
            return False

    @contextmanager
    def dead(self, service: str) -> Iterator[None]:
        """The service is killed; the body is what happens meanwhile; then it is started."""
        self.kill(service)
        yield
        time.sleep(DEAD_SECONDS)
        self.start(service)

    def between_rounds(self, symbol: str) -> None:
        """Just after one of the bot's rounds, which come every second and take a tenth of one.

        A service must die and the price move between two rounds. If a round falls in between, the
        bot cannot read the halt state and rightly cancels the entry this case wants filled."""
        before = self.market.looked.get(symbol)
        end = time.monotonic() + 30
        while self.market.looked.get(symbol) == before:
            if time.monotonic() > end:
                raise SystemExit("the bot does not look at its order")
            time.sleep(0.02)
        time.sleep(0.4)

    # The bot's own records ------------------------------------------------------------------

    def of_bot(self, sql: str, *params: object) -> int:
        with sqlite3.connect(f"file:{self.bot_db}?mode=ro", uri=True) as conn:
            return int(conn.execute(sql, params).fetchone()[0])

    def waiting(self, pair: str, side: str) -> int:
        """The bot's own open orders of ``side``, its stops left out."""
        return self.of_bot(
            "SELECT count(*) FROM orders WHERE ft_pair = ? AND ft_order_side = ? AND ft_is_open",
            *(pair, side),
        )

    def paused(self, pair: str) -> bool:
        """Freqtrade leaves a pair alone until the candle after its exit."""
        now = datetime.now(UTC).replace(tzinfo=None).isoformat(" ")
        return bool(
            self.of_bot(
                "SELECT count(*) FROM pairlocks WHERE pair = ? AND active AND lock_end_time > ?",
                *(pair, now),
            )
        )

    # One trade ------------------------------------------------------------------------------

    def trade(self, service: str, coin: str, number: int) -> None:
        """One trade from signal to sale; ``service`` is killed once at each step."""
        pair, symbol, market = f"{coin}/USDT", f"{coin}USDT", self.market
        self.wait(f"{pair} may be traded", lambda: not self.paused(pair), 330)
        step = iter(STEPS)
        done = {"buy": number - 1, "sell": number - 1}  # filled orders, all pairs
        meanwhile = service != "bot"  # the bot trades on while another service is dead

        with self.step(service, next(step)):
            with self.dead(service):
                market.signals.add(symbol)
            self.wait("one entry is placed", lambda: self.waiting(pair, "buy") == 1)
            market.signals.clear()
            self.settled(done, waiting=1)

        with self.step(service, next(step)):
            self.between_rounds(symbol)
            with self.dead(service):
                market.prices[symbol] -= D("0.01")
                if meanwhile:
                    self.wait("the bot fills it", lambda: self.waiting(pair, "buy") == 0)
            done["buy"] += 1
            self.settled(done, waiting=1)  # the position's stop

        with self.step(service, next(step)):
            with self.dead(service):
                market.prices[symbol] -= D("0.50")  # on the pair's price tick, above the stop
            self.settled(done, waiting=1)

        with self.step(service, next(step)):
            with self.dead(service):
                market.leaving.add(symbol)
                if meanwhile:
                    self.wait("the exit is placed", lambda: self.waiting(pair, "sell") == 1)
            self.wait("one exit waits", lambda: self.waiting(pair, "sell") == 1)
            self.settled(done, waiting=1)

        with self.step(service, next(step)):
            with self.dead(service):
                market.prices[symbol] += D("0.02")
                if meanwhile:
                    self.wait("the bot sells", lambda: self.waiting(pair, "sell") == 0)
            done["sell"] += 1
            self.settled(done, waiting=0)
        market.leaving.clear()

    @contextmanager
    def step(self, service: str, step: str) -> Iterator[None]:
        name = f"{service} killed: {step}"
        say(f"\n{name}")
        with self.cases.case(name):
            yield

    def settled(self, filled: dict[str, int], *, waiting: int) -> None:
        """The trade is where it should be, once, in the bot and in the books."""

        def as_expected() -> bool:
            orders = self.orders()
            return (
                all(self.fills_of(side) == count for side, count in filled.items())
                and sum(state == "submitted" for _, _, state in orders) == waiting
                and self.orders_agree(trade_open=waiting > 0)
            )

        self.wait("every order is on record once, as in the bot", as_expected, 60)
        self.agree("now")
        self.wait("equity is the books at the market", self.equity_is_current, 40)
        bought = sum(side == "buy" for _, side, _ in self.orders())
        expected = filled["buy"] + (waiting if self.balances_flat() and waiting else 0)
        self.check("no entry was placed twice", bought == expected, f"{bought} of {expected}")
        self.check("nothing is halted", not self.rows("SELECT 1 FROM halt_state WHERE halted"))
        unclean = "SELECT 1 FROM reconciliation_runs WHERE account_id = :a AND outcome <> 'clean'"
        self.check("every check of the books was clean", not self.rows(unclean))

    def fills_of(self, side: str) -> int:
        return sum(found == side for _, found in self.fills())

    def balances_flat(self) -> bool:
        return all(total == 0 for asset, total in self.balances().items() if asset != "USDT")

    def main(self) -> int:
        code = 1
        try:
            code = super().main()
        finally:
            say(self.cases.table())
        return code or int(not self.cases.passed())


if __name__ == "__main__":
    began = time.monotonic()
    code = Recovery(os.environ["DATABASE_URL"]).main()
    say(f"({timedelta(seconds=int(time.monotonic() - began))})")
    sys.exit(code)
