"""S2-14a: per-account exchange keys, testnet only, through the real app, database and Redis.

Every key here is a generated fake (random hex); no key of any kind comes from the owner, and the
exchange is never called: the permission check runs the real ``keys.check`` code against a fake
HTTP opener, or is replaced by a stub (``app.state.key_checker``).
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import importlib.util
import io
import json
import secrets
import sys
import urllib.error
from collections.abc import Callable
from email.message import Message
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

import tradeapi
from tradeapi.keys import check
from tradeapi.keys.check import CheckResult, HostRefusedError, check_on_testnet, require_allowed
from tradeapi.keys.execution import KeyIntegrityError, decrypt_for_execution
from tradeapi.keys.seal import ExchangeKey

from ..auth.conftest import PII_KEK_BYTES, Services, owner_execute, owner_rows, require_services
from ..conftest import LogCapture
from ..owner.conftest import KeyClient
from ..owner.soft_authenticator import b64url, other_key, unb64url

require_services()

PUT = "account.exchange_key.put"
DELETE = "account.exchange_key.delete"


def fake_key() -> ExchangeKey:
    return ExchangeKey(secrets.token_hex(32), secrets.token_hex(32))


def spot_account(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "canTrade": True,
        "canWithdraw": False,
        "canDeposit": True,
        "accountType": "SPOT",
        "permissions": ["SPOT"],
        "balances": [{"asset": "BTC", "free": "1.0", "locked": "0.0"}],
    }
    body.update(overrides)
    return body


class FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def opener_returning(body: dict[str, Any], seen: list[Any] | None = None) -> Callable[..., Any]:
    def opener(request: Any, timeout: float) -> FakeResponse:
        if seen is not None:
            seen.append(request)
        return FakeResponse(json.dumps(body).encode())

    return opener


def checker_for(body: dict[str, Any]) -> Callable[[ExchangeKey], Any]:
    async def checker(key: ExchangeKey) -> CheckResult:
        return await check_on_testnet(key, opener=opener_returning(body))

    return checker


def owner_with_key_client(
    make_keys: Any, checker: Callable[[ExchangeKey], Any] | None = None
) -> KeyClient:
    alice: KeyClient = make_keys()
    assert alice.register("k1").status_code == 201
    alice.http.app.state.key_checker = checker or checker_for(spot_account())  # type: ignore[attr-defined]
    return alice


def put_payload(account: object, key: ExchangeKey) -> dict[str, Any]:
    return {
        "account_id": str(account),
        "api_key_hint": key.api_key[-4:],
    }


def put_key(
    client: KeyClient, account: object, key: ExchangeKey, *, step_up: bool = True
) -> httpx.Response:
    payload = put_payload(account, key)
    body: dict[str, Any] = {"payload": payload, "api_key": key.api_key, "secret": key.secret}
    if step_up:
        body["step_up"] = client.proof("k1", PUT, payload)
    client.tick()
    token = client.auth.csrf_token or client.auth.get_csrf()
    response: httpx.Response = client.http.put(
        f"/api/v1/accounts/{account}/exchange-key", json=body, headers={"X-CSRF-Token": token}
    )
    return response


def delete_key(client: KeyClient, account: object) -> httpx.Response:
    payload = {"account_id": str(account)}
    body = {"payload": payload, "step_up": client.proof("k1", DELETE, payload)}
    client.tick()
    token = client.auth.csrf_token or client.auth.get_csrf()
    response: httpx.Response = client.http.request(
        "DELETE",
        f"/api/v1/accounts/{account}/exchange-key",
        json=body,
        headers={"X-CSRF-Token": token},
    )
    return response


def status(client: KeyClient, account: object) -> httpx.Response:
    return client.get(f"/accounts/{account}/exchange-key")


def stored(services: Services, account: object) -> list[tuple[Any, ...]]:
    return owner_rows(
        services,
        "SELECT owner_user_id, key_hint, sealed, nonce, permissions FROM exchange_keys"
        " WHERE account_id = :a",
        a=account,
    )


def audit_rows(services: Services, action: str, account: object) -> list[dict[str, Any]]:
    rows = owner_rows(
        services,
        "SELECT details FROM audit_log WHERE action = :x AND account_id = :a ORDER BY id",
        x=action,
        a=account,
    )
    return [dict(r[0]) for r in rows]


def halted(services: Services, account: object) -> tuple[Any, ...] | None:
    rows = owner_rows(
        services, "SELECT halted, level, reason FROM halt_state WHERE account_id = :a", a=account
    )
    return rows[0] if rows else None


def assert_no_key_material(key: ExchangeKey, *texts: str) -> None:
    for blob in texts:
        assert key.api_key not in blob
        assert key.secret not in blob
        assert key.secret[:16] not in blob


# Submission ---------------------------------------------------------------------------------------


def test_an_accepted_testnet_key_is_sealed_and_only_its_status_is_shown(
    make_keys: Any, services: Services, logs: LogCapture
) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    key = fake_key()
    response = put_key(alice, account, key)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["result"], body["key_hint"]) == ("created", key.api_key[-4:])

    shown = status(alice, account)
    assert shown.status_code == 200
    assert shown.json()["present"] is True
    assert shown.json()["source"] == "testnet"
    assert shown.json()["key_hint"] == key.api_key[-4:]
    assert shown.json()["permissions"]["permissions"] == ["SPOT"]
    assert "balances" not in shown.json()["permissions"]  # no balances are kept

    ((owner, hint, sealed, nonce, _permissions),) = stored(services, account)
    assert (owner, hint) == (alice.user.id, key.api_key[-4:])
    assert key.secret.encode() not in bytes(sealed) and key.api_key.encode() not in bytes(sealed)
    assert len(bytes(nonce)) == 12
    assert audit_rows(services, "account.exchange_key.stored", account)[-1] == {"result": "created"}
    assert_no_key_material(
        key,
        response.text,
        shown.text,
        logs.server_text,
        json.dumps(audit_rows(services, "account.exchange_key.stored", account)),
    )


def test_a_second_key_replaces_the_first(make_keys: Any, services: Services) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    assert put_key(alice, account, fake_key()).json()["result"] == "created"
    second = fake_key()
    assert put_key(alice, account, second).json()["result"] == "replaced"
    assert [r[1] for r in stored(services, account)] == [second.api_key[-4:]]


@pytest.mark.parametrize(
    ("account_body", "reason"),
    [
        (spot_account(canWithdraw=True), "can_withdraw must be disabled"),
        (spot_account(permissions=["SPOT", "MARGIN"]), "can_margin must be disabled"),
        (spot_account(permissions=["SPOT", "FUTURES"]), "permission FUTURES must be disabled"),
        (spot_account(permissions=["SPOT", "OPTIONS"]), "permission OPTIONS must be disabled"),
        (spot_account(permissions=["SPOT", "TRANSFER"]), "permission TRANSFER must be disabled"),
        (spot_account(canTrade=False), "can_trade_spot must be enabled"),
        (spot_account(canWithdraw="yes"), "can_withdraw is unknown; refusing (fail closed)"),
    ],
)
def test_a_key_with_a_forbidden_permission_is_refused_and_nothing_is_stored(
    make_keys: Any, services: Services, logs: LogCapture, account_body: dict[str, Any], reason: str
) -> None:
    alice = owner_with_key_client(make_keys, checker_for(account_body))
    account = alice.user.accounts[0]
    key = fake_key()
    response = put_key(alice, account, key)
    assert response.status_code == 422
    assert response.json()["code"] == "key_refused"
    assert reason in response.json()["message"]
    assert stored(services, account) == []
    refusal = audit_rows(services, "account.exchange_key.refused", account)[-1]
    assert refusal["outcome"] == "refused" and reason in refusal["reasons"]
    assert_no_key_material(key, response.text, logs.server_text, json.dumps(refusal))


def test_a_production_key_rejected_by_the_testnet_is_refused(
    make_keys: Any, services: Services
) -> None:
    def opener(request: Any, timeout: float) -> Any:
        raise urllib.error.HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            Message(),
            io.BytesIO(b'{"code":-2015,"msg":"Invalid API-key"}'),
        )

    async def checker(key: ExchangeKey) -> CheckResult:
        return await check_on_testnet(key, opener=opener)

    alice = owner_with_key_client(make_keys, checker)
    account = alice.user.accounts[0]
    response = put_key(alice, account, fake_key())
    assert response.status_code == 422
    assert "not a Binance Spot Testnet key" in response.json()["message"]
    assert stored(services, account) == []


def test_an_unreachable_exchange_stores_nothing_and_answers_502(
    make_keys: Any, services: Services
) -> None:
    def opener(request: Any, timeout: float) -> Any:
        raise urllib.error.URLError("down")

    async def checker(key: ExchangeKey) -> CheckResult:
        return await check_on_testnet(key, opener=opener)

    alice = owner_with_key_client(make_keys, checker)
    account = alice.user.accounts[0]
    response = put_key(alice, account, fake_key())
    assert response.status_code == 502
    assert response.json()["code"] == "exchange_unreachable"
    assert stored(services, account) == []
    assert (
        audit_rows(services, "account.exchange_key.refused", account)[-1]["outcome"]
        == "unreachable"
    )


def test_the_step_up_binds_the_key_hint_and_never_the_secret(
    make_keys: Any, services: Services
) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    key, other = fake_key(), fake_key()
    while other.api_key[-4:] == key.api_key[-4:]:
        other = fake_key()
    payload = put_payload(account, other)  # signed for another key (other last 4 characters)
    body = {
        "payload": payload,
        "step_up": alice.proof("k1", PUT, payload),
        "api_key": key.api_key,
        "secret": key.secret,
    }
    alice.tick()
    response = alice.http.put(
        f"/api/v1/accounts/{account}/exchange-key",
        json=body,
        headers={"X-CSRF-Token": alice.auth.csrf_token or alice.auth.get_csrf()},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_payload"
    assert stored(services, account) == []
    # No step-up or audit row anywhere carries the secret or its hash.
    everything = json.dumps(owner_rows(services, "SELECT details FROM audit_log"), default=str)
    for value in (key.secret, hashlib.sha256(key.secret.encode()).hexdigest()):
        assert value not in everything


def test_a_key_without_step_up_is_refused(make_keys: Any, services: Services) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    response = put_key(alice, account, fake_key(), step_up=False)
    assert response.status_code == 403
    assert response.json()["code"] == "step_up_required"
    assert stored(services, account) == []


def test_submissions_are_limited_to_five_per_account_per_hour(
    make_keys: Any, services: Services
) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    codes = [put_key(alice, account, fake_key()).status_code for _ in range(7)]
    assert codes == [200] * 5 + [429, 429]
    assert (
        len(audit_rows(services, "account.exchange_key.limited", account)) == 1
    )  # once per window
    # An hour later the window is open again.
    owner_execute(
        services,
        "UPDATE exchange_key_submissions SET at = at - interval '61 minutes' WHERE account_id = :a",
        a=account,
    )
    assert put_key(alice, account, fake_key()).status_code == 200


def test_td15_attempts_that_fail_the_step_up_are_not_counted(
    make_keys: Any, services: Services
) -> None:
    """TD-15 item 1: a session without the hardware key cannot use up the owner's submissions."""
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    refused = [put_key(alice, account, fake_key(), step_up=False).status_code for _ in range(7)]
    assert refused == [403] * 7  # step-up required; none counted
    assert audit_rows(services, "account.exchange_key.limited", account) == []
    # The owner, with the key, still has all five submissions.
    assert [put_key(alice, account, fake_key()).status_code for _ in range(6)] == [200] * 5 + [429]


