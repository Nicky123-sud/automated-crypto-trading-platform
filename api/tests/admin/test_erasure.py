"""Personal-data erasure by crypto-shredding, over HTTP against the real database (TD-07, A48).

Acceptance criteria proved here: after erasure no stored value (any table, Redis, captured logs)
holds or leads back to the person's email or account name, even with ``PII_KEK`` and
``AUTH_HMAC_KEY`` at hand, and the audit chain still verifies; the erasure is audited under a
random ``erasure_ref`` only; a repeat is idempotent; unauthorised, unverified and self requests are
refused; financial records stay with the user id only; an erased owner's account reads
"Erased account" for its remaining members.
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
import redis
from sqlalchemy import text

from tradeapi.audit.verify import Intact, verify
from tradeapi.auth import pii
from tradeapi.auth.crypto import email_hash

from ..auth.conftest import (
    HMAC_KEY,
    PII_KEK_BYTES,
    REDIS_URL,
    SeededUser,
    Services,
    owner_execute,
    owner_rows,
    require_services,
    seed_user,
)
from ..conftest import LogCapture
from ..owner.conftest import KeyClient
from .conftest import Browser
from .test_invitations import audit, platform_owner, sign_up

require_services()

API = "/api/v1"
ACCOUNT_NAME = "Alice Example trading"
PER_USER_TABLES = ("totp_secrets", "webauthn_credentials", "login_devices")


def erase(
    owner: KeyClient, user_id: object, key: str | None = None, *, proof: bool = True
) -> httpx.Response:
    payload = {"user_id": str(user_id)}
    body: dict[str, Any] = {"payload": payload}
    if proof:
        body["step_up"] = owner.proof("k1", "user.erase", payload)
    owner.tick()
    token = owner.auth.csrf_token or owner.auth.get_csrf()
    headers = {"X-CSRF-Token": token}
    if key is not None:
        headers["Idempotency-Key"] = key
    response: httpx.Response = owner.http.post(
        f"{API}/admin/users/{user_id}/erase", json=body, headers=headers
    )
    return response


def every_row_as_text(services: Services) -> str:
    """Every row of every table in the public schema, rendered as text (owner, RLS off)."""
    tables = [
        str(r[0])
        for r in owner_rows(
            services,
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename",
        )
    ]
    chunks: list[str] = []
    with services.owner.begin() as conn:
        conn.execute(text("SELECT set_config('row_security', 'off', true)"))
        for table in tables:
            rows = conn.execute(text(f'SELECT t::text FROM public."{table}" t'))  # noqa: S608
            chunks.extend(str(row[0]) for row in rows)
    return "\n".join(chunks)


def count_for_user(services: Services, table: str, user_id: object) -> int:
    if table not in PER_USER_TABLES:  # a fixed allow-list, never caller input
        raise ValueError(table)
    rows = owner_rows(services, f"SELECT count(*) FROM {table} WHERE user_id = :u", u=user_id)  # noqa: S608
    return int(rows[0][0])


def check_nothing_stored_leads_back(
    services: Services, user: SeededUser, account: uuid.UUID, old_name: pii.Sealed
) -> None:
    hashed = email_hash(HMAC_KEY.encode(), user.email)
    everything = every_row_as_text(services)
    for value in (user.email, hashed, ACCOUNT_NAME, user.secret):
        assert value not in everything, value
    assert owner_rows(
        services,
        "SELECT wrapped_dek, destroyed_at IS NOT NULL FROM user_data_keys WHERE user_id = :u",
        u=user.id,
    ) == [(None, True)]
    # Even with PII_KEK, no remaining data key opens the sealed account name.
    keys = owner_rows(
        services,
        "SELECT user_id, wrapped_dek, nonce, kek_version FROM user_data_keys"
        " WHERE wrapped_dek IS NOT NULL",
    )
    for key_user, wrapped, nonce, version in keys:
        dek = pii.unwrap(
            PII_KEK_BYTES, key_user, pii.WrappedKey(bytes(wrapped), bytes(nonce), version)
        )
        with pytest.raises(pii.PiiError):
            pii.open_account_name(dek, account, user.id, old_name)
    for table in PER_USER_TABLES:
        assert count_for_user(services, table, user.id) == 0, table


def check_redis_and_logs(user: SeededUser, logs: LogCapture) -> None:
    hashed = email_hash(HMAC_KEY.encode(), user.email)
    assert REDIS_URL is not None
    client = redis.Redis.from_url(REDIS_URL)
    try:
        keys_text = " ".join(k.decode() for k in client.scan_iter(match="*"))
    finally:
        client.close()
    for value in (user.email, hashed, ACCOUNT_NAME):
        assert value not in keys_text
        assert value not in logs.server_text


def check_audit(services: Services, user: SeededUser, ref: str) -> None:
    row = audit(services, "admin.user.erased")[-1]
    assert row[3] == {"erasure_ref": ref, "result": "ok"}
    assert str(user.id) not in str(row[3])
    assert owner_rows(
        services, "SELECT user_id FROM erasure_ledger WHERE erasure_ref = :r", r=ref
    ) == [(user.id,)]
    with services.owner.begin() as conn:
        conn.execute(text("SELECT set_config('app.scope', 'platform', true)"))
        conn.execute(text("SELECT set_config('row_security', 'off', true)"))
        assert isinstance(verify(conn), Intact)


def prepare(
    services: Services, browser: Any, user: SeededUser, account: uuid.UUID, logs: LogCapture
) -> tuple[SeededUser, pii.Sealed]:
    """A viewer who stays, a ledger row that must survive, and failed logins up to a throttle."""
    viewer = seed_user(services, accounts=0)
    owner_execute(
        services,
        "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :v, 'viewer')",
        a=account,
        v=viewer.id,
    )
    owner_execute(
        services,
        "INSERT INTO capital_ledger (account_id, entry_type, amount, currency)"
        " VALUES (:a, 'deposit', 1, 'USDT')",
        a=account,
    )
    codes = []
    for _ in range(6):
        browser.clock.now += 61
        codes.append(browser.login(user, "wrong-password-123").status_code)
    assert codes == [401] * 5 + [429]
    assert "login_throttled" in logs.server_text
    ct, nonce = owner_rows(
        services,
        "SELECT display_name_ct, display_name_nonce FROM accounts WHERE id = :a",
        a=account,
    )[0]
    return viewer, pii.Sealed(bytes(ct), bytes(nonce))


def test_erasure_leaves_nothing_that_leads_back_to_the_person(
    make_keys: Any, services: Services, browser_for: Browser, logs: LogCapture
) -> None:
    owner = platform_owner(make_keys)
    browser, user = sign_up(owner, browser_for, ACCOUNT_NAME)
    account = user.accounts[0]
    viewer, old_name = prepare(services, browser, user, account, logs)

    response = erase(owner, user.id, str(uuid.uuid4()))
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "erased"

    assert browser.client.get(f"{API}/auth/session").status_code == 401
    # Checked before anyone types that email again: a later failed login with it is recorded like
    # any unknown email's (its HMAC, for throttling), which is new attempt data, not the erased row.
    check_nothing_stored_leads_back(services, user, account, old_name)
    browser.clock.now += 3700  # past any throttle
    assert browser.login(user).status_code == 401
    assert owner_rows(
        services, "SELECT count(*) FROM capital_ledger WHERE account_id = :a", a=account
    ) == [(1,)]
    assert owner_rows(
        services,
        "SELECT erased_at IS NOT NULL, disabled_at IS NOT NULL FROM users WHERE id = :u",
        u=user.id,
    ) == [(True, True)]
    check_audit(services, user, response.json()["erasure_ref"])
    check_redis_and_logs(user, logs)
    # The remaining viewer sees the account as erased, never a decryption error.
    viewer_browser = browser_for(owner)
    viewer_browser.clock.now += 61
    viewer_browser.sign_in(viewer)
    accounts = viewer_browser.client.get(f"{API}/auth/session").json()["accounts"]
    expected = {"account_id": str(account), "display_name": pii.ERASED_ACCOUNT, "role": "viewer"}
    assert expected in accounts


def test_erasure_is_idempotent(make_keys: Any, services: Services) -> None:
    owner = platform_owner(make_keys)
    target = seed_user(services)
    key = str(uuid.uuid4())
    first = erase(owner, target.id, key)
    assert first.status_code == 200, first.text
    again = erase(owner, target.id, key)
    other_key = erase(owner, target.id, str(uuid.uuid4()))
    for repeat in (again, other_key):
        assert repeat.status_code == 200
        assert repeat.json()["status"] == "already_erased"
        assert repeat.json()["erasure_ref"] == first.json()["erasure_ref"]
        assert repeat.json()["erased_at"] == first.json()["erased_at"]
    assert owner_rows(
        services, "SELECT count(*) FROM erasure_ledger WHERE user_id = :u", u=target.id
    ) == [(1,)]


def test_a_key_used_for_one_user_is_refused_for_another(make_keys: Any, services: Services) -> None:
    owner = platform_owner(make_keys)
    first, second = seed_user(services), seed_user(services)
    key = str(uuid.uuid4())
    assert erase(owner, first.id, key).status_code == 200
    refused = erase(owner, second.id, key)
    assert refused.status_code == 409
    assert refused.json()["code"] == "idempotency_key_reused"
    assert owner_rows(
        services, "SELECT erased_at IS NULL FROM users WHERE id = :u", u=second.id
    ) == [(True,)]


@pytest.mark.parametrize("case", ["no_key", "bad_key", "no_step_up", "self", "unknown"])
def test_erasure_refusals_change_nothing(make_keys: Any, services: Services, case: str) -> None:
    owner = platform_owner(make_keys)
    target = seed_user(services)
    if case == "no_key":
        response, expected = erase(owner, target.id, None), (422, "idempotency_key_required")
    elif case == "bad_key":
        response, expected = erase(owner, target.id, "nope"), (422, "idempotency_key_required")
    elif case == "no_step_up":
        response = erase(owner, target.id, str(uuid.uuid4()), proof=False)
        expected = (403, "step_up_required")
    elif case == "self":
        response = erase(owner, owner.user.id, str(uuid.uuid4()))
        expected = (409, "cannot_change_self")
    else:
        response, expected = erase(owner, uuid.uuid4(), str(uuid.uuid4())), (404, "not_found")
    assert (response.status_code, response.json()["code"]) == expected
    for user_id in (target.id, owner.user.id):
        assert owner_rows(
            services, "SELECT erased_at IS NULL FROM users WHERE id = :u", u=user_id
        ) == [(True,)]


def test_an_account_owner_cannot_erase_anyone(make_keys: Any, services: Services) -> None:
    alice: KeyClient = make_keys()
    assert alice.register("k1").status_code == 201
    other = seed_user(services)
    response = alice.post(f"/admin/users/{other.id}/erase", {"payload": {"user_id": str(other.id)}})
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


def test_the_acceptance_never_stores_or_logs_the_provisioning_uri(
    make_keys: Any, services: Services, browser_for: Browser, logs: LogCapture
) -> None:
    owner = platform_owner(make_keys)
    _, user = sign_up(owner, browser_for)
    everything = every_row_as_text(services)
    assert user.secret not in everything
    assert user.email not in everything  # stored only sealed, plus its HMAC
    assert "otpauth://" not in logs.server_text
    assert user.secret not in logs.server_text


def test_a_validation_error_never_echoes_personal_data(
    make_keys: Any, browser_for: Browser
) -> None:
    owner = platform_owner(make_keys)
    browser = browser_for(owner)
    browser.clock.now += 61
    response = browser.post(
        "/accept-invitation",
        {"token": "x" * 43, "email": "Alice Example <not an email>", "password": "short"},
    )
    assert response.status_code == 422
    assert "Alice" not in response.text
    assert "not an email" not in response.text


def test_a_tampered_data_key_fails_closed(
    make_keys: Any, services: Services, logs: LogCapture
) -> None:
    owner = platform_owner(make_keys)
    target = seed_user(services)
    owner_execute(
        services,
        "UPDATE user_data_keys SET wrapped_dek = decode(md5('x'), 'hex') || wrapped_dek"
        " WHERE user_id = :u",
        u=target.id,
    )
    try:
        response = owner.get("/platform/users")
        assert response.status_code == 503
        assert response.json()["code"] == "data_unavailable"
        assert "pii_integrity_error" in logs.server_text
        assert target.email not in response.text
    finally:  # put it back so later tests listing users are unaffected
        owner_execute(
            services,
            "UPDATE user_data_keys SET wrapped_dek = substring(wrapped_dek FROM 17)"
            " WHERE user_id = :u",
            u=target.id,
        )
