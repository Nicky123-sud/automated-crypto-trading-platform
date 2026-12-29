"""Unit tests for db/roles.py (S2-02). No database needed; the DB-backed login test is in
test_isolation.py."""

from __future__ import annotations

import base64
import hashlib
import hmac
from collections.abc import Sequence

import pytest
from psycopg import sql

from db import roles

# Built at runtime so no credential-shaped literal sits in the source.
PASSWORD = "pw-" + "Ab9_" * 6
URL = "postgresql+psycopg://owner_role:owner-placeholder@127.0.0.1:1/none"


class FakeCursor:
    """Records statements; answers the two pg_roles lookups from ``existing``."""

    def __init__(self, existing: set[str]) -> None:
        self.existing = existing
        self.statements: list[str] = []
        self._row: tuple[object, ...] | None = None

    def execute(self, query: sql.Composed | str, params: Sequence[object] | None = None) -> None:
        text = query if isinstance(query, str) else query.as_string(None)
        self.statements.append(text)
        if "FROM pg_roles" in text:
            assert params is not None
            self._row = (1,) if params[0] in self.existing else None
            return
        if text.startswith("CREATE ROLE"):
            self.existing.add(roles.LOGIN_ROLE)

    def fetchone(self) -> tuple[object, ...] | None:
        return self._row


def test_creates_then_updates_idempotently() -> None:
    cur = FakeCursor({roles.GROUP_ROLE})
    assert roles.provision_api_login(cur, PASSWORD) == "created"
    assert roles.provision_api_login(cur, PASSWORD) == "updated"
    ddl = [s for s in cur.statements if "pg_roles" not in s]
    assert ddl[0].startswith('CREATE ROLE "api_login" LOGIN NOBYPASSRLS INHERIT NOSUPERUSER')
    assert ddl[1] == 'GRANT "api_app" TO "api_login"'
    assert ddl[2].startswith('ALTER ROLE "api_login" LOGIN NOBYPASSRLS INHERIT NOSUPERUSER')
    assert ddl[3] == 'GRANT "api_app" TO "api_login"'


def test_plaintext_password_never_sent_to_the_server() -> None:
    cur = FakeCursor({roles.GROUP_ROLE})
    roles.provision_api_login(cur, PASSWORD)
    sent = "\n".join(cur.statements)
    assert PASSWORD not in sent
    assert "PASSWORD 'SCRAM-SHA-256$4096:" in sent


def test_refuses_before_migrations() -> None:
    cur = FakeCursor(set())
    with pytest.raises(roles.NotMigratedError):
        roles.provision_api_login(cur, PASSWORD)
    assert not any(s.startswith(("CREATE", "ALTER")) for s in cur.statements)


def test_scram_verifier_matches_rfc_construction() -> None:
    salt = bytes(range(16))
    verifier = roles.scram_sha256_verifier(PASSWORD, salt)
    method, rest = verifier.split("$", 1)
    iter_salt, keys = rest.split("$")
    iterations, salt_b64 = iter_salt.split(":")
    stored_b64, server_b64 = keys.split(":")
    assert method == "SCRAM-SHA-256"
    assert int(iterations) == 4096
    assert base64.b64decode(salt_b64) == salt
    salted = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt, 4096)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    assert base64.b64decode(stored_b64) == hashlib.sha256(client_key).digest()
    assert base64.b64decode(server_b64) == hmac.new(salted, b"Server Key", hashlib.sha256).digest()


def test_salt_is_random_by_default() -> None:
    assert roles.scram_sha256_verifier(PASSWORD) != roles.scram_sha256_verifier(PASSWORD)