def test_td15_a_key_the_exchange_refuses_still_counts_after_the_step_up(
    make_keys: Any, services: Services
) -> None:
    """Counted after the step-up and before the exchange call: refused keys use the limit too."""
    alice = owner_with_key_client(make_keys, checker_for(spot_account(canWithdraw=True)))
    account = alice.user.accounts[0]
    codes = [put_key(alice, account, fake_key()).status_code for _ in range(6)]
    assert codes[:5] == [codes[0]] * 5 and codes[0] != 200  # refused by the check, counted
    assert codes[5] == 429
    assert stored(services, account) == []


# Status, other accounts, deletion -----------------------------------------------------------------


def test_with_no_key_the_status_is_unavailable_with_no_values(make_keys: Any) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    body = status(alice, account).json()
    assert body == {
        "account_id": str(account),
        "present": False,
        "source": "unavailable",
        "venue": None,
        "key_hint": None,
        "permissions": None,
        "checked_at": None,
    }


def test_another_accounts_key_is_not_found(make_keys: Any, services: Services) -> None:
    alice = owner_with_key_client(make_keys)
    bob = owner_with_key_client(make_keys)
    bobs = bob.user.accounts[0]
    assert put_key(bob, bobs, fake_key()).status_code == 200
    assert status(alice, bobs).status_code == 404
    assert put_key(alice, bobs, fake_key()).status_code == 404
    assert len(stored(services, bobs)) == 1


