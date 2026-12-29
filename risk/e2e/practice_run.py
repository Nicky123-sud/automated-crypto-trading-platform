"""The whole practice loop, end to end, on real processes (S4-20, S4-21; A72, ADR-017).

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:<port>/<throwaway db> \\
    uv run --locked python risk/e2e/practice_run.py

What runs: the pinned Freqtrade in dry-run behind the launcher and its config guard, the strategy
base, the risk service over HTTP, the practice feed and PostgreSQL. What is synthetic: the market
(a local server with fixed prices this script moves, no internet), the test strategy, and the
permission gate, which has no approved threshold and is stubbed open by ``practice_app``, except for
the check that the bot runs the approved strategy configuration (S4-23). For a moment a second
service runs with nothing stubbed, to show that the feed's market data satisfies the gate (S4-28).
Nothing here can
reach an exchange, and no key is used.

It uses a throwaway database only: it creates an account and refuses a database that already has
users. About eight minutes; exit code 0 only if every check passed.

``afrikafx practice-test`` runs this in a container (S7-09 Part C, scripts/afrikafx_practice.py).
Then ``PRACTICE_WORK`` names the folder it shares with the bot, and with ``PRACTICE_ASK`` it asks
the tool that started it to stop or start the bot: see ``practice_bot``.

With ``--screens`` (S7-09, #335) the API and the dashboard run beside it, and Playwright compares
the screens with the books at three moments: see ``practice_screens``.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess  # fixed arguments, no shell  # nosec B404
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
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
from engine.launcher.__main__ import PING_URL  # noqa: E402
from engine.practicefeed.__main__ import Feed  # noqa: E402
from engine.practicefeed.market import LEVELS  # noqa: E402
from engine.strategy.risk_client import EntryRequest  # noqa: E402
from engine.strategy.risk_http import HttpRiskClient  # noqa: E402
from practice_app import DEPLOYED  # noqa: E402
from practice_bot import (  # noqa: E402
    ACTIONS,
    ASK,
    BOT,
    RISK_PORT,
    STRATEGY,
    bot_command,
)
from practice_screens import Screens  # noqa: E402
from riskengine.configuration import Configuration, config_hash  # noqa: E402
from riskengine.equity import Mark  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

D = Decimal
CAPITAL: Final = 10_000
CAPS: Final = (D("0.30"), D("0.60"))
MARKET_PORT, GATE_PORT = 18200, 18101
ASKED: Final = os.environ.get("PRACTICE_ASK") == "1"  # S7-09 Part C: no Docker of its own
PAIRS: Final = ("BNB/USDT", "BTC/USDT", "ETH/USDT")
CANDLES: Final = "5m"  # the approved size; the strategy's code says 1d, the settings 1m
SIGNAL_VOLUME: Final = "137.2468"  # the approved parameter: private, so it may be in no log


class Market:
    """Prices and entry signals this script controls, served like Binance's public API."""

    def __init__(self) -> None:
        self.prices = {"BTCUSDT": D("50000"), "ETHUSDT": D("2000"), "BNBUSDT": D("500")}
        self.signals: set[str] = set()
        self.exits: set[str] = set()  # pairs that signal an entry and an exit at once
        self.leaving: set[str] = set()  # pairs that signal an exit alone, which sells
        self.halted: set[str] = set()  # pairs the exchange says are not trading, to the feed only
        self.candle_size = ""  # of the last candles asked for
        self.falls: dict[str, D] = {}  # the price just after the next order book of a pair
        self.open = threading.Event()  # not set: every question waits for its answer
        self.open.set()
        self.asked = 0.0  # when the last question came
        # The price of a pair from the moment the bot next looks at its resting stop. Freqtrade asks
        # for 20 levels only there; if the price fell between that look and the bot's own price
        # check, the bot would rightly sell at market, and the stop would not be what is tested.
        self.stop_falls: dict[str, D] = {}
        info = ROOT / "backtest" / "markets" / "binance_spot_exchange_info_2026-12-09.json"
        # As Binance answers since December 2026: the price step of BNB/USDT is 0.1.
        self.info = json.loads(info.read_text("utf-8"))
        self.rule("BNBUSDT", "PRICE_FILTER", tickSize="0.10000000", minPrice="0.10000000")
        self.steps: dict[str, str] = {}  # a quantity step the exchange changed, to the feed only

    @contextmanager
    def still(self) -> Iterator[None]:
        """What happens meanwhile, happens between two rounds of the bot. A round is a burst of
        questions once a second, so a short silence is its end; the next one waits for its answer.
        """
        while time.monotonic() - self.asked < 0.3:
            time.sleep(0.02)
        self.open.clear()
        try:
            yield
        finally:
            self.open.set()

    def answer(self, path: str, query: dict[str, list[str]]) -> Any:
        name = path.rsplit("/", 1)[-1]
        symbol = query.get("symbol", [""])[0]
        now = int(time.time() * 1000)
        if name == "exchangeInfo":
            return self.status(query["symbols"][0]) if "symbols" in query else self.info
        if name == "ping":
            return {}
        if name == "time":
            return {"serverTime": now}
        if name == "depth":
            if query["limit"] == ["20"] and symbol in self.stop_falls:
                self.prices[symbol] = self.stop_falls.pop(symbol)
            price = self.prices[symbol]
            tick = D("0.01")
            bids = [[f"{price - tick * i}", "1000"] for i in range(20)]
            asks = [[f"{price + tick * (i + 1)}", "1000"] for i in range(20)]
            if query["limit"] != [str(LEVELS)]:  # the bot's own, not the feed's
                self.prices[symbol] = self.falls.pop(symbol, price)
            return {"lastUpdateId": now, "bids": bids, "asks": asks}
        if name == "klines":
            self.candle_size = query["interval"][0]
            limit = int(query.get("limit", ["500"])[0])
            step = {"1m": 60_000, "5m": 300_000}[self.candle_size]
            last = now // step * step
            first = int(query.get("startTime", [last - (limit - 1) * step])[0])
            first = max(-(-first // step) * step, last - (limit - 1) * step)
            at = str(self.prices[symbol])
            return [
                [t, at, at, at, at, "1", t + step - 1, "1", 1, "1", "1", "0"]
                for t in range(first, last + 1, step)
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
                "volume": self.volume(s),  # what the test strategy reads
                "closeTime": now,
            }
            for s, p in self.prices.items()
        ]
        return next(r for r in rows if r["symbol"] == symbol) if symbol else rows

    def rule(self, symbol: str, kind: str, **values: str) -> None:
        row = next(row for row in self.info["symbols"] if row["symbol"] == symbol)
        next(one for one in row["filters"] if one["filterType"] == kind).update(values)

    def status(self, asked: str) -> dict[str, list[dict[str, Any]]]:
        """What the feed asks: whether each pair is trading, and its order rules."""
        rows = copy.deepcopy([r for r in self.info["symbols"] if r["symbol"] in json.loads(asked)])
        for row in rows:
            row["status"] = "BREAK" if row["symbol"] in self.halted else "TRADING"
            if row["symbol"] in self.steps:
                lot = next(one for one in row["filters"] if one["filterType"] == "LOT_SIZE")
                lot["stepSize"] = self.steps[row["symbol"]]
        return {"symbols": rows}

    def volume(self, symbol: str) -> str:
        """The strategy's signal: an exit, an entry and an exit, an entry, or nothing."""
        if symbol in self.leaving:
            return "0"
        return "2000" if symbol in self.exits else "1000" if symbol in self.signals else "1"

    def serve(self) -> None:
        market = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                market.asked = time.monotonic()
                market.open.wait(20)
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
                with suppress(ConnectionError):  # a killed bot does not wait for its answer
                    self.end_headers()
                    self.wfile.write(body)

            def log_message(self, *_: object) -> None:
                return None

        server = ThreadingHTTPServer(("127.0.0.1", MARKET_PORT), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()


class Run:
    has_bot = True  # practice_refusals speaks for the bot itself

    def __init__(self, owner_url: str, *, screens: bool = False) -> None:
        self.owner_url = owner_url
        self.db = create_engine(owner_url)
        self.market = Market()
        self.key = secrets.token_urlsafe(32)
        self.account = uuid.uuid4()
        shared = os.environ.get("PRACTICE_WORK")
        self.work = Path(shared or tempfile.mkdtemp(prefix="practice-e2e-"))
        self.bot_db = self.work / "user_data" / "tradesv3.dryrun.sqlite"
        self.asked: set[Decimal] = set()  # the stops of this script's own direct requests
        self.tested: dict[str, Any] | None = None  # the stored strategy test
        self.code = DEPLOYED.code_hash(STRATEGY)  # what the bot runs, and what was "tested"
        self.version = 0  # of the approved configuration the direct requests name
        self.risk_since = datetime.now(UTC)  # the risk service's last start
        self.longest = 0.0  # seconds between two of the bot's reports, as the database saw them
        self.children: dict[str, subprocess.Popen[bytes]] = {}
        self.failed = 0
        self.capital = CAPITAL
        self.bot_login = ("practice-e2e", secrets.token_urlsafe(24))
        self.bot_url = PING_URL.removesuffix("/api/v1/ping")
        self.screens = Screens(self) if screens else None

    # Reporting ------------------------------------------------------------------------------

    def check(self, what: str, ok: bool, detail: object = "") -> None:
        self.failed += not ok
        say(f"{'PASS' if ok else 'FAIL'}  {what}" + (f"  [{detail}]" if detail != "" else ""))

    def look(self, moment: str) -> None:
        """Compare the dashboard with the books (only with ``--screens``)."""
        if self.screens:
            self.screens.look(moment)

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
        with sqlite3.connect(f"file:{self.bot_db}?mode=ro", uri=True) as conn:
            found = conn.execute(
                "SELECT count(*) FROM orders WHERE ft_order_side = 'stoploss'"
                " AND status = 'canceled' AND NOT coalesce(filled, 0)"
            )
            return int(found.fetchone()[0])

    def orders_agree(self, *, trade_open: bool = False) -> bool:
        """Every order the bot still knows is on record once, in the same state, and the others
        are the entries it cancelled unfilled (Freqtrade deletes those). With ``trade_open``, a
        stop placed and cancelled within one loop may be missing: the bot reports it with the
        trade's next fill (TD-51)."""
        with sqlite3.connect(f"file:{self.bot_db}?mode=ro", uri=True) as conn:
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
        if trade_open:
            bots = {ref: s for ref, s in bots.items() if ref in ours or s != "cancelled"}
        gone = {ref: ours[ref] for ref in ours.keys() - bots.keys()}
        return all(v == ("cancelled", "buy") for v in gone.values()) and bots == {
            ref: state for ref, (state, _) in ours.items() if ref not in gone
        }

    def signals(self) -> dict[tuple[str, str, datetime], tuple[str, set[str], str | None]]:
        """S4-26: what the dashboard reads, by pair, version and candle (each is one row)."""
        found = self.rows("SELECT * FROM trading_signal_page(:a, NULL, NULL, 1000)")
        rows = {
            (r.symbol, r.config_version, r.candle_at): (r.outcome, set(r.reasons), r.order_state)
            for r in found
        }
        if len(rows) != len(found):
            raise SystemExit("a signal is on record twice")
        return rows

    def unrecorded_signals(self) -> list[Any]:
        """The bot's own requests to trade whose signal is not on record as asked."""
        known = {key for key, found in self.signals().items() if found[0] != "not_asked"}
        missing = []
        for pair, version, at, stop in self.rows(
            "SELECT symbol, config_version, signal_ts, stop_price FROM risk_approvals"
            " WHERE account_id = :a"
        ):
            now = at.replace(minute=at.minute // 5 * 5, second=0, microsecond=0)
            # The last closed 5-minute candle, or the one before it while the new one arrives.
            candles = [now - timedelta(minutes=m) for m in (5, 10)]
            if stop not in self.asked and not any((pair, version, c) in known for c in candles):
                missing.append((pair, version, at))
        return missing

    def lasting_refusals(self) -> dict[tuple[str, str], set[str]]:
        """What the signals must show as refused, by pair and version, worked out from the run.

        The bot reports the first refusal of a candle and no later one, and an approval in the
        same candle wins over it. So for each pair and version that never got an approval, the
        reasons of its first request stay on record, at whatever minute the run started."""
        first: dict[tuple[str, str], set[str]] = {}
        approved = set()
        for r in self.rows(
            "SELECT symbol, config_version, decision, reasons, stop_price FROM risk_approvals"
            " WHERE account_id = :a ORDER BY decided_at"
        ):
            if r.stop_price in self.asked:
                continue
            key = (r.symbol, r.config_version)
            first.setdefault(key, set(r.reasons))
            if r.decision == "approve":
                approved.add(key)
        return {key: reasons for key, reasons in first.items() if key not in approved}

    def refusals(self, pair: str) -> set[str]:
        """Why the bot's own requests for ``pair`` were refused, this script's left out."""
        found = self.rows(
            "SELECT reasons, stop_price FROM risk_approvals WHERE account_id = :a"
            " AND decision = 'refuse' AND symbol = :p",
            p=pair,
        )
        return {word for reasons, stop in found if stop not in self.asked for word in reasons}

    def login(self, cur: psycopg.Cursor[Any], command_name: str) -> str:
        """The connection of one service, as its own login role."""
        spec, password = roles.LOGINS[command_name], secrets.token_urlsafe(24)
        roles.provision_login(cur, password, spec)
        url = make_url(self.owner_url).set(username=spec.login, password=password)
        return url.render_as_string(hide_password=False)

    def setup(self) -> None:
        command.upgrade(Config(str(ROOT / "db" / "alembic.ini")), "head")
        plain = self.owner_url.replace("postgresql+psycopg://", "postgresql://", 1)
        with psycopg.connect(plain) as raw, raw.cursor() as cur:
            self.risk_url, self.feed_url = (
                self.login(cur, name) for name in ("provision-risk-login", "provision-feed-login")
            )
        with self.db.begin() as conn:
            if conn.execute(text("SELECT count(*) FROM users")).scalar_one():
                raise SystemExit("this database has users: use an empty throwaway database")
            self.user = conn.execute(
                text(
                    "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash) VALUES"
                    " (repeat('0', 64), '\\x01', decode(repeat('00', 12), 'hex'), 'none')"
                    " RETURNING id"
                )
            ).scalar_one()
        self.open_account()

    def open_account(self) -> None:
        """A practice account with its starting capital, not halted, owned by the run's user."""
        user = self.user
        with self.db.begin() as conn:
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
            conn.execute(
                text(
                    "INSERT INTO account_memberships (account_id, user_id, role)"
                    " VALUES (:a, :u, 'account_owner')"
                ),
                {"a": self.account, "u": user},
            )

    def approve(self, allocation: str) -> None:
        """Propose and approve a configuration through the database's own functions (in use the
        owner does it through the API with a hardware key)."""
        content = Configuration(
            STRATEGY, 0, PAIRS, D(allocation), {"signal_volume": D(SIGNAL_VOLUME)}, CANDLES
        )
        digest = config_hash(content)
        with self.db.begin() as conn:
            conn.execute(
                text(
                    "SELECT set_config('app.user_id', :u, true),"
                    " set_config('app.account_id', :a, true)"
                ),
                {"a": str(self.account), "u": str(self.user)},
            )
            config, self.version = conn.execute(
                text(
                    "SELECT * FROM strategy_config_propose(:u, :a, :s, CAST(:p AS jsonb), :pairs,"
                    " CAST(:q AS numeric), false, :h, :t)"
                ),
                {
                    "u": self.user,
                    "a": self.account,
                    "s": STRATEGY,
                    "p": json.dumps({"signal_volume": SIGNAL_VOLUME}),
                    "pairs": list(PAIRS),
                    "q": allocation,
                    "h": digest,
                    "t": CANDLES,
                },
            ).one()
            result = conn.execute(
                text("SELECT result FROM strategy_config_approve(:u, :a, :c, :h, :x)"),
                {"u": self.user, "a": self.account, "c": config, "h": digest, "x": "0" * 64},
            ).scalar_one()
            records = conn.execute(text("SELECT * FROM g2_record_add(:r, :b)"), self.test()).all()
            bound = conn.execute(
                text("SELECT strategy_config_bind_g2(:u, :a, :c, :x, :ids, :hashes)"),
                {
                    "u": self.user,
                    "a": self.account,
                    "c": config,
                    "x": "0" * 64,
                    "ids": [r.record_id for r in records],
                    "hashes": [r.record_hash for r in records],
                },
            ).scalar_one()
        if result != "approved" or not bound:
            raise SystemExit(f"the configuration was not approved: {result}, test {bound}")

    def test(self) -> dict[str, Any]:
        """S4-28: a made-up passed test of the very code the bot runs, stored once. Its numbers say
        nothing about any strategy; the database reads it as it reads a real one."""
        if self.tested is None:
            passed = {
                "verdict": {"own_verdict": "pass", "with_whole_run": "pass"},
                "edge_before_costs": {"average": "0.01", "trades": 1},
            }
            report = {
                "report_version": "s3-05/v5",
                "verdict": {"verdict": "pass"},
                "tested": {
                    "strategy": STRATEGY,
                    "timeframe": CANDLES,
                    "code_sha256": self.code,
                },
                "windows": [{"params": {"signal_volume": SIGNAL_VOLUME}}],
                "by_pair": dict.fromkeys(PAIRS, passed),
            }
            data = json.dumps(report).encode()
            with self.db.begin() as conn:
                run = conn.execute(
                    text(
                        "WITH stored AS (INSERT INTO research_artifacts (sha256, kind, size_bytes,"
                        " backend, object_key) VALUES (:s, 'report', :n, 'file', :s)"
                        " RETURNING sha256)"
                        " INSERT INTO research_runs (strategy, run_kind, period_start, period_end,"
                        " pairs, config_hash, inputs_hash, artifact_sha256, verdict)"
                        " SELECT :strategy, 'walk_forward', now() - interval '1 day', now(),"
                        " :pairs, :s, :s, sha256, 'pass' FROM stored RETURNING id"
                    ),
                    {
                        "s": hashlib.sha256(data).hexdigest(),
                        "n": len(data),
                        "strategy": STRATEGY,
                        "pairs": list(PAIRS),
                    },
                ).scalar_one()
            self.tested = {"r": run, "b": data}
        return self.tested

    def withdraw(self) -> None:
        """End the configuration in force (in use through the API with a hardware key)."""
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
                    "SELECT w.result FROM strategy_configs c, LATERAL"
                    " strategy_config_withdraw(:u, :a, c.id, repeat('0', 64)) w"
                    " WHERE c.account_id = :a AND c.version = :v"
                ),
                {"u": self.user, "a": self.account, "v": self.version},
            ).scalar_one()
        if result != "withdrawn":
            raise SystemExit(f"the configuration was not withdrawn: {result}")

    # The processes --------------------------------------------------------------------------

    def spawn(self, name: str, *command_line: str, **env: str) -> None:
        log = (self.work / f"{name}.log").open("ab")
        self.children[name] = subprocess.Popen(  # noqa: S603 - fixed arguments # nosec B603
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
        self.risk_since = datetime.now(UTC)
        self.service("risk", "create", RISK_PORT)

    def service(self, name: str, factory: str, port: int) -> None:
        self.spawn(
            name,
            *("uvicorn", f"practice_app:{factory}", "--factory", "--app-dir", "risk/e2e"),
            *("--host", "127.0.0.1", "--port", str(port)),
            RISK_SERVICE_KEY=self.key,
            TRADEPLAT_RISK_CONFIG=str(ROOT / "config" / "risk.toml"),
            TRADEPLAT_PRACTICE_FILTERS=str(ROOT / "config" / "practice_filters.toml"),
            TRADING_MODE="paper",
            TRADEPLAT_ENGINE_CONFIG=str(self.engine_config()),
            PRACTICE_LATE=str(self.work / "answer-late"),
        )

    def engine_config(self, **changes: object) -> Path:
        """The bot's configuration as the risk service reads it: a copy the run can change."""
        config = json.loads((ROOT / "engine" / "config" / "config.dry-run.json").read_text())
        path = self.work / "engine-config.json"
        path.write_text(json.dumps(config | changes))
        return path

    def practice_feed(self) -> None:
        # The first tick as of just after midnight, as for a feed that was running then.
        async def midnight() -> None:
            engine = create_async_engine(self.feed_url)
            at = datetime.now(UTC).replace(hour=0, minute=0, second=1, microsecond=0)

            async def no_prices() -> dict[str, Mark]:
                return {}

            await Feed(engine, no_prices, self.account, now=lambda: at).tick()
            await engine.dispose()

        asyncio.run(midnight())
        self.feed_process()

    def feed_process(self) -> None:
        self.spawn(
            "feed",
            "risk.e2e.practice_feed",
            DATABASE_URL=self.feed_url,
            MARKET_PORT=str(MARKET_PORT),
            TRADEPLAT_ACCOUNT_ID=str(self.account),
        )

    def bot(self) -> None:
        config = json.loads((ROOT / "engine" / "config" / "config.dry-run.json").read_text())
        config.update(
            dry_run_wallet=CAPITAL,
            max_open_trades=3,
            timeframe="1m",
            internals={"process_throttle_secs": 1},
        )
        # The bot's own API, as in the real configuration and on its port: the launcher asks there
        # whether the bot still answers, and ends one that is silent for five minutes (S6-14).
        config["api_server"]["listen_ip_address"] = "127.0.0.1"
        name, password = self.bot_login
        login = {
            "FREQTRADE__API_SERVER__USERNAME": name,
            "FREQTRADE__API_SERVER__PASSWORD": password,
            "FREQTRADE__API_SERVER__JWT_SECRET_KEY": secrets.token_urlsafe(32),
        }
        api = f"http://127.0.0.1:{MARKET_PORT}/api/v3"
        config["exchange"]["ccxt_config"]["urls"]["api"]["public"] = api
        config["exchange"]["enable_ws"] = False
        settings = self.work / "bot_config"
        settings.mkdir(exist_ok=True)
        (settings / "config.json").write_text(json.dumps(config))
        self.bot_db.parent.mkdir(exist_ok=True)
        self.bot_db.parent.chmod(0o777)  # the container's user writes its own database here
        # This script reads that database under another user. SQLite gives its two shared files the
        # database's own mode, so whichever user creates them, the bot can always write.
        self.bot_db.touch()
        self.bot_db.chmod(0o666)
        self.work.chmod(0o755)
        hidden = {
            "RISK_SERVICE_KEY": self.key,
            "TRADEPLAT_ACCOUNT_ID": str(self.account),
            **login,
        }
        if ASKED:
            ask("create", BOT, hidden)
        else:
            docker(*bot_command(ROOT, settings, self.bot_db.parent, "host"), env=hidden)

    def bot_money(self) -> tuple[Decimal, dict[str, Decimal]]:
        """What the bot believes it holds, from its own orders. Compared as evidence only: no
        platform process reads this file."""
        with sqlite3.connect(f"file:{self.bot_db}?mode=ro", uri=True) as conn:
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
        path = self.bot_db
        if not path.exists():
            return 0
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as conn:
            tables = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'orders'").fetchall()
            return int(conn.execute("SELECT count(*) FROM orders").fetchone()[0]) if tables else 0

    def open_buys(self) -> int:
        with sqlite3.connect(f"file:{self.bot_db}?mode=ro", uri=True) as conn:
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

    def client(self, port: int = RISK_PORT, code: str | None = None) -> HttpRiskClient:
        return HttpRiskClient(
            f"http://127.0.0.1:{port}",
            self.key.encode(),
            account_id=str(self.account),
            strategy=STRATEGY,
            config_version=str(self.version),
            code_sha256=code or self.code,
        )

    def direct(
        self, pair: str, entry: str, stop: str, port: int = RISK_PORT, code: str | None = None
    ) -> str:
        """One signed request of the bot's own client: the refusal reasons the service records."""
        request = EntryRequest(
            pair, D(entry), D(stop), D(0), D("0.001"), D(CAPITAL), datetime.now(UTC)
        )
        self.asked.add(D(stop))
        if self.client(port, code).size(request).approved:
            return "approved"
        found = self.rows(
            "SELECT reasons FROM risk_approvals WHERE account_id = :a AND stop_price = :s"
            " ORDER BY decided_at DESC LIMIT 1",
            s=D(stop),  # never one of the bot's own stops
        )
        return ",".join(found[0][0]) if found else "no answer yet"

    # The scenario ---------------------------------------------------------------------------

    def scenario(self) -> None:
        market = self.market
        threading.Thread(target=self.measure_reports, daemon=True).start()
        market.signals = {"BTCUSDT", "ETHUSDT"}
        ready = "SELECT 1 FROM equity_snapshots WHERE account_id = :a AND kind = 'periodic'"
        self.wait("the feed records equity", lambda: len(self.rows(ready)) > 1)
        (self.work / "answer-late").touch()  # TD-75: the bot's first approval reaches it too late
        self.starts_with_the_approval()
        self.wait("the bot places two approved entries", lambda: self.bot_orders() == 2, 90)
        placed = {("BTC/USDT", "buy", "submitted"), ("ETH/USDT", "buy", "submitted")}
        self.wait("both are on record as open orders", lambda: set(self.orders()) == placed, 30)
        self.late_answer()
        self.look("waiting")
        for symbol in ("BTCUSDT", "ETHUSDT"):  # they rest at the bid; one tick down fills them
            market.prices[symbol] -= D("0.01")
        self.wait("both fill and reach the books", lambda: len(self.fills()) == 2)
        self.agree("after two entries")
        self.market_gate()
        size = market.candle_size
        self.check("the bot runs on the approved candle size", size == CANDLES, size)

        # Both positions fall 1%, above their stops: equity must show it while they are open.
        market.prices |= {"BTCUSDT": D("49500"), "ETHUSDT": D("1980")}
        self.wait("equity shows an open position's loss", self.equity_is_current, 30)
        self.check("the loss is not realised yet", len(self.fills()) == 2, f"{self.equity():.2f}")

        limit = "SELECT max(risk_amount), max(quantity * entry_price) FROM risk_approvals"
        risked, largest = self.rows(limit + " WHERE account_id = :a AND decision = 'approve'")[0]
        self.check("no entry risks more than 0.5% (50 USDT)", risked <= 50, f"{risked:.2f}")
        self.check("no entry is above 30% (3,000 USDT)", largest <= 3000, f"{largest:.2f}")
        self.wait("each position's stop is on record", lambda: len(self.orders()) == 4, 30)
        self.look("holding")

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
        starts = self.said("launcher: starting the bot")
        control("restart", BOT)
        self.wait(
            "the bot restarts with two open positions",
            lambda: self.said("launcher: starting the bot") > starts and self.reports(self.version),
        )
        self.agree("after the bot's restart")
        self.changed_configuration()

        self.losses()
        self.silent_bot()

    def market_gate(self) -> None:
        """S4-28 step 2: a second risk service whose gate is **not** stubbed. Its synthetic
        thresholds are for the order book, the data's age and the exchange, so these must come from
        the running feed. The other checks refuse, as in production; no candles are stored here."""
        self.service("gate", "create_with_gate", GATE_PORT)
        words = {"spread", "depth", "liquidity", "data", "exchange"}

        def reasons() -> list[str]:
            return self.direct("BNB/USDT", "500", "484", GATE_PORT).split(",")

        def market_words() -> list[str]:
            return [reason for reason in reasons() if reason.split("_")[0] in words]

        self.wait("the unstubbed gate answers", lambda: "regime_not_configured" in reasons(), 30)
        found = reasons()
        self.check(
            "the strategy's losses since its approval satisfy it, from the running books",
            not any("strategy_pause" in reason for reason in found),
            ",".join(found),
        )
        self.check(
            "the feed's order book, data age and exchange status satisfy the unstubbed gate",
            not market_words() and "volatility_input_unavailable" in found,
            ",".join(found),
        )
        self.check(
            "the approved test of the code that runs satisfies it",
            not any(reason.startswith("strategy_") for reason in found),
            ",".join(found),
        )
        other = self.direct("BNB/USDT", "500", "484.01", GATE_PORT, "0" * 64)
        self.check(
            "a bot that runs other code than was tested is refused",
            "strategy_approved_input_unavailable" in other.split(","),
            other,
        )
        self.market.halted = {"BNBUSDT"}
        self.wait(
            "a pair that stops trading is refused",
            lambda: market_words() == ["exchange_unhealthy"],
            40,
        )
        self.market.halted = set()
        self.wait("and accepted again once it trades", lambda: not market_words(), 40)
        self.stop("gate")

    def said(self, words: str) -> int:
        return control("logs", BOT).count(words)

    def reports(self, version: int) -> bool:
        """The running bot's own latest heartbeat names this approved version."""
        beats = self.beats()
        return bool(beats) and f"{STRATEGY} version {version} (approved)" in beats[-1]

    def starts_with_the_approval(self) -> None:
        """S4-23: cash while nothing is in force, then exactly the approved configuration."""
        cash = "cash: no_approved_configuration"
        self.wait(
            "with nothing approved the bot runs in cash and says so",
            lambda: any(cash in line for line in self.beats()),
        )
        self.approve("1")
        answer = self.client().configurations()
        self.check(
            "a new approval is not handed over during its 24 hours",
            answer is not None and answer["configurations"] == [],
        )
        time.sleep(20)  # longer than the launcher waits between two questions
        self.check("the bot is still in cash, whatever the signals", self.bot_orders() == 0)
        self.two_days_pass()
        self.wait("in force, the bot reports the approved version", lambda: self.reports(1))

    def two_days_pass(self) -> None:
        """For the approvals: every one of them moves back."""
        self.rows(
            "UPDATE config_approvals SET approved_at = approved_at - interval '2 days',"
            " effective_at = effective_at - interval '2 days',"
            " withdrawn_at = withdrawn_at - interval '2 days' WHERE account_id = :a"
        )

    def withdrawn(self) -> None:
        """TD-48: with a position open the owner withdraws the configuration. The bot goes to cash,
        and the stop still closes the position. The same content then waits 24 hours again."""
        self.rules_change()
        self.withdraw()
        cash = "cash: no_approved_configuration"
        self.wait("a withdrawal puts the bot in cash", lambda: cash in self.beats()[-1])
        self.check("the open position is kept", self.bot_money()[1]["ETH"] > 0)
        # S2-16: only the risk service's copy of the configuration is unsafe; the bot's is not.
        self.engine_config(force_entry_enable=True)
        self.check(
            "an unverified environment refuses an entry",
            (why := self.direct("BNB/USDT", "500", "484.5"))
            == "environment_unverified,environment:engine_config_refused",
            why,
        )
        self.market.stop_falls["ETHUSDT"] = D("1945")
        self.wait(
            "a fall still closes ETH and reaches the books, environment unverified or not",
            lambda: len(self.fills()) == 4,
        )
        sold = "SELECT order_type FROM practice_orders WHERE account_id = :a AND side = 'sell'"
        sold += " AND symbol = 'ETH/USDT' AND state = 'filled'"
        self.check("by its resting stop", (how := self.rows(sold)) == [("stop",)], str(how))
        self.check(
            "while its order rules still differ",
            ("exchange_rules_changed", "warning") in self.alerts(),
        )
        self.market.steps = {}
        over = lambda: ("exchange_rules_changed", "warning") not in self.alerts()  # noqa: E731
        self.wait("the alert ends when the rules are equal again", over, 40)
        self.engine_config()
        self.approve("0.9")
        answer = self.client().configurations()
        self.check(
            "approving the same again waits 24 hours, and nothing older returns",
            answer is not None and answer["configurations"] == [],
        )
        self.two_days_pass()
        self.wait("then the bot runs version 3", lambda: self.reports(3))

    def rules_change(self) -> None:
        """TD-69: Binance changes the quantity step of ETH while the account holds ETH. It stays
        changed until the stop has closed the position, which it may not prevent."""
        alert = ("exchange_rules_changed", "warning")
        self.check("equal order rules raise no alert", alert not in self.alerts())
        self.market.steps = {"ETHUSDT": "0.00100000"}
        self.wait(
            "a changed quantity step refuses entries for its pair",
            lambda: self.direct("ETH/USDT", "2000", "1938") == "exchange_rules_changed",
            40,
        )
        self.wait("and raises one alert", lambda: alert in self.alerts(), 40)
        self.check(
            "which names the pair and the rule",
            self.rows("SELECT detail FROM alerts WHERE account_id = :a AND kind = :k", k=alert[0])
            == [("eth_usdt_step_size",)],
        )

    def beats(self) -> list[str]:
        return [line for line in control("logs", BOT).splitlines() if "Bot heartbeat" in line]

    def changed_configuration(self) -> None:
        """S4-23: a lower allocation is in force at once; the bot changes to it by itself."""
        self.approve("0.9")
        self.wait("the bot changes to version 2 with two open positions", lambda: self.reports(2))
        self.agree("after the change of configuration")
        self.version = 1
        self.check(
            "a request that still names version 1 is refused",
            "strategy_config_not_effective" in (why := self.direct("BNB/USDT", "500", "484")),
            why,
        )
        self.version = 2

    def losses(self) -> None:
        market = self.market
        # An exit while the risk service is down: the bot exits, the report arrives later.
        # The bot restarts, so it places a new stop. The price falls the moment after, and in the
        # same loop the bot replaces that stop by a market exit (TD-51).
        self.stop("risk")
        control("stop", BOT)
        market.falls["BTCUSDT"] = D("48620")
        control("start", BOT)
        up = lambda: control("logs", BOT).count("Changing state to: RUNNING") > 2  # noqa: E731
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
        self.withdrawn()
        market.signals.add("BNBUSDT")
        market.exits.add("ETHUSDT")  # closed by now: its entry is recorded, but never asked for
        self.wait("below 2% a third trade is still approved", lambda: self.open_buys() == 1, 90)
        self.halted_entry()
        # One move fills the entry and is already below its stop, before any stop is placed.
        market.prices["BNBUSDT"] = D("486.20")
        self.wait("it fills and reaches the books", lambda: len(self.fills()) >= 5)
        self.wait("it is closed at once, not at the 10% backstop", lambda: len(self.fills()) == 6)
        self.agree("after three exits")
        self.the_day_is_over()

    def the_day_is_over(self) -> None:
        market = self.market
        market.signals.add("BTCUSDT")  # sold first, so Freqtrade unlocks it first
        cash = self.balances()["USDT"]
        self.check("the day has lost more than 2%", cash < CAPITAL * D("0.98"), f"{cash:.2f}")
        self.wait(
            "the bot's next entry is refused by the 2% daily loss limit",
            lambda: any("daily_loss_limit" in self.refusals(p) for p in PAIRS),
            330,  # Freqtrade leaves a pair alone until the candle after its exit
        )
        # TD-62: also when the bot asks before the feed's next round has seen the last sale.
        placed = [o for o in self.orders() if o[1] == "buy" and o[2] == "submitted"]
        self.check("no entry was placed between the loss and that refusal", not placed, placed)
        # Unknown equity refuses with the same reason, so the recorded cause is checked too.
        pauses = [
            r[0] for r in self.rows("SELECT reason FROM daily_loss_pauses WHERE account_id = :a")
        ]
        self.check(
            "the cause is the loss, with equity known", pauses == ["daily_loss_limit"], pauses
        )
        self.check("equity was known at that moment", self.equity() > 0, self.equity())
        # The feed records every ten seconds: the last sale may be newer than its last round.
        self.wait("and the next round has it at the books' value", self.equity_is_current, 20)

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
        self.signals_on_record()
        placed = self.rows("SELECT count(*) FROM orders WHERE account_id = :a")[0][0]
        self.check("no exchange order was recorded", placed == 0)
        self.look("halted")

    def signals_on_record(self) -> None:
        recorded = lambda: not self.unrecorded_signals()  # noqa: E731
        self.wait("every signal the bot asked about is on record once, as asked", recorded, 30)
        seen = list(self.signals().values())
        filled = sum(found == ("approved", set(), "filled") for found in seen)
        self.check("three signals show their filled order", filled == 3, filled)
        shown: dict[tuple[str, str], list[set[str]]] = {}
        for (pair, version, _), (outcome, reasons, _) in self.signals().items():
            if outcome == "refused":
                shown.setdefault((pair, version), []).append(reasons)
        due = self.lasting_refusals()
        self.check(
            "refused signals show the limit that refused them",
            {"exposure_cap_total"} in due.values()  # the third entry, and the day's end
            and any(pair == "BTC/USDT" for pair, _ in due)
            and all(reasons in shown.get(key, []) for key, reasons in due.items()),
            due,
        )
        # ETH signals an exit beside its entry since its sale: never asked for, in any candle.
        never = ("not_asked", {"exit_signal"}, None)
        self.check("and some were never asked for", never in seen, seen)

    def late_answer(self) -> None:
        """TD-75: the approval that came too late was given back, and its pair entered all the
        same: without the report the pair is refused for fifteen minutes."""
        self.check("one approval was answered too late", not (self.work / "answer-late").exists())
        found = self.rows(
            "SELECT late.symbol, count(o.order_ref) FROM practice_unused_approvals u"
            " JOIN risk_approvals late ON late.id = u.approval_id AND late.decision = 'approve'"
            " LEFT JOIN practice_orders o ON o.account_id = u.account_id AND o.side = 'buy'"
            " AND o.symbol = late.symbol WHERE u.account_id = :a GROUP BY late.symbol"
        )
        self.check("the bot gave it back and entered that pair", [n for _, n in found] == [1])

    def halted_entry(self) -> None:
        """A halt while the third entry waits: the bot cancels it, and asks again once cleared."""
        self.rows("SELECT halt_apply(:a, 'L2', 'end-to-end check', 'practice e2e', NULL)")
        self.wait("a halt cancels the entry that has not filled", lambda: self.open_buys() == 0, 30)
        cancelled = lambda: ("BNB/USDT", "buy", "cancelled") in self.orders()  # noqa: E731
        self.wait("the record shows it cancelled", cancelled, 30)
        self.clear_halt()
        self.wait("once cleared, the entry is approved again", lambda: self.open_buys() == 1, 150)

    def clear_halt(self) -> None:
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

    def alerts(self) -> set[tuple[str, str]]:
        """What is wrong now, as the dashboard would show it."""
        live = "SELECT kind, severity FROM alerts WHERE account_id = :a AND resolved_at IS NULL"
        return {(kind, severity) for kind, severity in self.rows(live)}

    def measure_reports(self) -> None:
        heard = "SELECT heard_at FROM bot_heartbeats WHERE account_id = :a"
        last: datetime | None = None
        while True:
            for (at,) in self.rows(heard):
                if last is not None and last > self.risk_since:  # it cannot be heard before that
                    self.longest = max(self.longest, (at - last).total_seconds())
                last = at
            time.sleep(1)

    def silent_bot(self) -> None:
        """S6-16: the bot dies, and nobody but the risk service is there to notice."""
        silences = "SELECT count(*) FROM alerts WHERE account_id = :a AND kind = 'bot_silent'"
        self.check("the running bot was never called silent", self.rows(silences)[0][0] == 0)
        self.check("and its launcher never ended it as silent", not self.said("; ending it"))
        pause = f"{self.longest:.0f} s"
        hashed = re.findall(r"hashed the strategy code in \d+ ms", control("logs", BOT))
        # On Windows the bot's container reads these files from the computer's own disk.
        say(f"NOTE  the bot's launcher {', '.join(hashed) or 'did not hash the strategy code'}")
        say(f"NOTE  its longest pause between two reports, its restarts included  [{pause}]")
        halted = "SELECT set_by FROM halt_state WHERE account_id = :a AND halted AND level = 'L2'"
        control("kill", BOT)
        self.clear_halt()
        warned = lambda: ("bot_silent", "warning") in self.alerts()  # noqa: E731
        self.wait("a killed bot raises its first alert within 60 seconds", warned, 60)
        self.check("which halts nothing yet", not self.rows(halted))
        by_the_service = lambda: [tuple(r) for r in self.rows(halted)] == [("risk service",)]  # noqa: E731
        self.wait(
            "a killed bot halts its account within two and a half minutes", by_the_service, 150
        )
        self.wait("with a critical alert", lambda: ("bot_silent", "critical") in self.alerts(), 20)
        told = "SELECT notices FROM alerts WHERE account_id = :a AND kind = 'bot_silent'"
        self.wait("which was told twice, on one row", lambda: self.rows(told) == [(2,)], 20)

    def main(self) -> int:
        try:
            self.setup()
            self.market.serve()
            self.risk_service()
            self.practice_feed()
            if self.screens:
                self.screens.start()
            if self.has_bot:
                self.bot()
            self.scenario()
        finally:
            if self.has_bot:
                (self.work / "bot.log").write_text(control("logs", BOT, check=False))
                control("remove", BOT, check=False)
            for name in list(self.children):
                self.stop(name)
            if self.failed:
                say(f"logs: {self.work}")
        leaked = any(self.key in p.read_text(errors="ignore") for p in self.work.glob("*.log"))
        self.check("the service key is in no log", not leaked)
        if self.screens:
            shown = "".join(p.read_text(errors="ignore") for p in self.work.glob("*.log"))
            leaks = any(secret in shown for secret in self.screens.secrets())
            self.check("no sign-in secret is in a log", not leaks)
        leaked = any(SIGNAL_VOLUME in p.read_text(errors="ignore") for p in self.work.glob("*.log"))
        self.check("the approved parameter's value is in no log", not leaked)
        say("some checks failed" if self.failed else "all checks passed")
        if not self.failed:
            shutil.rmtree(self.work, ignore_errors=True)
        return 1 if self.failed else 0


def control(action: str, name: str, check: bool = True) -> str:
    """One of ``ACTIONS`` on the bot or the database."""
    if ASKED:
        return ask(action, name, check=check)
    return docker(*ACTIONS[action], name, check=check)


def ask(action: str, name: str, env: dict[str, str] | None = None, check: bool = True) -> str:
    who = "bot" if name == BOT else "database"
    say(ASK + json.dumps({"do": action, "to": who, "env": env or {}}))
    answer = json.loads(sys.stdin.readline())
    if check and answer["code"]:
        raise SystemExit(f"{action} {who} failed: {answer['out'][-500:]}")
    return str(answer["out"])


def docker(*args: str, check: bool = True, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(  # noqa: S603 - fixed arguments; the key only in the environment # nosec B603
        [shutil.which("docker") or "docker", *args],
        env={**os.environ, **(env or {})},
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
    code = Run(os.environ["DATABASE_URL"], screens="--screens" in sys.argv[1:]).main()
    say(f"({timedelta(seconds=int(time.monotonic() - began))})")
    sys.exit(code)
