"""The whole practice loop, end to end, on real processes (S4-20, S4-21; A72, ADR-017).

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:<port>/<throwaway db> \\
    uv run --locked python risk/e2e/practice_run.py

What runs: the pinned Freqtrade in dry-run behind its config guard, the strategy base, the risk
service over HTTP, the practice feed and PostgreSQL. What is synthetic: the market (a local
server with fixed prices this script moves, no internet), the test strategy, and the permission
gate, which has no approved threshold and is stubbed open by ``practice_app``. Nothing here can
reach an exchange, and no key is used.

It uses a throwaway database only: it creates an account and refuses a database that already has
users. About five minutes; exit code 0 only if every check passed.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Final
from urllib.parse import parse_qs, urlsplit

ROOT: Final = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import psycopg  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from db import roles  # noqa: E402
from engine.practicefeed.__main__ import Feed  # noqa: E402
from engine.strategy.risk_client import EntryRequest  # noqa: E402
from engine.strategy.risk_http import HttpRiskClient  # noqa: E402
from riskengine.equity import Mark  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

D = Decimal
IMAGE: Final = (
    "freqtradeorg/freqtrade:2026.11"
    "@sha256:a12ed0f7fa242f963a55bd3e55bc261f225f9cad9ee6164965ab8d45e3060837"
)
CAPITAL: Final = 10_000
CAPS: Final = (D("0.30"), D("0.60"))
RISK_PORT, MARKET_PORT = 18100, 18200
BOT: Final = "practice-e2e-bot"


class Market:
    """Prices and entry signals this script controls, served like Binance's public API."""

    def __init__(self) -> None:
        self.prices = {"BTCUSDT": D("50000"), "ETHUSDT": D("2000"), "BNBUSDT": D("500")}
        self.signals: set[str] = set()
        self.falls: dict[str, D] = {}  # the price just after the next order book of a pair
        info = ROOT / "backtest" / "markets" / "binance_spot_exchange_info_2026-12-09.json"
        self.info = info.read_bytes()

    def answer(self, path: str, query: dict[str, list[str]]) -> Any:
        name = path.rsplit("/", 1)[-1]
        symbol = query.get("symbol", [""])[0]
        now = int(time.time() * 1000)
        if name == "exchangeInfo":
            return self.info
        if name == "ping":
            return {}
        if name == "time":
            return {"serverTime": now}
        if name == "depth":
            price = self.prices[symbol]
            tick = D("0.01")
            bids = [[f"{price - tick * i}", "1000"] for i in range(20)]
            asks = [[f"{price + tick * (i + 1)}", "1000"] for i in range(20)]
            self.prices[symbol] = self.falls.pop(symbol, price)
            return {"lastUpdateId": now, "bids": bids, "asks": asks}
        if name == "klines":
            limit = int(query.get("limit", ["500"])[0])
            minute = 60_000
            last = now // minute * minute
            first = int(query.get("startTime", [last - (limit - 1) * minute])[0])
            first = max(-(-first // minute) * minute, last - (limit - 1) * minute)
            at = str(self.prices[symbol])
            volume = "1000" if symbol in self.signals else "1"
            return [
                [t, at, at, at, at, volume, t + minute - 1, "1", 1, "1", "1", "0"]
                for t in range(first, last + 1, minute)
            ]
        rows = [
            {
                "symbol": s,
                "price": str(p),
                "lastPrice": str(p),
                "bidPrice": str(p),
                "bidQty": "1000",
                "askPrice": str(p + D("0.01")),
                "askQty": "1000",
                "quoteVolume": "1000000",
                "volume": "1000",
                "closeTime": now,
            }
            for s, p in self.prices.items()
        ]
        return next(r for r in rows if r["symbol"] == symbol) if symbol else rows

    def serve(self) -> None:
        market = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parts = urlsplit(self.path)
                try:
                    found = market.answer(parts.path, parse_qs(parts.query))
                    status, raw = 200, found if isinstance(found, bytes) else json.dumps(found)
                except (KeyError, StopIteration, ValueError):
                    status, raw = 404, "{}"
                body = raw if isinstance(raw, bytes) else raw.encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_: object) -> None:
                return None

        server = ThreadingHTTPServer(("127.0.0.1", MARKET_PORT), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()


class Run:
    def __init__(self, owner_url: str) -> None:
        self.owner_url = owner_url
        self.db = create_engine(owner_url)
        self.market = Market()
        self.key = secrets.token_urlsafe(32)
        self.account = uuid.uuid4()
        self.work = Path(tempfile.mkdtemp(prefix="practice-e2e-"))
        self.children: dict[str, subprocess.Popen[bytes]] = {}
        self.failed = 0

    # Reporting ------------------------------------------------------------------------------

    def check(self, what: str, ok: bool, detail: object = "") -> None:
        self.failed += not ok
        say(f"{'PASS' if ok else 'FAIL'}  {what}" + (f"  [{detail}]" if detail != "" else ""))

    def wait(self, what: str, ready: Callable[[], bool], seconds: int = 90) -> None:
        """Pass as soon as ``ready``; fail after ``seconds``."""
        began = time.monotonic()
        while time.monotonic() - began < seconds:
            if ready():
                self.check(what, True, f"{time.monotonic() - began:.0f} s")
                return
            time.sleep(0.5)
        self.check(what, False, f"not within {seconds} s")
        raise SystemExit("stopped: the later steps need this one")

    # The database ---------------------------------------------------------------------------

    def rows(self, sql: str, **params: Any) -> list[Any]:
        with self.db.begin() as conn:
            conn.execute(
                text("SELECT set_config('app.account_id', :a, true)"), {"a": str(self.account)}
            )
            result = conn.execute(text(sql), {"a": self.account, **params})
            return list(result.all()) if result.returns_rows else []

    def balances(self) -> dict[str, Decimal]:
        return {r[0]: D(r[1]) for r in self.rows("SELECT * FROM practice_balances(:a)")}

    def fills(self) -> list[tuple[str, str]]:
        found = self.rows(
            "SELECT symbol, side FROM practice_fills WHERE account_id = :a ORDER BY id"
        )
        return [(r[0], r[1]) for r in found]

    def orders(self) -> list[tuple[str, str, str]]:
        found = self.rows(
            "SELECT symbol, side, state FROM practice_orders WHERE account_id = :a"
            " ORDER BY placed_at, id"
        )
        return [(r[0], r[1], r[2]) for r in found]

    def replaced_stops(self) -> int:
        """Stops the bot itself cancelled, unfilled."""
        with sqlite3.connect(f"file:{self.work / 'bot.sqlite'}?mode=ro", uri=True) as conn:
            found = conn.execute(
                "SELECT count(*) FROM orders WHERE ft_order_side = 'stoploss'"
                " AND status = 'canceled' AND NOT coalesce(filled, 0)"
            )
            return int(found.fetchone()[0])

    def orders_agree(self) -> bool:
        """Every order the bot still knows is on record once, in the same state, and the others
        are the entries it cancelled unfilled (Freqtrade deletes those)."""
        with sqlite3.connect(f"file:{self.work / 'bot.sqlite'}?mode=ro", uri=True) as conn:
            found = conn.execute("SELECT order_id, ft_is_open, filled, amount FROM orders")
            bots = {
                ref: "submitted"
                if is_open
                else "filled"
                if (filled or 0) >= amount
                else "cancelled"
                for ref, is_open, filled, amount in found
            }
        ours = {
            r[0]: (r[1], r[2])
            for r in self.rows(
                "SELECT order_ref, state, side FROM practice_orders WHERE account_id = :a"
            )
        }
        gone = {ref: ours[ref] for ref in ours.keys() - bots.keys()}
        return all(v == ("cancelled", "buy") for v in gone.values()) and bots == {
            ref: state for ref, (state, _) in ours.items() if ref not in gone
        }

    def refusals(self, pair: str) -> set[str]:
        found = self.rows(
            "SELECT DISTINCT unnest(reasons) FROM risk_approvals WHERE account_id = :a"
            " AND decision = 'refuse' AND symbol = :p",
            p=pair,
        )
        return {r[0] for r in found}

    def setup(self) -> None:
        command.upgrade(Config(str(ROOT / "db" / "alembic.ini")), "head")
        password = secrets.token_urlsafe(24)
        plain = self.owner_url.replace("postgresql+psycopg://", "postgresql://", 1)
        with psycopg.connect(plain) as raw, raw.cursor() as cur:
            roles.provision_login(cur, password, roles.LOGINS["provision-risk-login"])
        self.risk_url = (
            make_url(self.owner_url)
            .set(username="risk_login", password=password)
            .render_as_string(hide_password=False)
        )
        with self.db.begin() as conn:
            if conn.execute(text("SELECT count(*) FROM users")).scalar_one():
                raise SystemExit("this database has users: use an empty throwaway database")
            user = conn.execute(
                text(
                    "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash) VALUES"
                    " (repeat('0', 64), '\\x01', decode(repeat('00', 12), 'hex'), 'none')"
                    " RETURNING id"
                )
            ).scalar_one()
            conn.execute(
                text("INSERT INTO accounts (id, display_name) VALUES (:a, 'practice e2e')"),
                {"a": self.account},
            )
            conn.execute(
                text(
                    "SELECT set_config('app.account_id', :a, true),"
                    " set_config('app.scope', 'platform', true)"
                ),
                {"a": str(self.account)},
            )
            # In use the owner sets these through the API with a hardware key.
            conn.execute(
                text(
                    "INSERT INTO capital_floor_state (account_id, starting_capital, label, floor,"
                    " high_water_equity, set_by) VALUES (:a, :c, 'simulated', :f, :c, :u)"
                ),
                {"a": self.account, "c": CAPITAL, "f": CAPITAL * D("0.9"), "u": user},
            )
            conn.execute(text("UPDATE halt_state SET halted = FALSE, level = NULL"))

    # The processes --------------------------------------------------------------------------

    def spawn(self, name: str, *command_line: str, **env: str) -> None:
        log = (self.work / f"{name}.log").open("ab")
        self.children[name] = subprocess.Popen(  # noqa: S603 - fixed arguments
            [sys.executable, "-m", *command_line],
            cwd=ROOT,
            env={**os.environ, "DATABASE_URL": self.risk_url, **env},
            stdout=log,
            stderr=log,
        )

    def stop(self, name: str) -> None:
        child = self.children.pop(name)
        child.terminate()
        child.wait(20)

    def risk_service(self) -> None:
        self.spawn(
            "risk",
            *("uvicorn", "practice_app:create", "--factory", "--app-dir", "risk/e2e"),
            *("--host", "127.0.0.1", "--port", str(RISK_PORT)),
            RISK_SERVICE_KEY=self.key,
            TRADEPLAT_RISK_CONFIG=str(ROOT / "config" / "risk.toml"),
            TRADEPLAT_PRACTICE_FILTERS=str(ROOT / "config" / "practice_filters.toml"),
        )

    def practice_feed(self) -> None:
        # The first tick as of just after midnight, as for a feed that was running then.
        async def midnight() -> None:
            engine = create_async_engine(self.risk_url)
            at = datetime.now(UTC).replace(hour=0, minute=0, second=1, microsecond=0)

            async def no_prices() -> dict[str, Mark]:
                return {}

            await Feed(engine, no_prices, self.account, now=lambda: at).tick()
            await engine.dispose()

        asyncio.run(midnight())
        self.spawn(
            "feed",
            "risk.e2e.practice_feed",
            MARKET_PORT=str(MARKET_PORT),
            TRADEPLAT_ACCOUNT_ID=str(self.account),
        )

    def bot(self) -> None:
        config = json.loads((ROOT / "engine" / "config" / "config.dry-run.json").read_text())
        config.update(
            dry_run_wallet=CAPITAL,
            max_open_trades=3,
            timeframe="1m",
            strategy="PracticeE2E",
            initial_state="running",
            db_url="sqlite:////work/bot.sqlite",
            internals={"process_throttle_secs": 1},
        )
        del config["api_server"]
        api = f"http://127.0.0.1:{MARKET_PORT}/api/v3"
        config["exchange"]["ccxt_config"]["urls"]["api"]["public"] = api
        config["exchange"]["enable_ws"] = False
        (self.work / "config.json").write_text(json.dumps(config))
        self.work.chmod(0o777)  # the container's user writes its own database here
        # This script reads that database under another user. SQLite gives its two shared files the
        # database's own mode, so whichever user creates them, the bot can always write.
        (self.work / "bot.sqlite").touch()
        (self.work / "bot.sqlite").chmod(0o666)
        mounts = {
            self.work: "/work",
            ROOT / "engine" / "guard": "/guard:ro",
            ROOT / "engine" / "strategy": "/opt/engine/strategy:ro",
            ROOT / "libs" / "tradecore" / "src" / "tradecore": "/opt/tradecore/tradecore:ro",
            ROOT / "risk" / "e2e" / "strategies": "/strategies:ro",
        }
        env = {
            "PYTHONPATH": "/opt:/opt/tradecore",
            "TRADEPLAT_RISK_URL": f"http://127.0.0.1:{RISK_PORT}",
            "TRADEPLAT_ACCOUNT_ID": str(self.account),
            "TRADEPLAT_CONFIG_VERSION": "practice-e2e",
        }
        docker(
            *("run", "-d", "--name", BOT, "--network", "host", "--entrypoint", "sh"),
            *[part for source, target in mounts.items() for part in ("-v", f"{source}:{target}")],
            *[part for k, v in env.items() for part in ("-e", f"{k}={v}")],
            *("-e", "RISK_SERVICE_KEY", IMAGE, "-c"),
            "python /guard/validate_config.py /work/config.json && exec freqtrade trade --dry-run"
            " --config /work/config.json --strategy PracticeE2E --strategy-path /strategies",
            RISK_SERVICE_KEY=self.key,
        )

    def bot_money(self) -> tuple[Decimal, dict[str, Decimal]]:
        """What the bot believes it holds, from its own orders. Compared as evidence only: no
        platform process reads this file."""
        with sqlite3.connect(f"file:{self.work / 'bot.sqlite'}?mode=ro", uri=True) as conn:
            orders = conn.execute(
                "SELECT ft_pair, side, filled, average, price FROM orders"
                " WHERE ft_is_open = 0 AND filled > 0"
            ).fetchall()
        cash, held = D(CAPITAL), {"BTC": D(0), "ETH": D(0), "BNB": D(0)}
        for pair, side, filled, average, price in orders:
            quantity, at = D(str(filled)), D(str(average or price))
            sign = 1 if side == "buy" else -1
            held[pair.split("/")[0]] += sign * quantity
            cash -= sign * quantity * at + quantity * at * D("0.001")
        return cash, held

    def bot_orders(self) -> int:
        path = self.work / "bot.sqlite"
        if not path.exists():
            return 0
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as conn:
            tables = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'orders'").fetchall()
            return int(conn.execute("SELECT count(*) FROM orders").fetchone()[0]) if tables else 0

    def open_buys(self) -> int:
        with sqlite3.connect(f"file:{self.work / 'bot.sqlite'}?mode=ro", uri=True) as conn:
            sql = "SELECT count(*) FROM orders WHERE side = 'buy' AND ft_is_open = 1"
            return int(conn.execute(sql).fetchone()[0])

    def equity(self) -> Decimal:
        """The newest equity the risk service would decide on; -1 if none is fresh."""
        found = self.rows(
            "SELECT equity FROM equity_snapshots WHERE account_id = :a AND kind = 'periodic'"
            " AND taken_at > now() - interval '15 seconds' ORDER BY taken_at DESC LIMIT 1"
        )
        return D(found[0][0]) if found else D(-1)

    def equity_is_current(self) -> bool:
        """The newest equity is the books at the market's present prices."""
        books = self.balances()
        coins = sum(q * self.market.prices[f"{a}USDT"] for a, q in books.items() if a != "USDT")
        return abs(self.equity() - books["USDT"] - coins) < D("0.01")

    def agree(self, when: str) -> None:
        ours = self.balances()
        cash, held = self.bot_money()
        gap = max([abs(ours["USDT"] - cash), *(abs(ours[a] - q) for a, q in held.items())])
        self.check(f"{when}: our books equal the bot's orders", gap < D("1e-6"), f"gap {gap}")

    def direct(self, pair: str, entry: str, stop: str) -> str:
        """One signed request of the bot's own client: the refusal reasons the service records."""
        client = HttpRiskClient(
            f"http://127.0.0.1:{RISK_PORT}",
            self.key.encode(),
            account_id=str(self.account),
            strategy="direct",
            config_version="practice-e2e",
        )
        request = EntryRequest(
            pair, D(entry), D(stop), D(0), D("0.001"), D(CAPITAL), datetime.now(UTC)
        )
        if client.size(request).approved:
            return "approved"
        found = self.rows(
            "SELECT reasons FROM risk_approvals WHERE account_id = :a AND strategy = 'direct'"
            " ORDER BY decided_at DESC LIMIT 1"
        )
        return ",".join(found[0][0])

    # The scenario ---------------------------------------------------------------------------

    def scenario(self) -> None:
        market = self.market
        ready = "SELECT 1 FROM equity_snapshots WHERE account_id = :a AND kind = 'periodic'"
        self.wait("the feed records equity", lambda: len(self.rows(ready)) > 1)
        self.wait("the bot places two approved entries", lambda: self.bot_orders() == 2, 90)
        placed = {("BTC/USDT", "buy", "submitted"), ("ETH/USDT", "buy", "submitted")}
        self.wait("both are on record as open orders", lambda: set(self.orders()) == placed, 30)
        for symbol in ("BTCUSDT", "ETHUSDT"):  # they rest at the bid; one tick down fills them
            market.prices[symbol] -= D("0.01")
        self.wait("both fill and reach the books", lambda: len(self.fills()) == 2)
        self.agree("after two entries")

        # Both positions fall 1%, above their stops: equity must show it while they are open.
        market.prices |= {"BTCUSDT": D("49500"), "ETHUSDT": D("1980")}
        self.wait("equity shows an open position's loss", self.equity_is_current, 30)
        self.check("the loss is not realised yet", len(self.fills()) == 2, f"{self.equity():.2f}")

        limit = "SELECT max(risk_amount), max(quantity * entry_price) FROM risk_approvals"
        risked, largest = self.rows(limit + " WHERE account_id = :a AND decision = 'approve'")[0]
        self.check("no entry risks more than 0.5% (50 USDT)", risked <= 50, f"{risked:.2f}")
        self.check("no entry is above 30% (3,000 USDT)", largest <= 3000, f"{largest:.2f}")

        market.signals.add("BNBUSDT")
        self.wait(
            "the bot's third entry is refused by the 60% total cap",
            lambda: "exposure_cap_total" in self.refusals("BNB/USDT"),
            150,
        )
        self.check(
            "a second BTC entry is refused by the 30% pair cap",
            (why := self.direct("BTC/USDT", "49500", "48000")) == "exposure_cap_pair",
            why,
        )
        market.signals.clear()

        # The bot restarts while it holds two positions; the books and the bot must still agree.
        docker("restart", "-t", "20", BOT)
        up = lambda: docker("logs", BOT).count("Changing state to: RUNNING") > 1  # noqa: E731
        self.wait("the bot restarts with two open positions", up)
        self.agree("after the bot's restart")

        self.losses()

    def losses(self) -> None:
        market = self.market
        # An exit while the risk service is down: the bot exits, the report arrives later.
        # The bot restarts, so it places a new stop. The price falls the moment after, and in the
        # same loop the bot replaces that stop by a market exit (TD-51).
        self.stop("risk")
        docker("stop", "-t", "20", BOT)
        market.falls["BTCUSDT"] = D("48620")
        docker("start", BOT)
        up = lambda: docker("logs", BOT).count("Changing state to: RUNNING") > 2  # noqa: E731
        self.wait("the bot starts again while the risk service is down", up)
        sold = lambda: self.bot_money()[1]["BTC"] == 0  # noqa: E731
        self.wait("the bot closes BTC while the risk service is down", sold)
        self.check("its stop was replaced in the same loop", self.replaced_stops() == 1)
        self.check("the books do not know yet", self.balances()["BTC"] > 0)
        self.risk_service()
        self.wait(
            "the bot re-sends the exit when the service is back", lambda: len(self.fills()) == 3
        )
        self.agree("after the outage")

        # Two more losing trades of about 0.75% each pass the 2% daily loss.
        market.prices["ETHUSDT"] = D("1945")
        self.wait("a fall closes ETH and reaches the books", lambda: len(self.fills()) == 4)
        market.signals.add("BNBUSDT")
        self.wait("below 2% a third trade is still approved", lambda: self.open_buys() == 1, 90)
        self.halted_entry()
        # One move fills the entry and is already below its stop, before any stop is placed.
        market.prices["BNBUSDT"] = D("486.20")
        self.wait("it fills and reaches the books", lambda: len(self.fills()) >= 5)
        self.wait("it is closed at once, not at the 10% backstop", lambda: len(self.fills()) == 6)
        self.agree("after three exits")
        cash = self.balances()["USDT"]
        self.check("the day has lost more than 2%", cash < CAPITAL * D("0.98"), f"{cash:.2f}")
        self.wait(
            "the bot's next entry is refused by the 2% daily loss limit",
            lambda: "daily_loss_limit" in self.refusals("BNB/USDT"),
            150,
        )
        # Unknown equity refuses with the same reason, so the recorded cause is checked too.
        pauses = [
            r[0] for r in self.rows("SELECT reason FROM daily_loss_pauses WHERE account_id = :a")
        ]
        self.check(
            "the cause is the loss, with equity known", pauses == ["daily_loss_limit"], pauses
        )
        self.check("equity was known at that moment", self.equity_is_current(), self.equity())

        self.rows("SELECT halt_apply(:a, 'L2', 'end-to-end check', 'practice e2e', NULL)")
        self.check(
            "a halt refuses before every other check",
            (why := self.direct("BNB/USDT", "500", "485")) == "account_halt:L2",
            why,
        )
        runs = dict(
            self.rows(
                "SELECT outcome, count(*) FROM reconciliation_runs WHERE account_id = :a GROUP BY 1"
            )
        )
        self.check("every check of the books was clean", set(runs) == {"clean"}, runs)
        self.check("no entry was made after the refusals", len(self.fills()) == 6, self.fills())
        self.wait("every order of the bot is on record once, as it ended", self.orders_agree, 30)
        placed = self.rows("SELECT count(*) FROM orders WHERE account_id = :a")[0][0]
        self.check("no exchange order was recorded", placed == 0)

    def halted_entry(self) -> None:
        """A halt while the third entry waits: the bot cancels it, and asks again once cleared."""
        self.rows("SELECT halt_apply(:a, 'L2', 'end-to-end check', 'practice e2e', NULL)")
        self.wait("a halt cancels the entry that has not filled", lambda: self.open_buys() == 0, 30)
        cancelled = lambda: ("BNB/USDT", "buy", "cancelled") in self.orders()  # noqa: E731
        self.wait("the record shows it cancelled", cancelled, 30)
        with self.db.begin() as conn:  # in use the owner clears it with a hardware key
            conn.execute(
                text(
                    "SELECT set_config('app.account_id', :a, true),"
                    " set_config('app.scope', 'platform', true)"
                ),
                {"a": str(self.account)},
            )
            conn.execute(
                text("UPDATE halt_state SET halted = FALSE, level = NULL WHERE account_id = :a"),
                {"a": self.account},
            )
        self.wait("once cleared, the entry is approved again", lambda: self.open_buys() == 1, 150)

    def main(self) -> int:
        try:
            self.setup()
            self.market.serve()
            self.market.signals = {"BTCUSDT", "ETHUSDT"}
            self.risk_service()
            self.practice_feed()
            self.bot()
            self.scenario()
        finally:
            logs = docker("logs", BOT, check=False)
            (self.work / "bot.log").write_text(logs)
            docker("rm", "-f", BOT, check=False)
            for name in list(self.children):
                self.stop(name)
            if self.failed:
                say(f"logs: {self.work}")
        leaked = any(self.key in p.read_text(errors="ignore") for p in self.work.glob("*.log"))
        self.check("the service key is in no log", not leaked)
        say("some checks failed" if self.failed else "all checks passed")
        if not self.failed:
            shutil.rmtree(self.work, ignore_errors=True)
        return 1 if self.failed else 0


def docker(*args: str, check: bool = True, **env: str) -> str:
    done = subprocess.run(  # noqa: S603 - fixed arguments; the key only in the environment
        [shutil.which("docker") or "docker", *args],
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )
    if check and done.returncode:
        raise SystemExit(f"docker {args[0]} failed: {done.stderr[-500:]}")
    return done.stdout + done.stderr


def say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    began = time.monotonic()
    code = Run(os.environ["DATABASE_URL"]).main()
    say(f"({timedelta(seconds=int(time.monotonic() - began))})")
    sys.exit(code)