def test_a_viewer_cannot_read_or_change_the_key(make_keys: Any, services: Services) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    assert put_key(alice, account, fake_key()).status_code == 200
    viewer = make_keys(accounts=0)
    owner_execute(
        services,
        "INSERT INTO account_memberships (account_id, user_id, role, granted_by)"
        " VALUES (:a, :u, 'viewer', :g)",
        a=account,
        u=viewer.user.id,
        g=alice.user.id,
    )
    assert viewer.auth.post("/account", {"account_id": str(account)}).status_code == 200
    assert status(viewer, account).status_code == 403


def test_deleting_the_key_removes_it_and_halts_the_account(
    make_keys: Any, services: Services
) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    assert put_key(alice, account, fake_key()).status_code == 200
    owner_execute(  # clear the new account's initial halt, to see which halt this sets
        services,
        "UPDATE halt_state SET halted = FALSE, level = NULL, reason = NULL WHERE account_id = :a",
        a=account,
    )
    response = delete_key(alice, account)
    assert response.status_code == 200, response.text
    assert response.json() == {"account_id": str(account), "result": "deleted", "halted": True}
    assert stored(services, account) == []
    assert halted(services, account) == (True, "L2", "exchange key removed by the account owner")
    assert status(alice, account).json()["present"] is False
    assert audit_rows(services, "account.exchange_key.deleted", account)[-1] == {
        "result": "deleted"
    }


