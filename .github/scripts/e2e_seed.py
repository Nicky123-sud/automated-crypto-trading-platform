"""S2-11 end-to-end fixtures for the CI compose stack: users, one sample run, simulated prices.

Run from the repository root against the stack, with the stack's own secrets::

    DATABASE_URL=<owner connection> TOTP_KEK=... AUTH_HMAC_KEY=... PII_KEK=... \\
        E2E_USERS_FILE=$RUNNER_TEMP/e2e-users.json \\
        uv run --locked python .github/scripts/e2e_seed.py
    # Redis is not published to the host: the prices are written from inside the api container.
    docker compose -f infra/compose/compose.yaml exec -T -e GITHUB_ACTIONS -e CI api \\
        python - --prices-only < .github/scripts/e2e_seed.py

- Four users, each the owner of one account of their own: "E2E Ledger Alpha", "E2E Ledger Bravo",
  "E2E Ledger Charlie" (TD-31, whose password a test changes) and "E2E Ledger Oscar" (TD-41, a
  platform owner),
  sealed exactly as the API seals them (TD-07): random emails under ``example.invalid``, random
  passwords, random TOTP secrets. They are written **only** to ``E2E_USERS_FILE`` (mode 0600,
  the runner's temp directory) for the Playwright suite; nothing about them is printed.
- One research run named ``sample_not_a_result`` (S3-11, #57), for the backtest pages. Every value
  in it is made up: no strategy, backtest or report exists behind it (A32).
- One recorded price per pair is published on the relay's Redis keys and channels with
  ``source: "simulated"`` (A40): the e2e stack never reads a live feed.

It prints counts only. CI only: the stack and every secret are throwaway, generated per run.
It refuses to run (exit 1, nothing written, no database or Redis connection opened) unless
``GITHUB_ACTIONS`` and ``CI`` are both exactly ``"true"``, on both paths: it is on the TD-11
price-writer allow-list only on that condition (owner, 15 Dec 2026). The prices path runs inside
the api container, so the workflow passes both variables with ``exec -e``.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import redis
from sqlalchemy import create_engine, text

from tradeapi.auth import pii
from tradeapi.auth.crypto import email_hash, seal_totp_secret
from tradeapi.auth.passwords import Passwords
from tradeapi.auth.totp import new_secret

PRICES = {  # a recorded snapshot; labelled simulated wherever it is shown
    "BTC/USDT": ("64000.10", "64000.20", "64000.15"),
    "ETH/USDT": ("3100.01", "3100.05", "3100.03"),
    "BNB/USDT": ("580.10", "580.20", "580.15"),
}

# web/e2e/backtests.spec.ts opens this run. Whole numbers and a name that nobody takes for a result.
SAMPLE_RUN_ID = "00000000-0000-4000-8000-00000000057a"
SAMPLE_METRICS = {
    "net_pnl": "-10.00",
    "trade_count": "10",
    "max_drawdown": None,  # a missing value: the page must say unavailable
    "g1_data_coverage": "1",
    "g1_trade_count": "0",
    "g1rule_sideways": "proposed",  # as the runner writes it while #223 is open
}


def require_ci() -> None:
    """Refuse unless this is a GitHub Actions run: both variables exactly "true"."""
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("CI") != "true":
        raise SystemExit(
            "e2e_seed: refused: runs only in GitHub Actions CI"
            ' (GITHUB_ACTIONS and CI must both be "true")'
        )


def _env(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"e2e_seed: {name} is not set")
    return value


def account_name(label: str) -> str:
    """A name no screen text can contain: Playwright's getByText matches case-insensitive
    substrings, and "Account B" matched the overview's "no simulated account bound"."""
    names = {
        "A": "E2E Ledger Alpha",
        "B": "E2E Ledger Bravo",
        "C": "E2E Ledger Charlie",
        "O": "E2E Ledger Oscar",
    }
    return names[label]


