"""Bootstrap CLI against the database, then a real login as the new owner (S2-03)."""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterator
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from tradeapi.auth import pii
from tradeapi.auth.crypto import Sealed, email_hash, open_totp_secret
from tradeapi.auth.passwords import Passwords
from tradeapi.auth.routes import SESSION_COOKIE
from tradeapi.auth.totp import INTERVAL, code_at
from tradeapi.bootstrap_owner import (
    EXIT_BAD_INPUT,
    EXIT_NOT_MIGRATED,
    EXIT_OWNER_EXISTS,
    main,
)

from ..conftest import PII_KEK
from .conftest import (
    FAST_HASHER,
    HMAC_KEY,
    KEK,
    KEK_B64,
    OWNER_URL,
    PII_KEK_BYTES,
    AuthClient,
    AuthFactory,
    Services,
    audit_actions,
    owner_execute,
    owner_rows,
    require_services,
    seed_user,
)

require_services()

MIGRATIONS = Path(__file__).resolve().parents[3] / "db" / "migrations"
FAST = Passwords(FAST_HASHER)


@pytest.fixture
def hmac_key() -> str:
    return HMAC_KEY  # TD-07: the run's key, so seeded users and the bootstrap share the blind index


@pytest.fixture
def no_owner(services: Services) -> None:
    """Start with no platform owner (other tests may have seeded one), and the system-created
    account (0002, the oldest) back to its plain name with no owner, as before a bootstrap."""
    owner_execute(services, "UPDATE users SET platform_role = 'none' WHERE platform_role = 'owner'")
    (account,) = owner_rows(services, "SELECT id FROM accounts ORDER BY created_at LIMIT 1")[0]
    owner_execute(
        services,
        "UPDATE accounts SET display_name = 'owner', display_name_ct = NULL,"
        " display_name_nonce = NULL, display_name_key_user = NULL WHERE id = :x",
        x=account,
    )
    owner_execute(
        services,
        "DELETE FROM account_memberships WHERE account_id = :a AND role = 'account_owner'",
        a=account,
    )


Bootstrap = Callable[..., tuple[int, str, str]]


@pytest.fixture
def bootstrap(
    services: Services, hmac_key: str, capsys: pytest.CaptureFixture[str]
) -> Iterator[Bootstrap]:
    assert OWNER_URL is not None
    env = {
        "DATABASE_URL": OWNER_URL,
        "TOTP_KEK": KEK_B64,
        "AUTH_HMAC_KEY": hmac_key,
        "PII_KEK": PII_KEK,  # TD-07
    }

    def run(email: str, password: str, *extra: str) -> tuple[int, str, str]:
        replies = iter([password, password])
        code = main(
            ["--email", email, "--migrations-dir", str(MIGRATIONS), *extra],
            env=env,
            prompt=lambda _p: next(replies),
            passwords=FAST,
        )
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    yield run


def secret_from(out: str) -> str:
    (uri,) = [line for line in out.splitlines() if line.startswith("otpauth://")]
    return parse_qs(urlparse(uri).query)["secret"][0]