# Host allowlist (A46) -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://api.binance.com/api/v3/account",
        "https://api1.binance.com/api/v3/account",
        "http://testnet.binance.vision/api/v3/account",
        "https://testnet.binance.vision.example.com/api/v3/account",
        "https://user:pw@testnet.binance.vision/api/v3/account",
        "https://testnet.binance.vision:8443/api/v3/account",
    ],
)
def test_only_the_testnet_host_is_allowed(url: str) -> None:
    with pytest.raises(HostRefusedError):
        require_allowed(url)


def test_the_production_host_is_refused_before_any_request() -> None:
    seen: list[Any] = []
    with pytest.raises(HostRefusedError):
        asyncio.run(
            check_on_testnet(
                fake_key(),
                base_url="https://api.binance.com",
                opener=opener_returning(spot_account(), seen),
            )
        )
    assert seen == []


def test_the_testnet_request_is_signed_and_carries_the_key_in_a_header_only() -> None:
    seen: list[Any] = []
    key = fake_key()
    result = asyncio.run(check_on_testnet(key, opener=opener_returning(spot_account(), seen)))
    assert result.outcome == "accepted"
    (request,) = seen
    assert request.full_url.startswith("https://testnet.binance.vision/api/v3/account?timestamp=")
    assert "signature=" in request.full_url
    assert key.secret not in request.full_url and key.api_key not in request.full_url
    assert request.get_header("X-mbx-apikey") == key.api_key
    assert check.TESTNET_URL == "https://testnet.binance.vision"


# Execution interface ------------------------------------------------------------------------------


def test_no_route_reaches_decrypt_for_execution() -> None:
    root = Path(tradeapi.__file__).resolve().parent
    graph: dict[str, set[str]] = {}
    for path in root.rglob("*.py"):
        module = "tradeapi." + ".".join(path.relative_to(root).with_suffix("").parts)
        module = module.removesuffix(".__init__")
        imports: set[str] = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("tradeapi")
            ):
                imports.add(node.module)
                imports.update(f"{node.module}.{a.name}" for a in node.names)
            elif isinstance(node, ast.Import):
                imports.update(a.name for a in node.names if a.name.startswith("tradeapi"))
        graph[module] = imports
    routes = [m for m in graph if m.endswith(".routes")] + ["tradeapi.app"]
    assert "tradeapi.keys.routes" in routes
    for start in routes:
        seen, todo = set(), [start]
        while todo:
            current = todo.pop()
            if current in seen:
                continue
            seen.add(current)
            todo.extend(graph.get(current, ()))
        assert "tradeapi.keys.execution" not in seen, start
    assert importlib.util.find_spec("tradeapi.keys.execution") is not None


def run(coro: Any) -> Any:
    """Run a coroutine on a loop async psycopg accepts (Windows needs the selector loop)."""
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    return asyncio.run(coro, loop_factory=factory)