@pytest.mark.parametrize(
    "env",
    [
        {"DATABASE_URL": URL},
        {"DATABASE_URL": URL, "API_DB_PASSWORD": ""},
        {"DATABASE_URL": URL, "API_DB_PASSWORD": "short"},
        {"DATABASE_URL": URL, "API_DB_PASSWORD": "has spaces and @ signs, url-unsafe!!"},
    ],
)
def test_missing_or_invalid_password_exits_naming_only_the_variable(
    env: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert roles.main(["provision-api-login"], env) == roles.EXIT_BAD_SETTINGS
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err.strip() == "db.roles: missing or invalid setting: API_DB_PASSWORD"


def test_missing_url_exits_naming_only_the_variable(capsys: pytest.CaptureFixture[str]) -> None:
    code = roles.main(["provision-api-login"], {"API_DB_PASSWORD": PASSWORD})
    assert code == roles.EXIT_BAD_SETTINGS
    out = capsys.readouterr()
    assert "DATABASE_URL" in out.err
    assert PASSWORD not in out.err + out.out


def test_url_scheme_is_normalised_for_psycopg() -> None:
    assert roles.read_url({"DATABASE_URL": URL}).startswith("postgresql://owner_role:")
    with pytest.raises(roles.SettingError):
        roles.read_url({"DATABASE_URL": "mysql://x"})


def test_main_reports_outcome_without_the_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cur = FakeCursor({roles.GROUP_ROLE})

    class FakeConn:
        def __enter__(self) -> FakeConn:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def cursor(self) -> FakeConn:
            return self

        def execute(
            self, query: sql.Composed | str, params: Sequence[object] | None = None
        ) -> None:
            cur.execute(query, params)

        def fetchone(self) -> tuple[object, ...] | None:
            return cur.fetchone()

    monkeypatch.setattr("db.roles.psycopg.connect", lambda url: FakeConn())
    env = {"DATABASE_URL": URL, "API_DB_PASSWORD": PASSWORD}
    assert roles.main(["provision-api-login"], env) == 0
    assert roles.main(["provision-api-login"], env) == 0
    out = capsys.readouterr()
    assert out.out.splitlines() == ["db.roles: api_login created", "db.roles: api_login updated"]
    assert PASSWORD not in out.out + out.err


def test_main_refuses_before_migrations(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def not_migrated(_: object, __: str, spec: roles.LoginSpec) -> roles.Outcome:
        raise roles.NotMigratedError(spec.group)

    class Conn:
        def __enter__(self) -> Conn:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def cursor(self) -> Conn:
            return self

    monkeypatch.setattr("db.roles.psycopg.connect", lambda url: Conn())
    monkeypatch.setattr(roles, "provision_login", not_migrated)
    env = {"DATABASE_URL": URL, "API_DB_PASSWORD": PASSWORD}
    assert roles.main(["provision-api-login"], env) == roles.EXIT_NOT_MIGRATED
    assert "alembic upgrade head" in capsys.readouterr().err


def test_the_risk_login_is_provisioned_like_the_api_login() -> None:
    """S4-02: risk_login, a member of risk_app, with its own password variable."""
    spec = roles.LOGINS["provision-risk-login"]
    assert (spec.login, spec.group, spec.secret_env_name) == (
        "risk_login",
        "risk_app",
        "RISK_DB_PASSWORD",
    )
    cur = FakeCursor({"risk_app"})
    assert roles.provision_login(cur, PASSWORD, spec) == "created"
    joined = " ".join(str(s) for s in cur.statements)
    assert "risk_login" in joined and "risk_app" in joined and PASSWORD not in joined


def test_the_risk_login_reads_its_own_password_variable(
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = {"DATABASE_URL": URL, "API_DB_PASSWORD": PASSWORD}  # the risk password is missing
    assert roles.main(["provision-risk-login"], env) == roles.EXIT_BAD_SETTINGS
    assert "RISK_DB_PASSWORD" in capsys.readouterr().err


def test_the_market_login_is_a_member_of_its_own_group() -> None:
    """S3-15: the market-data services share no role with anything that knows an account."""
    spec = roles.LOGINS["provision-market-login"]
    assert (spec.login, spec.group, spec.secret_env_name) == (
        "market_login",
        "market_app",
        "MARKET_DB_PASSWORD",
    )


def test_the_verdict_login_is_a_member_of_its_own_group() -> None:
    """S4-28: who records a verdict holds no research, risk or API right."""
    spec = roles.LOGINS["provision-verdict-login"]
    assert (spec.login, spec.group, spec.secret_env_name) == (
        "verdict_login",
        "verdict_app",
        "VERDICT_DB_PASSWORD",
    )


def test_the_feed_login_is_a_member_of_its_own_group() -> None:
    """TD-42: the practice feed never connects as the risk service."""
    spec = roles.LOGINS["provision-feed-login"]
    assert (spec.login, spec.group, spec.secret_env_name) == (
        "feed_login",
        "feed_app",
        "FEED_DB_PASSWORD",
    )
    cur = FakeCursor({"feed_app"})
    assert roles.provision_login(cur, PASSWORD, spec) == "created"
    assert not any("risk_app" in s for s in cur.statements)
