"""Create the platform owner, or reset their password and TOTP secret (S2-03).

Run once by the owner, from the repository root, with the owner database connection (like
``db.roles``) and the same auth secrets the API uses::

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/trading \\
    TOTP_KEK=<base64 of 32 bytes> AUTH_HMAC_KEY=<random, >= 32 bytes> \\
        uv run python -m tradeapi.bootstrap_owner --email you@example.com

The password is read with ``getpass`` (never from an argument or environment variable) and must be
at least 12 characters. The TOTP provisioning URI is printed to this terminal once and is never
logged or stored in plain text.

``--reset`` replaces the owner's password and TOTP secret, revokes every session of theirs and
clears their failed-login history (the lockout recovery path, docs/operations/RUNBOOK.md).

``webauthn-reset --email <email>`` (S2-05) is the recovery path for lost or compromised hardware
keys: it revokes every active key of that user with reason ``recovery`` and writes an audit row.
It needs only ``DATABASE_URL`` (the owner connection, never ``api_login``) and prints nothing
secret. The user then registers new keys with a fresh TOTP code::

    DATABASE_URL=... uv run python -m tradeapi.bootstrap_owner webauthn-reset \\
        --email you@example.com

Exit codes: 0 done; 2 bad settings or input; 3 database not migrated; 4 an owner already exists.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr, ValidationError, field_validator
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from tradeapi.auth.crypto import email_hash, normalise_email, seal_totp_secret
from tradeapi.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, Passwords
from tradeapi.auth.totp import new_secret, provisioning_uri
from tradeapi.health import migration_heads
from tradeapi.settings import DATABASE_SCHEMES, AuthSecrets

__all__ = ["EXIT_BAD_INPUT", "EXIT_NOT_MIGRATED", "EXIT_OWNER_EXISTS", "main"]

PROG = "tradeapi.bootstrap_owner"
EXIT_BAD_INPUT = 2
EXIT_NOT_MIGRATED = 3
EXIT_OWNER_EXISTS = 4
OWNER_ACCOUNT = "owner"  # created by migration 0002
VALID_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MAX_EMAIL_LENGTH = 320
CONNECT_TIMEOUT_SECONDS = 10

Prompt = Callable[[str], str]


class BootstrapSettings(AuthSecrets):
    database_url: SecretStr = Field(validation_alias="DATABASE_URL")

    @field_validator("database_url")
    @classmethod
    def _database_scheme(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(DATABASE_SCHEMES):
            raise ValueError("must use the postgresql+psycopg:// scheme")
        return value


class BootstrapError(Exception):
    """A refusal with its exit code. The message is safe to print (never a password or value)."""

    exit_code = EXIT_BAD_INPUT

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InputError(BootstrapError):
    """Bad settings or input."""


class NotMigratedError(BootstrapError):
    """The database is not at the migration head."""

    exit_code = EXIT_NOT_MIGRATED

    def __init__(self) -> None:
        super().__init__(
            "the database is not migrated; run `alembic -c db/alembic.ini upgrade head` first"
        )


class OwnerExistsError(BootstrapError):
    """A platform owner already exists; a second one is refused."""

    exit_code = EXIT_OWNER_EXISTS

    def __init__(self) -> None:
        super().__init__("a platform owner already exists; use --reset to recover it")


def _err(message: str) -> None:
    print(f"{PROG}: {message}", file=sys.stderr)  # noqa: T201


def _out(message: str) -> None:
    print(message)  # noqa: T201


def _settings(env: Mapping[str, str]) -> BootstrapSettings:
    names = ("DATABASE_URL", "TOTP_KEK", "AUTH_HMAC_KEY")
    try:
        return BootstrapSettings.model_validate({k: env[k] for k in names if k in env})
    except ValidationError as error:
        bad = sorted({str(e["loc"][0]) for e in error.errors() if e["loc"]})
        raise InputError(f"missing or invalid setting(s): {', '.join(bad)}") from None


def _email(raw: str) -> str:
    email = normalise_email(raw)
    if len(email) > MAX_EMAIL_LENGTH or not VALID_EMAIL.fullmatch(email):
        raise InputError("--email is not a valid email address")
    return email


def _password(prompt: Prompt) -> str:
    first = prompt("New owner password: ")
    if len(first) < MIN_PASSWORD_LENGTH:
        raise InputError(f"the password must be at least {MIN_PASSWORD_LENGTH} characters")
    if len(first) > MAX_PASSWORD_LENGTH:
        raise InputError(f"the password must be at most {MAX_PASSWORD_LENGTH} characters")
    if prompt("Repeat the password: ") != first:
        raise InputError("the passwords do not match")
    return first


def _migrated(conn: Connection, migrations_dir: Path) -> bool:
    try:
        expected = migration_heads(migrations_dir)
    except Exception:  # an unreadable scripts directory cannot be compared: not migrated
        return False
    try:
        current = frozenset(
            str(v) for v in conn.execute(text("SELECT version_num FROM alembic_version")).scalars()
        )
    except ProgrammingError:
        return False
    return bool(expected) and current == expected


def _audit(conn: Connection, user_id: UUID, **details: object) -> None:
    conn.execute(
        text("SELECT record_auth_event(:u, 'auth.bootstrap', CAST(:d AS jsonb))"),
        {"u": user_id, "d": json.dumps(details, sort_keys=True)},
    )


def _set(conn: Connection, name: str, value: str) -> None:
    conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": name, "v": value})


def _store_totp(conn: Connection, kek: bytes, user_id: UUID, secret: str) -> None:
    sealed = seal_totp_secret(kek, user_id, secret)
    conn.execute(
        text(
            "INSERT INTO totp_secrets (user_id, ciphertext, nonce, key_version)"
            " VALUES (:u, :c, :n, :v)"
            " ON CONFLICT (user_id) DO UPDATE SET ciphertext = EXCLUDED.ciphertext,"
            " nonce = EXCLUDED.nonce, key_version = EXCLUDED.key_version,"
            " last_used_step = NULL, created_at = now()"
        ),
        {"u": user_id, "c": sealed.ciphertext, "n": sealed.nonce, "v": sealed.key_version},
    )


def create_owner(
    conn: Connection, settings: BootstrapSettings, email: str, password_hash: str, secret: str
) -> UUID:
    if conn.execute(text("SELECT 1 FROM users WHERE platform_role = 'owner'")).first():
        raise OwnerExistsError
    if conn.execute(text("SELECT 1 FROM users WHERE email = :e"), {"e": email}).first():
        raise InputError("that email is already registered")
    account_id = conn.execute(
        text("SELECT id FROM accounts WHERE display_name = :n ORDER BY created_at LIMIT 1"),
        {"n": OWNER_ACCOUNT},
    ).scalar_one_or_none()
    if account_id is None:
        raise NotMigratedError
    user_id: UUID = conn.execute(
        text(
            "INSERT INTO users (email, password_hash, platform_role)"
            " VALUES (:e, :h, 'owner') RETURNING id"
        ),
        {"e": email, "h": password_hash},
    ).scalar_one()
    # FORCE RLS binds a non-superuser table owner too: act for the owner account.
    _set(conn, "app.account_id", str(account_id))
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role)"
            " VALUES (:a, :u, 'account_owner')"
        ),
        {"a": account_id, "u": user_id},
    )
    _store_totp(conn, settings.totp_kek_bytes, user_id, secret)
    _audit(conn, user_id, mode="create")
    return user_id


def reset_owner(
    conn: Connection, settings: BootstrapSettings, email: str, password_hash: str, secret: str
) -> UUID:
    user_id: UUID | None = conn.execute(
        text("SELECT id FROM users WHERE email = :e AND platform_role = 'owner'"), {"e": email}
    ).scalar_one_or_none()
    if user_id is None:
        raise InputError("no platform owner has that email")
    conn.execute(
        text("UPDATE users SET password_hash = :h WHERE id = :u"),
        {"h": password_hash, "u": user_id},
    )
    _store_totp(conn, settings.totp_kek_bytes, user_id, secret)
    _set(conn, "app.user_id", str(user_id))
    revoked = conn.execute(
        text("UPDATE sessions SET revoked_at = now() WHERE user_id = :u AND revoked_at IS NULL"),
        {"u": user_id},
    ).rowcount
    # TD-03: device cookies are revoked with the sessions (the owner connection; RLS on user id).
    conn.execute(
        text(
            "UPDATE login_devices SET revoked_at = now() WHERE user_id = :u AND revoked_at IS NULL"
        ),
        {"u": user_id},
    )
    conn.execute(
        text("DELETE FROM login_attempts WHERE email_hash = :h"),
        {"h": email_hash(settings.auth_hmac_key_bytes, email)},
    )
    _audit(conn, user_id, mode="reset", sessions_revoked=revoked)
    return user_id


def _apply(
    settings: BootstrapSettings,
    args: argparse.Namespace,
    email: str,
    password_hash: str,
    secret: str,
) -> None:
    engine = create_engine(
        settings.database_url.get_secret_value(),
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )
    try:
        with engine.connect() as probe:
            if not _migrated(probe, args.migrations_dir):
                raise NotMigratedError
        with engine.begin() as conn:
            action = reset_owner if args.reset else create_owner
            action(conn, settings, email, password_hash, secret)
    except OperationalError:
        raise InputError("cannot connect to the database (check DATABASE_URL)") from None
    finally:
        engine.dispose()


class _DatabaseOnly(BaseModel):
    database_url: SecretStr = Field(validation_alias="DATABASE_URL")

    @field_validator("database_url")
    @classmethod
    def _database_scheme(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(DATABASE_SCHEMES):
            raise ValueError("must use the postgresql+psycopg:// scheme")
        return value


def webauthn_reset(conn: Connection, email: str) -> tuple[UUID, int]:
    """Revoke every active hardware key of the user with ``email``; return (user id, count)."""
    user_id: UUID | None = conn.execute(
        text("SELECT id FROM users WHERE email = :e"), {"e": email}
    ).scalar_one_or_none()
    if user_id is None:
        raise InputError("no user has that email")
    _set(conn, "app.user_id", str(user_id))  # FORCE RLS binds a non-superuser owner too
    revoked = conn.execute(
        text(
            "UPDATE webauthn_credentials SET revoked_at = now(), revoked_reason = 'recovery'"
            " WHERE user_id = :u AND revoked_at IS NULL"
        ),
        {"u": user_id},
    ).rowcount
    conn.execute(
        text("SELECT record_auth_event(:u, 'auth.webauthn.recovery_reset', CAST(:d AS jsonb))"),
        {"u": user_id, "d": json.dumps({"keys_revoked": revoked}, sort_keys=True)},
    )
    return user_id, revoked


def webauthn_reset_main(argv: Sequence[str], env: Mapping[str, str]) -> int:
    parser = argparse.ArgumentParser(
        prog=f"python -m {PROG} webauthn-reset",
        description="Revoke every hardware key of a user (recovery; S2-05)",
    )
    parser.add_argument("--email", required=True, help="the user's email")
    parser.add_argument("--migrations-dir", type=Path, default=Path("db/migrations"))
    args = parser.parse_args(argv)
    try:
        try:
            settings = _DatabaseOnly.model_validate(
                {"DATABASE_URL": env["DATABASE_URL"]} if "DATABASE_URL" in env else {}
            )
        except ValidationError:
            raise InputError("missing or invalid setting(s): DATABASE_URL") from None
        email = _email(args.email)
        engine = create_engine(
            settings.database_url.get_secret_value(),
            connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
        )
        try:
            with engine.connect() as probe:
                if not _migrated(probe, args.migrations_dir):
                    raise NotMigratedError
            with engine.begin() as conn:
                _, revoked = webauthn_reset(conn, email)
        except OperationalError:
            raise InputError("cannot connect to the database (check DATABASE_URL)") from None
        finally:
            engine.dispose()
    except BootstrapError as error:
        _err(error.message)
        return error.exit_code
    _out(f"{PROG}: hardware keys revoked: {revoked}; register new keys with a fresh TOTP code")
    return 0


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    prompt: Prompt = getpass.getpass,
    passwords: Passwords | None = None,
) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["webauthn-reset"]:
        return webauthn_reset_main(raw[1:], os.environ if env is None else env)
    parser = argparse.ArgumentParser(prog=f"python -m {PROG}", description=__doc__.split("\n")[0])
    parser.add_argument("--email", required=True, help="the owner's email (stored lower-case)")
    parser.add_argument("--reset", action="store_true", help="replace the password and TOTP secret")
    parser.add_argument("--migrations-dir", type=Path, default=Path("db/migrations"))
    args = parser.parse_args(raw)
    secret = new_secret()
    try:
        settings = _settings(os.environ if env is None else env)
        email = _email(args.email)
        password_hash = (passwords or Passwords()).hash(_password(prompt))
        _apply(settings, args, email, password_hash, secret)
    except BootstrapError as error:
        _err(error.message)
        return error.exit_code

    done = "reset; earlier sessions revoked, failed logins cleared" if args.reset else "created"
    _out(f"{PROG}: owner {done}")
    _out("Add this to your authenticator app now. It is shown once and never logged:")
    _out(provisioning_uri(secret, email))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