async def decrypt_as(services: Services, user: object, account: object) -> ExchangeKey:
    """``decrypt_for_execution`` as the API role, inside ``account``'s context."""
    engine = create_async_engine(services.api_url)
    try:
        async with engine.begin() as conn:
            for name, value in (("app.user_id", user), ("app.account_id", account)):
                await conn.execute(
                    text("SELECT set_config(:n, :v, true)"), {"n": name, "v": str(value)}
                )
            return await decrypt_for_execution(conn, account, PII_KEK_BYTES)  # type: ignore[arg-type]
    finally:
        await engine.dispose()


def test_decrypt_for_execution_opens_the_key_in_its_accounts_context(
    make_keys: Any, services: Services
) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    key = fake_key()
    assert put_key(alice, account, key).status_code == 200
    opened = run(decrypt_as(services, alice.user.id, account))
    assert (opened.api_key, opened.secret) == (key.api_key, key.secret)
    assert key.secret not in repr(opened)


def test_decrypt_for_execution_refuses_another_accounts_context(
    make_keys: Any, services: Services
) -> None:
    alice = owner_with_key_client(make_keys)
    bob = owner_with_key_client(make_keys)
    bobs = bob.user.accounts[0]
    assert put_key(bob, bobs, fake_key()).status_code == 200

    async def attempt() -> None:
        engine = create_async_engine(services.api_url)
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    text("SELECT set_config('app.account_id', :v, true)"),
                    {"v": str(alice.user.accounts[0])},
                )
                await decrypt_for_execution(conn, bobs, PII_KEK_BYTES)
        finally:
            await engine.dispose()

    with pytest.raises(DBAPIError, match="the session account only"):
        run(attempt())


def test_a_tampered_key_halts_the_account_and_is_audited(
    make_keys: Any, services: Services, logs: LogCapture
) -> None:
    alice = owner_with_key_client(make_keys)
    account = alice.user.accounts[0]
    key = fake_key()
    assert put_key(alice, account, key).status_code == 200
    owner_execute(  # clear the new account's initial halt, to see which halt this sets
        services,
        "UPDATE halt_state SET halted = FALSE, level = NULL, reason = NULL WHERE account_id = :a",
        a=account,
    )
    owner_execute(
        services,
        "UPDATE exchange_keys SET sealed = overlay(sealed placing"
        " decode(lpad(to_hex(get_byte(sealed, 0) # 1), 2, '0'), 'hex') from 1 for 1)"
        " WHERE account_id = :a",
        a=account,
    )
    with pytest.raises(KeyIntegrityError):
        run(decrypt_as(services, alice.user.id, account))
    # Written in a transaction of its own: the failed caller's rollback does not undo it.
    assert halted(services, account) == (True, "L2", "exchange key failed its integrity check")
    assert audit_rows(services, "account.exchange_key.integrity_failed", account) == [{}]
    assert "exchange_key_integrity_error" in logs.server_text
    assert_no_key_material(key, logs.server_text)


def test_a_moved_ciphertext_does_not_open_in_another_account(
    make_keys: Any, services: Services
) -> None:
    alice = owner_with_key_client(make_keys)
    bob = owner_with_key_client(make_keys)
    alices, bobs = alice.user.accounts[0], bob.user.accounts[0]
    assert put_key(alice, alices, fake_key()).status_code == 200
    assert put_key(bob, bobs, fake_key()).status_code == 200
    owner_execute(  # copy Alice's sealed key over Bob's, keeping Bob as the owner
        services,
        "UPDATE exchange_keys SET sealed = s.sealed, nonce = s.nonce FROM"
        " (SELECT sealed, nonce FROM exchange_keys WHERE account_id = :from_) s"
        " WHERE exchange_keys.account_id = :to_",
        from_=alices,
        to_=bobs,
    )
    with pytest.raises(KeyIntegrityError):
        run(decrypt_as(services, bob.user.id, bobs))


# Forged and replayed step-up assertions (TD-15 item 1, batch 11d C0.2) ----------------------------
#
# Each refusal is checked five ways: (a) 403 ``step_up_failed`` and no key stored; (b) one new
# ``auth.stepup.failed`` row with its reason and no ``auth.stepup.ok`` row from the attempt; (c) the
# key checker (a spy) is never called; (d) the submission counter does not move, and the owner
# then still has every remaining submission before the 429; (e) the credential's sign count does
# not move.


