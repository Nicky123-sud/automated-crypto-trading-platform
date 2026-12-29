"""Create the platform owner, or reset their password and TOTP secret (S2-03).

Run once by the owner, from the repository root, with the owner database connection (like
``db.roles``) and the same auth secrets the API uses::

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/trading \\
    TOTP_KEK=<base64 of 32 bytes> AUTH_HMAC_KEY=<random, >= 32 bytes> \\
    PII_KEK=<base64 of 32 bytes> \\
        uv run python -m tradeapi.bootstrap_owner --email you@example.com

TD-07: the email is stored only sealed under the owner's own data key (wrapped by ``PII_KEK``)
plus its HMAC (the login blind index); the system-created ``owner`` account's name is sealed under
the same key when the owner is created.

The password is read with ``getpass`` (never from an argument or environment variable) and must be
at least 12 characters. The TOTP provisioning URI is printed to this terminal once and is never
logged or stored in plain text.

Nothing is stored before the person has typed a code from their app that the backend would accept
(TD-79): a mistyped key, or a clock that is wrong, is found here and not at the next sign-in. After
:data:`CODE_TRIES` wrong codes the earlier login stays as it was.

``--reset`` replaces the owner's password and TOTP secret, revokes every session of theirs and
clears their failed-login history (the lockout recovery path, docs/operations/RUNBOOK.md).

``webauthn-reset --email <email>`` (S2-05) is the recovery path for lost or compromised hardware
keys: it revokes every active key of that user with reason ``recovery`` and writes an audit row.
It needs ``DATABASE_URL`` (the owner connection, never ``api_login``) and ``AUTH_HMAC_KEY`` (to find
the user by the email's HMAC, TD-07), and prints nothing secret. The user then registers new keys
with a fresh TOTP code::

    DATABASE_URL=... uv run python -m tradeapi.bootstrap_owner webauthn-reset \\
        --email you@example.com

Exit codes: 0 done; 2 bad settings or input, or no right code; 3 database not migrated; 4 an owner
already exists.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr, ValidationError, field_validator
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from tradeapi.auth import pii
from tradeapi.auth.crypto import email_hash, normalise_email, seal_totp_secret
from tradeapi.auth.leaked import load as load_leaked
from tradeapi.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, Passwords
from tradeapi.auth.totp import INTERVAL, ISSUER, matching_step, new_secret, provisioning_uri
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
CODE_TRIES = 5

Prompt = Callable[[str], str]


@dataclass(frozen=True)
class NewTotp:
    """A new secret, and the time step of the code that proved it is in the app: that code is used
    up, as at a sign-in."""

    secret: str = field(repr=False)
    step: int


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
    names = ("DATABASE_URL", "TOTP_KEK", "AUTH_HMAC_KEY", "PII_KEK")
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
    if first in load_leaked():  # A82
        raise InputError("this password is on a public list of leaked passwords; choose another")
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


def _store_totp(conn: Connection, kek: bytes, user_id: UUID, new: NewTotp) -> None:
    sealed = seal_totp_secret(kek, user_id, new.secret)
    conn.execute(
        text(
            "INSERT INTO totp_secrets (user_id, ciphertext, nonce, key_version, last_used_step)"
            " VALUES (:u, :c, :n, :v, :s)"
            " ON CONFLICT (user_id) DO UPDATE SET ciphertext = EXCLUDED.ciphertext,"
            " nonce = EXCLUDED.nonce, key_version = EXCLUDED.key_version,"
            " last_used_step = EXCLUDED.last_used_step, created_at = now()"
        ),
        {
            "u": user_id,
            "c": sealed.ciphertext,
            "n": sealed.nonce,
            "v": sealed.key_version,
            "s": new.step,
        },
    )


def _may_create(conn: Connection, hashed_email: str) -> None:
    if conn.execute(text("SELECT 1 FROM users WHERE platform_role = 'owner'")).first():
        raise OwnerExistsError
    if conn.execute(text("SELECT 1 FROM users WHERE email_hash = :h"), {"h": hashed_email}).first():
        raise InputError("that email is already registered")


def create_owner(
    conn: Connection, settings: BootstrapSettings, email: str, password_hash: str, totp: NewTotp
) -> UUID:
    hashed = email_hash(settings.auth_hmac_key_bytes, email)
    _may_create(conn, hashed)
    # The system-created account (0002) still has its plain name and no owner.
    account_id = conn.execute(
        text("SELECT id FROM accounts WHERE display_name = :n ORDER BY created_at LIMIT 1"),
        {"n": OWNER_ACCOUNT},
    ).scalar_one_or_none()
    if account_id is None:
        raise NotMigratedError
    user_id = uuid.uuid4()
    dek, wrapped = pii.new_user_keys(settings.pii_kek_bytes, user_id)
    sealed_email = pii.seal_email(dek, user_id, email)
    conn.execute(
        text(
            "INSERT INTO users"
            " (id, email_hash, email_ct, email_nonce, password_hash, platform_role)"
            " VALUES (:u, :h, :c, :n, :p, 'owner')"
        ),
        {
            "u": user_id,
            "h": hashed,
            "c": sealed_email.ciphertext,
            "n": sealed_email.nonce,
            "p": password_hash,
        },
    )
    conn.execute(
        text(
            "INSERT INTO user_data_keys (user_id, wrapped_dek, nonce, kek_version)"
            " VALUES (:u, :w, :n, :v)"
        ),
        {"u": user_id, "w": wrapped.wrapped, "n": wrapped.nonce, "v": wrapped.kek_version},
    )
    name = pii.seal_account_name(dek, account_id, user_id, OWNER_ACCOUNT)
    conn.execute(
        text(
            "UPDATE accounts SET display_name = NULL, display_name_ct = :c,"
            " display_name_nonce = :n, display_name_key_user = :u WHERE id = :a"
        ),
        {"c": name.ciphertext, "n": name.nonce, "u": user_id, "a": account_id},
    )
    # FORCE RLS binds a non-superuser table owner too: act for the owner account.
    _set(conn, "app.account_id", str(account_id))
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role)"
            " VALUES (:a, :u, 'account_owner')"
        ),
        {"a": account_id, "u": user_id},
    )
    _store_totp(conn, settings.totp_kek_bytes, user_id, totp)
    _audit(conn, user_id, mode="create")
    return user_id


def _owner_id(conn: Connection, hashed_email: str) -> UUID:
    user_id: UUID | None = conn.execute(
        text("SELECT id FROM users WHERE email_hash = :h AND platform_role = 'owner'"),
        {"h": hashed_email},
    ).scalar_one_or_none()
    if user_id is None:
        raise InputError("no platform owner has that email")
    return user_id


def reset_owner(
    conn: Connection, settings: BootstrapSettings, email: str, password_hash: str, totp: NewTotp
) -> UUID:
    hashed = email_hash(settings.auth_hmac_key_bytes, email)
    user_id = _owner_id(conn, hashed)
    conn.execute(
        text("UPDATE users SET password_hash = :h WHERE id = :u"),
        {"h": password_hash, "u": user_id},
    )
    _store_totp(conn, settings.totp_kek_bytes, user_id, totp)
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
        {"h": hashed},
    )
    _audit(conn, user_id, mode="reset", sessions_revoked=revoked)
    return user_id


def _confirm(conn: Connection, secret: str, ask: Prompt) -> NewTotp:
    """Ask for codes until one is right. The database's clock decides, not this program's: in the
    local stack it is the backend's clock too, and Docker's can differ from the computer's."""
    for left in reversed(range(CODE_TRIES)):
        try:
            code = "".join(ask("The 6-digit code your app shows now: ").split())
        except EOFError:
            raise InputError("no code can be typed here, so nothing was changed") from None
        now = float(conn.execute(text("SELECT extract(epoch FROM clock_timestamp())")).scalar_one())
        step = matching_step(secret, code, now, None)
        if step is not None:
            return NewTotp(secret, step)
        _out(f"That code is not right. The backend's time is {_clock(now)} UTC.")
        if abs(now - time.time()) > INTERVAL:
            _out(f"This computer's time is {_clock(time.time())} UTC: the two must be the same.")
        if left:
            _out(
                "Check that the new entry holds exactly this key, that it is time based and"
                " that your phone sets its time by itself. Then type the next code."
            )
    raise InputError("no right code was typed, so nothing was changed; delete the new entry")


