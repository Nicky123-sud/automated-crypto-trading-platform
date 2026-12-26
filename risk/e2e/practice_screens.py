"""The dashboard beside the practice end-to-end run (S7-09 Part A, #335).

``practice_run.py --screens`` starts the real API and the built dashboard on the run's throwaway
database and, at three moments of the run, has Playwright read the screens in Chromium
(``web/e2e-practice``) and compare them with the books and the simulated bot. Nothing is written
through the dashboard but the sign-in.

It needs Redis (``REDIS_URL``) and a built dashboard (``pnpm --filter web build``). Its user is the
run's own: made up here, in a database that had no users, with secrets that exist only in this
process and in one file (mode 0600) that Playwright reads.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Final

import psycopg
from sqlalchemy import text

from tradeapi.auth import pii
from tradeapi.auth.crypto import email_hash, seal_totp_secret
from tradeapi.auth.passwords import Passwords
from tradeapi.auth.totp import new_secret

if TYPE_CHECKING:
    from practice_run import Run

ROOT: Final = Path(__file__).resolve().parents[2]
WEB: Final = ROOT / "web"
SITE: Final = "http://localhost:3000"
API: Final = "http://127.0.0.1:8000"  # the address the dashboard's build has by default
BOT_PORT: Final = 18080
LOOK_SECONDS: Final = 180


class Screens:
    def __init__(self, run: Run) -> None:
        self.run = run
        self.keys = {name: secrets.token_bytes(32) for name in ("TOTP_KEK", "PII_KEK")}
        self.hmac = secrets.token_urlsafe(32)
        self.password = secrets.token_urlsafe(18)
        self.bot_login = ("practice-e2e", secrets.token_urlsafe(24))
        self.totp_secret = new_secret()
        self.users_file = run.work / "users.json"

    def bot_api(self) -> tuple[dict[str, object], dict[str, str]]:
        """The settings and environment that give the bot its own read API on this machine."""
        name, password = self.bot_login
        return (
            {"enabled": True, "listen_ip_address": "127.0.0.1", "listen_port": BOT_PORT},
            {
                "FREQTRADE__API_SERVER__USERNAME": name,
                "FREQTRADE__API_SERVER__PASSWORD": password,
                "FREQTRADE__API_SERVER__JWT_SECRET_KEY": secrets.token_urlsafe(32),
            },
        )

    def start(self) -> None:
        """After the run's own set-up: a sign-in for its user, then the API and the dashboard."""
        self._sign_up()
        plain = self.run.owner_url.replace("postgresql+psycopg://", "postgresql://", 1)
        with psycopg.connect(plain) as raw, raw.cursor() as cur:
            api_url = self.run.login(cur, "provision-api-login")
        name, password = self.bot_login
        self.run.spawn(
            "api",
            *("uvicorn", "tradeapi.app:create_app_from_env", "--factory"),
            *("--host", "127.0.0.1", "--port", API.rsplit(":", 1)[1], "--no-access-log"),
            DATABASE_URL=api_url,
            API_ENV="local",
            WEB_ORIGINS=SITE,
            **{key: base64.b64encode(value).decode() for key, value in self.keys.items()},
            AUTH_HMAC_KEY=self.hmac,
            TRADING_MODE="paper",
            TRADEPLAT_ENGINE_CONFIG=str(ROOT / "engine" / "config" / "config.dry-run.json"),
            FREQTRADE_DRYRUN_ACCOUNT_ID=str(self.run.account),
            FREQTRADE_API_URL=f"http://127.0.0.1:{BOT_PORT}",
            FREQTRADE_API_USERNAME=name,
            FREQTRADE_API_PASSWORD=password,
        )
        self._dashboard()
        self.run.wait("the API and the dashboard are up", self._up, 60)

    def _dashboard(self) -> None:
        """The production build, started as web/Dockerfile starts it."""
        server = WEB / ".next" / "standalone" / "web"
        if not (server / "server.js").is_file():
            raise SystemExit("build the dashboard first: pnpm --filter web build")
        shutil.copytree(WEB / ".next" / "static", server / ".next" / "static", dirs_exist_ok=True)
        with (self.run.work / "web.log").open("ab") as log:
            self.run.children["web"] = subprocess.Popen(  # noqa: S603 - fixed arguments
                [
                    shutil.which("node") or "node",
                    *("--import", (WEB / "forwarded-for-preload.mjs").as_uri()),
                    str(server / "server.js"),
                ],
                env={
                    "PATH": os.environ["PATH"],
                    "NODE_ENV": "production",
                    "NEXT_TELEMETRY_DISABLED": "1",
                    "API_ORIGIN": API,
                    "HOSTNAME": "127.0.0.1",
                    "PORT": SITE.rsplit(":", 1)[1],
                },
                stdout=log,
                stderr=log,
            )

    def _up(self) -> bool:
        try:
            with urllib.request.urlopen(f"{SITE}/api/v1/ready", timeout=3) as answer:  # noqa: S310
                return bool(answer.status == 200)
        except (OSError, urllib.error.URLError):
            return False

    def _sign_up(self) -> None:
        """Give the run's user an email, a password and an authenticator, sealed as the API does."""
        email = f"practice-{secrets.token_hex(6)}@example.invalid"
        user, secret = self.run.user, self.totp_secret
        dek, wrapped = pii.new_user_keys(self.keys["PII_KEK"], user)
        sealed = pii.seal_email(dek, user, email)
        totp = seal_totp_secret(self.keys["TOTP_KEK"], user, secret)
        with self.run.db.begin() as conn:
            conn.execute(
                text(
                    "UPDATE users SET email_hash = :eh, email_ct = :ec, email_nonce = :en,"
                    " password_hash = :h WHERE id = :u"
                ),
                {
                    "u": user,
                    "eh": email_hash(self.hmac.encode(), email),
                    "ec": sealed.ciphertext,
                    "en": sealed.nonce,
                    "h": Passwords().hash(self.password),
                },
            )
            conn.execute(
                text(
                    "INSERT INTO user_data_keys (user_id, wrapped_dek, nonce, kek_version)"
                    " VALUES (:u, :w, :n, :v)"
                ),
                {"u": user, "w": wrapped.wrapped, "n": wrapped.nonce, "v": wrapped.kek_version},
            )
            conn.execute(
                text(
                    "INSERT INTO totp_secrets (user_id, ciphertext, nonce, key_version)"
                    " VALUES (:u, :c, :n, :v)"
                ),
                {"u": user, "c": totp.ciphertext, "n": totp.nonce, "v": totp.key_version},
            )
        signed_up = {
            "label": "A",
            "email": email,
            "password": self.password,
            "totp_secret": secret,
            "user_id": str(user),
            "account_id": str(self.run.account),
            "account_name": "practice e2e",
        }
        self.users_file.touch(mode=0o600)
        self.users_file.write_text(json.dumps([signed_up]))

    def look(self, moment: str) -> None:
        began = time.monotonic()
        same = self.compare(moment, self.facts())
        took = f"{time.monotonic() - began:.0f} s"
        self.run.check(f"the dashboard shows it: {moment}", same, took)

    def facts(self) -> dict[str, object]:
        """What is really recorded: the account's orders and fills, and the bot's own money."""
        orders = self.run.rows(
            "SELECT o.symbol, o.side, o.order_type, o.state, o.quantity, o.price,"
            " coalesce((SELECT sum(f.quantity) FROM practice_fills f"
            "  WHERE f.account_id = o.account_id AND f.fill_ref = o.order_ref), 0)"
            " FROM practice_orders o WHERE o.account_id = :a ORDER BY o.placed_at DESC, o.id DESC"
        )
        fills = self.run.rows(
            "SELECT quantity, price, fee FROM practice_fills WHERE account_id = :a"
            " ORDER BY filled_at DESC, id DESC"
        )
        names = ("pair", "side", "type", "state", "quantity", "price", "filled")
        cash = self.run.bot_money()[0]
        return {
            "orders": [
                {
                    name: value if isinstance(value, str) else f"{value or 0:f}"
                    for name, value in zip(names, order, strict=True)
                }
                for order in orders
            ],
            "fills": [
                dict(zip(("quantity", "price", "fee"), (f"{v:f}" for v in fill), strict=True))
                for fill in fills
            ],
            # The bot's own money, from its own orders: right only while it holds no coin.
            "cash": f"{cash:.2f}",
            "profit": f"{cash - self.run.capital:.2f}",
        }

    def compare(self, moment: str, facts: dict[str, object]) -> bool:
        """Playwright reads the screens of this moment: do they show exactly these facts?"""
        state = self.run.work / f"screens-{moment}.json"
        state.write_text(json.dumps(facts))
        done = subprocess.run(  # noqa: S603 - fixed arguments
            [
                shutil.which("node") or "node",
                str(WEB / "node_modules" / "@playwright" / "test" / "cli.js"),
                *("test", "--config", "playwright.practice.config.ts"),
            ],
            cwd=WEB,
            env={
                **os.environ,
                "E2E_BASE_URL": SITE,
                "E2E_USERS_FILE": str(self.users_file),
                "PRACTICE_MOMENT": moment,
                "PRACTICE_FACTS": str(state),
            },
            capture_output=True,
            text=True,
            timeout=LOOK_SECONDS,
            check=False,
        )
        (self.run.work / f"playwright-{moment}.log").write_text(done.stdout + done.stderr)
        return done.returncode == 0

    def secrets(self) -> list[str]:
        keys = [base64.b64encode(key).decode() for key in self.keys.values()]
        return [self.password, self.bot_login[1], self.hmac, self.totp_secret, *keys]