SUBMISSION_LIMIT = 5  # per account per hour (S2-14a)


class SpyChecker:
    """The injected key checker: answers as the testnet would for a Spot key, and counts calls."""

    def __init__(self) -> None:
        self.calls = 0
        self._inner = checker_for(spot_account())

    async def __call__(self, key: ExchangeKey) -> CheckResult:
        self.calls += 1
        result: CheckResult = await self._inner(key)
        return result


def owner_with_spy(make_keys: Any, *, accounts: int = 1) -> tuple[KeyClient, SpyChecker]:
    client: KeyClient = make_keys(accounts=accounts)
    if accounts > 1:
        first = client.user.accounts[0]
        assert client.post("/auth/account", {"account_id": str(first)}).status_code == 200
    assert client.register("k1").status_code == 201
    spy = SpyChecker()
    client.http.app.state.key_checker = spy  # type: ignore[attr-defined]
    return client, spy


def put_body(client: KeyClient, account: object, body: dict[str, Any]) -> httpx.Response:
    client.tick()
    token = client.auth.csrf_token or client.auth.get_csrf()
    response: httpx.Response = client.http.put(
        f"/api/v1/accounts/{account}/exchange-key", json=body, headers={"X-CSRF-Token": token}
    )
    return response


def key_body(payload: dict[str, Any], key: ExchangeKey, proof: dict[str, Any]) -> dict[str, Any]:
    return {"payload": payload, "api_key": key.api_key, "secret": key.secret, "step_up": proof}


def stepup_rows(services: Services, client: KeyClient) -> list[tuple[str, str | None]]:
    rows = owner_rows(
        services,
        "SELECT action, details FROM audit_log WHERE actor_user_id = :u"
        " AND action LIKE 'auth.stepup.%' ORDER BY chain_seq",
        u=client.user.id,
    )
    return [(str(action), dict(details).get("reason")) for action, details in rows]


def submissions(services: Services, account: object) -> int:
    ((count,),) = owner_rows(
        services, "SELECT count(*) FROM exchange_key_submissions WHERE account_id = :a", a=account
    )
    return int(count)


def sign_count(services: Services, client: KeyClient) -> int:
    ((count,),) = owner_rows(
        services,
        "SELECT sign_count FROM webauthn_credentials WHERE user_id = :u AND revoked_at IS NULL",
        u=client.user.id,
    )
    return int(count)


def assert_refused_unchanged(
    services: Services,
    client: KeyClient,
    account: object,
    send: Callable[[], httpx.Response],
    reason: str,
) -> None:
    """Send one forged or replayed attempt and check (a), (b), (c), (e) and the counter of (d)."""
    spy: SpyChecker = client.http.app.state.key_checker  # type: ignore[attr-defined]
    keys_before = stored(services, account)
    audit_before = stepup_rows(services, client)
    calls_before = spy.calls
    count_before = submissions(services, account)
    signs_before = sign_count(services, client)

    response = send()

    assert response.status_code == 403, response.text  # (a)
    assert response.json()["code"] == "step_up_failed"
    assert stored(services, account) == keys_before
    assert stepup_rows(services, client)[len(audit_before) :] == [  # (b)
        ("auth.stepup.failed", reason)
    ]
    assert spy.calls == calls_before  # (c)
    assert submissions(services, account) == count_before  # (d), the counter
    assert sign_count(services, client) == signs_before  # (e)


def assert_owner_keeps_submissions(
    services: Services, client: KeyClient, account: object, remaining: int = SUBMISSION_LIMIT
) -> None:
    """(d), the owner's side: every remaining submission succeeds, then the limit answers 429."""
    codes = [put_key(client, account, fake_key()).status_code for _ in range(remaining + 1)]
    assert codes == [200] * remaining + [429]


def retouch(credential: dict[str, Any], field: str, change: Callable[[bytes], bytes]) -> None:
    """Change one signed field of an assertion after signing (the signature is kept)."""
    response = credential["response"]
    response[field] = b64url(change(unb64url(response[field])))


