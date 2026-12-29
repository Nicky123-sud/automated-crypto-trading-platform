"""Login-role provisioning (S2-02).

Run once by the operator, with the owner connection, after ``alembic upgrade head``::

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/trading \\
    API_DB_PASSWORD=<random, URL-safe> \\
        uv run python -m db.roles provision-api-login

It creates or updates ``api_login`` (LOGIN, NOBYPASSRLS, INHERIT, member of ``api_app``). Running
it again only updates the role, so it is safe to repeat and is how the password is rotated.

S4-02: ``provision-risk-login`` does the same for the risk service: ``risk_login``, a member of
``risk_app``, with its password in ``RISK_DB_PASSWORD``.

TD-42: ``provision-feed-login``: ``feed_login``, a member of ``feed_app``, for the practice feed,
with its password in ``FEED_DB_PASSWORD``.

S3-15: ``provision-market-login``: ``market_login``, a member of ``market_app``, for the candle
service and the recorder, with its password in ``MARKET_DB_PASSWORD``.

S4-28: ``provision-verdict-login``: ``verdict_login``, a member of ``verdict_app``, for the command
that records the verdict of a strategy test, with its password in ``VERDICT_DB_PASSWORD``.

The password is read from the environment only. It is never printed or logged, never placed in a
migration, and never sent to the server in plaintext: the server receives a SCRAM-SHA-256
verifier computed here, so even a statement log holds no usable password.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import os
import re
import secrets
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal, Protocol

import psycopg
from psycopg import sql

LOGIN_ROLE = "api_login"
GROUP_ROLE = "api_app"
# The name of the environment variable that holds the password, not a password.
LOGIN_SECRET_ENV_NAME = "API_DB_PASSWORD"  # noqa: S105  # nosec B105
URL_VAR = "DATABASE_URL"
# URL-safe, because compose builds DATABASE_URL from it; long enough to be a random secret.
VALID_PASSWORD = re.compile(r"[A-Za-z0-9_-]{16,128}")
SCRAM_ITERATIONS = 4096
EXIT_BAD_SETTINGS = 2
EXIT_NOT_MIGRATED = 3

Outcome = Literal["created", "updated"]


@dataclass(frozen=True)
class LoginSpec:
    """A login role, the group role it inherits, and the variable holding its password."""

    login: str
    group: str
    secret_env_name: str


LOGINS: Final = {
    "provision-api-login": LoginSpec(LOGIN_ROLE, GROUP_ROLE, LOGIN_SECRET_ENV_NAME),
    # S4-02: the risk service's login role. The name of a variable, not a password.
    "provision-risk-login": LoginSpec("risk_login", "risk_app", "RISK_DB_PASSWORD"),  # nosec B106
    # TD-42: the practice feed's own login role, with none of the risk service's rights.
    "provision-feed-login": LoginSpec("feed_login", "feed_app", "FEED_DB_PASSWORD"),  # nosec B106
    # S3-15: the market-data services' login role. It can add market data, nothing else.
    "provision-market-login": LoginSpec("market_login", "market_app", "MARKET_DB_PASSWORD"),  # nosec B106
    # S4-28: records the verdict of a strategy test through one function, and can do nothing else.
    "provision-verdict-login": LoginSpec("verdict_login", "verdict_app", "VERDICT_DB_PASSWORD"),  # nosec B106
}


class Cursor(Protocol):
    def execute(self, query: sql.Composed | str, params: Sequence[object] | None = ...) -> object:
        """Run one statement."""

    def fetchone(self) -> tuple[object, ...] | None:
        """Return the next row."""


class SettingError(ValueError):
    """A required environment variable is missing or invalid. Carries the name only."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


class NotMigratedError(RuntimeError):
    """The ``api_app`` group role does not exist yet."""


def scram_sha256_verifier(password: str, salt: bytes | None = None) -> str:
    """The SCRAM-SHA-256 verifier PostgreSQL stores for ``password`` (RFC 5802, RFC 7677)."""
    salt = salt if salt is not None else secrets.token_bytes(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, SCRAM_ITERATIONS)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()

    def b64(raw: bytes) -> str:
        return base64.b64encode(raw).decode("ascii")

    return f"SCRAM-SHA-256${SCRAM_ITERATIONS}:{b64(salt)}${b64(stored_key)}:{b64(server_key)}"


def read_password(env: Mapping[str, str], name: str = LOGIN_SECRET_ENV_NAME) -> str:
    password = env.get(name, "")
    if not VALID_PASSWORD.fullmatch(password):
        raise SettingError(name)
    return password


def read_url(env: Mapping[str, str]) -> str:
    url = env.get(URL_VAR, "")
    if not url.startswith(("postgresql+psycopg://", "postgresql://")):
        raise SettingError(URL_VAR)
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def provision_api_login(cur: Cursor, password: str) -> Outcome:
    """Create or update ``api_login`` on an owner connection. Does not commit."""
    return provision_login(cur, password, LOGINS["provision-api-login"])


def provision_login(cur: Cursor, password: str, spec: LoginSpec) -> Outcome:
    """Create or update ``spec.login`` on an owner connection. Does not commit."""
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (spec.group,))
    if cur.fetchone() is None:
        raise NotMigratedError(spec.group)
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (spec.login,))
    outcome: Outcome = "created" if cur.fetchone() is None else "updated"
    verb = sql.SQL("CREATE ROLE" if outcome == "created" else "ALTER ROLE")
    cur.execute(
        sql.SQL(
            "{verb} {role} LOGIN NOBYPASSRLS INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE"
            " NOREPLICATION PASSWORD {verifier}"
        ).format(
            verb=verb,
            role=sql.Identifier(spec.login),
            verifier=sql.Literal(scram_sha256_verifier(password)),
        )
    )
    cur.execute(
        sql.SQL("GRANT {group} TO {role}").format(
            group=sql.Identifier(spec.group), role=sql.Identifier(spec.login)
        )
    )
    return outcome


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m db.roles", description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=sorted(LOGINS))
    spec = LOGINS[parser.parse_args(argv).command]
    environ = os.environ if env is None else env
    try:
        url = read_url(environ)
        password = read_password(environ, spec.secret_env_name)
    except SettingError as error:
        print(f"db.roles: missing or invalid setting: {error.name}", file=sys.stderr)  # noqa: T201
        return EXIT_BAD_SETTINGS
    try:
        with psycopg.connect(url) as conn, conn.cursor() as cur:
            outcome = provision_login(cur, password, spec)
    except NotMigratedError:
        print(  # noqa: T201
            f"db.roles: role {spec.group} not found; run `alembic upgrade head` first",
            file=sys.stderr,
        )
        return EXIT_NOT_MIGRATED
    print(f"db.roles: {spec.login} {outcome}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