def sign_in(auth: AuthClient, email: str, password: str, secret: str) -> int:
    login = auth.post("/login", {"email": email, "password": password})
    if login.status_code != 200:
        return login.status_code
    auth.clock.now += INTERVAL
    code = code_at(secret, int(auth.clock()) // INTERVAL)
    return auth.post("/totp", {"code": code}).status_code


@pytest.mark.usefixtures("no_owner")
def test_create_then_log_in_through_the_api(
    bootstrap: Bootstrap, make_auth: AuthFactory, services: Services, hmac_key: str
) -> None:
    email = f"owner-{secrets.token_hex(4)}@example.invalid"
    password = secrets.token_urlsafe(16)
    code, out, err = bootstrap(email.upper(), password)  # stored lower-case
    assert (code, err) == (0, "")
    assert "owner created" in out
    assert password not in out
    secret = secret_from(out)

    (user_id, role, ct, nonce) = owner_rows(
        services,
        "SELECT id, platform_role, email_ct, email_nonce FROM users WHERE email_hash = :h",
        h=email_hash(hmac_key.encode(), email),
    )[0]
    assert role == "owner"
    # TD-07: the email and the account name are sealed under the owner's own data key.
    (wrapped, wnonce, kv) = owner_rows(
        services,
        "SELECT wrapped_dek, nonce, kek_version FROM user_data_keys WHERE user_id = :u",
        u=user_id,
    )[0]
    dek = pii.unwrap(PII_KEK_BYTES, user_id, pii.WrappedKey(bytes(wrapped), bytes(wnonce), kv))
    assert pii.open_email(dek, user_id, pii.Sealed(bytes(ct), bytes(nonce))) == email
    members = owner_rows(
        services,
        "SELECT a.id, a.display_name, a.display_name_ct, a.display_name_nonce, m.role"
        " FROM account_memberships m JOIN accounts a ON a.id = m.account_id WHERE m.user_id = :u",
        u=user_id,
    )
    assert len(members) == 1
    account_id, plain, name_ct, name_nonce, member_role = members[0]
    assert (plain, member_role) == (None, "account_owner")
    sealed_name = pii.Sealed(bytes(name_ct), bytes(name_nonce))
    assert pii.open_account_name(dek, account_id, user_id, sealed_name) == "owner"
    (ciphertext, nonce, version) = owner_rows(
        services,
        "SELECT ciphertext, nonce, key_version FROM totp_secrets WHERE user_id = :u",
        u=user_id,
    )[0]
    sealed = Sealed(bytes(ciphertext), bytes(nonce), version)
    assert open_totp_secret(KEK, user_id, sealed) == secret
    assert secret.encode() not in bytes(ciphertext)
    assert audit_actions(services, user_id) == ["auth.bootstrap"]

    auth = make_auth(hmac_key=hmac_key)
    assert sign_in(auth, email, password, secret) == 200


@pytest.mark.usefixtures("no_owner")
def test_a_second_owner_is_refused(bootstrap: Bootstrap) -> None:
    password = secrets.token_urlsafe(16)
    assert bootstrap(f"first-{secrets.token_hex(4)}@example.invalid", password)[0] == 0
    code, _, err = bootstrap(f"second-{secrets.token_hex(4)}@example.invalid", password)
    assert code == EXIT_OWNER_EXISTS
    assert "already exists" in err


@pytest.mark.usefixtures("no_owner")
def test_an_email_already_registered_is_refused(bootstrap: Bootstrap, services: Services) -> None:
    existing = seed_user(services)
    code, _, err = bootstrap(existing.email, secrets.token_urlsafe(16))
    assert code == EXIT_BAD_INPUT
    assert "already registered" in err


def test_reset_of_an_unknown_owner_is_refused(bootstrap: Bootstrap) -> None:
    email = f"nobody-{secrets.token_hex(4)}@example.invalid"
    code, _, err = bootstrap(email, secrets.token_urlsafe(16), "--reset")
    assert code == EXIT_BAD_INPUT
    assert "no platform owner" in err


def test_an_unmigrated_database_is_refused(
    services: Services, hmac_key: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert OWNER_URL is not None
    env = {
        "DATABASE_URL": OWNER_URL,
        "TOTP_KEK": KEK_B64,
        "AUTH_HMAC_KEY": hmac_key,
        "PII_KEK": PII_KEK,  # TD-07
    }
    password = secrets.token_urlsafe(16)
    replies = iter([password, password])
    code = main(
        ["--email", "o@example.invalid", "--migrations-dir", str(tmp_path)],
        env=env,
        prompt=lambda _p: next(replies),
        passwords=FAST,
    )
    assert code == EXIT_NOT_MIGRATED
    assert "not migrated" in capsys.readouterr().err


@pytest.mark.usefixtures("no_owner")
def test_reset_recovers_a_locked_out_owner(
    bootstrap: Bootstrap, make_auth: AuthFactory, services: Services, hmac_key: str
) -> None:
    email = f"owner-{secrets.token_hex(4)}@example.invalid"
    old_password, new_password = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
    code, out, _ = bootstrap(email, old_password)
    assert code == 0
    old_secret = secret_from(out)

    auth = make_auth(hmac_key=hmac_key)
    assert sign_in(auth, email, old_password, old_secret) == 200
    live_session = auth.last[SESSION_COOKIE]
    for _ in range(5):
        auth.post("/login", {"email": email, "password": "attacker-guess-1"})
    assert auth.post("/login", {"email": email, "password": old_password}).status_code == 429

    code, out, err = bootstrap(email, new_password, "--reset")
    assert (code, err) == (0, "")
    assert "owner reset" in out
    new_secret = secret_from(out)
    assert new_secret != old_secret

    (user_id,) = owner_rows(
        services,
        "SELECT id FROM users WHERE email_hash = :h",
        h=email_hash(hmac_key.encode(), email),
    )[0]
    open_sessions = owner_rows(
        services,
        "SELECT count(*) FROM sessions WHERE user_id = :u AND revoked_at IS NULL",
        u=user_id,
    )
    assert open_sessions == [(0,)]
    # TD-03: the device cookie from that sign-in is revoked with the sessions.
    live_devices = owner_rows(
        services,
        "SELECT count(*) FROM login_devices WHERE user_id = :u AND revoked_at IS NULL",
        u=user_id,
    )
    assert live_devices == [(0,)]
    csrf = auth.client.cookies.get("__Host-csrf")
    assert csrf is not None
    auth.use_cookies({"__Host-csrf": csrf, SESSION_COOKIE: live_session})
    assert auth.post("/logout").status_code == 200  # nothing left to revoke
    assert audit_actions(services, user_id).count("auth.logout") == 0

    assert sign_in(auth, email, old_password, new_secret) == 401
    assert sign_in(auth, email, new_password, old_secret) == 401  # the old secret is gone
    auth.clock.now += INTERVAL
    assert sign_in(auth, email, new_password, new_secret) == 200
    assert audit_actions(services, user_id).count("auth.bootstrap") == 2