@pytest.mark.parametrize(
    "forgery",
    [
        "signed_by_another_key",
        "signature_tampered",
        "authenticator_data_tampered",
        "client_data_tampered",
    ],
)
def test_a_forged_assertion_is_refused_and_changes_nothing(
    make_keys: Any, services: Services, forgery: str
) -> None:
    alice, spy = owner_with_spy(make_keys)
    account = alice.user.accounts[0]
    key = fake_key()
    payload = put_payload(account, key)
    if forgery == "signed_by_another_key":
        proof = alice.proof("k1", PUT, payload, signing_key=other_key())
    elif forgery == "signature_tampered":
        proof = alice.proof("k1", PUT, payload, tamper_signature=True)
    else:
        proof = alice.proof("k1", PUT, payload)
        if forgery == "authenticator_data_tampered":  # a higher counter than the one signed
            retouch(
                proof["credential"],
                "authenticatorData",
                lambda data: data[:33] + (int.from_bytes(data[33:37]) + 7).to_bytes(4) + data[37:],
            )
        else:  # the same challenge and origin, one more field: the signed hash no longer matches
            retouch(
                proof["credential"],
                "clientDataJSON",
                lambda data: data[:-1] + b', "tampered": true}',
            )

    assert_refused_unchanged(
        services,
        alice,
        account,
        lambda: put_body(alice, account, key_body(payload, key, proof)),
        "assertion",
    )
    assert_owner_keeps_submissions(services, alice, account)
    assert spy.calls == SUBMISSION_LIMIT  # the checker ran only for the genuine submissions


def test_a_replayed_assertion_with_its_consumed_challenge_is_refused(
    make_keys: Any, services: Services
) -> None:
    alice, spy = owner_with_spy(make_keys)
    account = alice.user.accounts[0]
    key = fake_key()
    payload = put_payload(account, key)
    body = key_body(payload, key, alice.proof("k1", PUT, payload))
    first = put_body(alice, account, body)
    assert first.status_code == 200, first.text
    assert (spy.calls, submissions(services, account)) == (1, 1)

    assert_refused_unchanged(
        services, alice, account, lambda: put_body(alice, account, body), "challenge"
    )
    # The first (genuine) submission used one of the five; the replay used none.
    assert_owner_keeps_submissions(services, alice, account, remaining=SUBMISSION_LIMIT - 1)
    assert spy.calls == SUBMISSION_LIMIT  # the checker ran only for the genuine submissions


def test_an_assertion_bound_to_another_payload_is_refused(
    make_keys: Any, services: Services
) -> None:
    alice, spy = owner_with_spy(make_keys)
    account = alice.user.accounts[0]
    signed_for, sent = fake_key(), fake_key()
    while sent.api_key[-4:] == signed_for.api_key[-4:]:
        sent = fake_key()
    proof = alice.proof("k1", PUT, put_payload(account, signed_for))
    # The body is consistent with itself (its hint is the sent key's); the step-up is not.
    body = key_body(put_payload(account, sent), sent, proof)
    assert_refused_unchanged(
        services, alice, account, lambda: put_body(alice, account, body), "challenge"
    )
    assert_owner_keeps_submissions(services, alice, account)
    assert spy.calls == SUBMISSION_LIMIT  # the checker ran only for the genuine submissions


def test_an_assertion_bound_to_another_account_is_refused(
    make_keys: Any, services: Services
) -> None:
    alice, spy = owner_with_spy(make_keys, accounts=2)
    first, second = alice.user.accounts
    key = fake_key()
    proof = alice.proof("k1", PUT, put_payload(first, key))  # bound to the first account
    assert alice.post("/auth/account", {"account_id": str(second)}).status_code == 200
    body = key_body(put_payload(second, key), key, proof)
    assert_refused_unchanged(
        services, alice, second, lambda: put_body(alice, second, body), "challenge"
    )
    assert submissions(services, first) == 0 and stored(services, first) == []
    assert_owner_keeps_submissions(services, alice, second)
    assert spy.calls == SUBMISSION_LIMIT  # the checker ran only for the genuine submissions


def test_an_assertion_bound_to_another_session_is_refused(
    make_keys: Any, services: Services
) -> None:
    alice, spy = owner_with_spy(make_keys)
    account = alice.user.accounts[0]
    key = fake_key()
    payload = put_payload(account, key)
    proof = alice.proof("k1", PUT, payload)
    alice.auth.sign_in(alice.user)  # a new session for the same user (new cookie)
    assert_refused_unchanged(
        services,
        alice,
        account,
        lambda: put_body(alice, account, key_body(payload, key, proof)),
        "challenge",
    )
    assert_owner_keeps_submissions(services, alice, account)
    assert spy.calls == SUBMISSION_LIMIT  # the checker ran only for the genuine submissions