def _clock(at: float) -> str:
    return time.strftime("%H:%M:%S", time.gmtime(at))


def _apply(  # noqa: PLR0913, PLR0917 - one run's settings, answers and new secret
    settings: BootstrapSettings,
    args: argparse.Namespace,
    email: str,
    password_hash: str,
    secret: str,
    ask: Prompt,
) -> None:
    engine = create_engine(
        settings.database_url.get_secret_value(),
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )
    try:
        # Every refusal comes before the person sets up their app. No transaction waits for them.
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as probe:
            if not _migrated(probe, args.migrations_dir):
                raise NotMigratedError
            hashed = email_hash(settings.auth_hmac_key_bytes, email)
            if args.reset:
                _owner_id(probe, hashed)
            else:
                _may_create(probe, hashed)
            _out("Add this to your authenticator app now. It is shown once and never logged:")
            _out(provisioning_uri(secret, email))
            _out("If you type it in: " + " ".join(secret[i : i + 4] for i in range(0, 32, 4)))
            totp = _confirm(probe, secret, ask)
        with engine.begin() as conn:
            action = reset_owner if args.reset else create_owner
            action(conn, settings, email, password_hash, totp)
    except OperationalError:
        raise InputError("cannot connect to the database (check DATABASE_URL)") from None
    finally:
        engine.dispose()


class _DatabaseOnly(BaseModel):
    database_url: SecretStr = Field(validation_alias="DATABASE_URL")
    auth_hmac_key: SecretStr = Field(validation_alias="AUTH_HMAC_KEY")  # TD-07: the blind index

    @field_validator("database_url")
    @classmethod
    def _database_scheme(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(DATABASE_SCHEMES):
            raise ValueError("must use the postgresql+psycopg:// scheme")
        return value


def webauthn_reset(conn: Connection, hashed_email: str) -> tuple[UUID, int]:
    """Revoke every active hardware key of the user with that email HMAC; return (id, count)."""
    user_id: UUID | None = conn.execute(
        text("SELECT id FROM users WHERE email_hash = :h"), {"h": hashed_email}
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
                {k: env[k] for k in ("DATABASE_URL", "AUTH_HMAC_KEY") if k in env}
            )
        except ValidationError as error:
            bad = sorted({str(e["loc"][0]) for e in error.errors() if e["loc"]})
            raise InputError(f"missing or invalid setting(s): {', '.join(bad)}") from None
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
                key = settings.auth_hmac_key.get_secret_value().encode("utf-8")
                _, revoked = webauthn_reset(conn, email_hash(key, email))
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
    ask: Prompt = input,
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
        _apply(settings, args, email, password_hash, secret, ask)
    except BootstrapError as error:
        _err(error.message)
        return error.exit_code

    done = "reset; earlier sessions revoked, failed logins cleared" if args.reset else "created"
    _out(f"{PROG}: owner {done}")
    _out("Delete any older entry for this login in your app, and keep the new one.")
    _out(f"Entries made from the otpauth line are called {ISSUER}.")
    _out("The code you just typed is used up: sign in with the next one.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