def seed_user(engine: object, label: str, keys: dict[str, bytes]) -> dict[str, str]:
    email = f"e2e-{label.lower()}-{secrets.token_hex(6)}@example.invalid"
    password = secrets.token_urlsafe(18)
    secret = new_secret()
    user_id, account_id = uuid.uuid4(), uuid.uuid4()
    dek, wrapped = pii.new_user_keys(keys["pii"], user_id)
    sealed_email = pii.seal_email(dek, user_id, email)
    name = pii.seal_account_name(dek, account_id, user_id, account_name(label))
    totp = seal_totp_secret(keys["totp"], user_id, secret)
    with engine.begin() as conn:  # type: ignore[attr-defined]
        conn.execute(
            text(
                "INSERT INTO users (id, email_hash, email_ct, email_nonce, password_hash,"
                " platform_role) VALUES (:u, :eh, :ec, :en, :h, :r)"
            ),
            {
                "u": user_id,
                "eh": email_hash(keys["hmac"], email),
                "ec": sealed_email.ciphertext,
                "en": sealed_email.nonce,
                "h": Passwords().hash(password),
                "r": "owner" if label == "O" else "none",
            },
        )
        conn.execute(
            text(
                "INSERT INTO user_data_keys (user_id, wrapped_dek, nonce, kek_version)"
                " VALUES (:u, :w, :n, :v)"
            ),
            {"u": user_id, "w": wrapped.wrapped, "n": wrapped.nonce, "v": wrapped.kek_version},
        )
        conn.execute(
            text(
                "INSERT INTO accounts (id, display_name_ct, display_name_nonce,"
                " display_name_key_user) VALUES (:a, :c, :n, :u)"
            ),
            {"a": account_id, "c": name.ciphertext, "n": name.nonce, "u": user_id},
        )
        conn.execute(text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)})
        conn.execute(
            text(
                "INSERT INTO account_memberships (account_id, user_id, role)"
                " VALUES (:a, :u, 'account_owner')"
            ),
            {"a": account_id, "u": user_id},
        )
        conn.execute(
            text(
                "INSERT INTO totp_secrets (user_id, ciphertext, nonce, key_version)"
                " VALUES (:u, :c, :n, :v)"
            ),
            {"u": user_id, "c": totp.ciphertext, "n": totp.nonce, "v": totp.key_version},
        )
    return {
        "label": label,
        "email": email,
        "password": password,
        "totp_secret": secret,
        "user_id": str(user_id),
        "account_id": str(account_id),
        "account_name": account_name(label),
    }


def seed_sample_run(engine: object) -> None:
    def made_up(name: str) -> str:
        return hashlib.sha256(f"sample {name}, not a result".encode()).hexdigest()

    with engine.begin() as conn:  # type: ignore[attr-defined]
        conn.execute(
            text(  # no code_commit: a second missing value
                "INSERT INTO research_artifacts (sha256, kind, size_bytes, backend, object_key)"
                " VALUES (:sha, 'report', 0, 'file', :sha)"
            ),
            {"sha": made_up("report")},
        )
        conn.execute(
            text(
                "INSERT INTO research_runs (id, strategy, run_kind, period_start, period_end,"
                " pairs, config_hash, inputs_hash, artifact_sha256, verdict, metrics)"
                " VALUES (:id, 'sample_not_a_result', 'backtest', '2024-01-01T00:00:00Z',"
                " '2025-01-01T00:00:00Z', ARRAY['BTC/USDT', 'ETH/USDT'], :config, :inputs, :sha,"
                " 'fail', CAST(:metrics AS jsonb))"
            ),
            {
                "id": SAMPLE_RUN_ID,
                "config": made_up("config"),
                "inputs": made_up("inputs"),
                "sha": made_up("report"),
                "metrics": json.dumps(SAMPLE_METRICS),
            },
        )


def publish_prices(client: redis.Redis) -> int:
    now = datetime.now(UTC).isoformat()
    for pair, (bid, ask, last) in PRICES.items():
        message = json.dumps(
            {
                "symbol": pair,
                "bid": bid,
                "ask": ask,
                "last": last,
                "exchange_ts": now,
                "received_ts": now,
                "source": "simulated",
            }
        )
        key = pair.replace("/", "")
        client.set(f"prices:last:{key}", message)
        client.publish(f"prices.{key}", message)
    return len(PRICES)


def main() -> None:
    require_ci()  # first: before any key is read or any connection is opened
    if "--prices-only" in sys.argv:
        published = publish_prices(redis.Redis.from_url(_env("REDIS_URL")))
        print(f"e2e_seed: {published} simulated prices")
        return
    keys = {
        "totp": base64.b64decode(_env("TOTP_KEK")),
        "pii": base64.b64decode(_env("PII_KEK")),
        "hmac": _env("AUTH_HMAC_KEY").encode("utf-8"),
    }
    engine = create_engine(_env("DATABASE_URL"))
    try:
        users = [seed_user(engine, label, keys) for label in ("A", "B", "C", "O")]
        seed_sample_run(engine)
    finally:
        engine.dispose()
    target = Path(_env("E2E_USERS_FILE"))
    target.write_text(json.dumps(users))
    target.chmod(0o600)
    print(f"e2e_seed: {len(users)} users, 1 sample research run")


if __name__ == "__main__":
    main()
