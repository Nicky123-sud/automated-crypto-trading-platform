"""TD-33 (#261): per-account caller keys. Every key here is a throwaway generated per test run.

With a key map, a caller names its key id (signed), the service maps it to exactly one account
from its own configuration, and a body for any other account is refused on both endpoints.
"""

from __future__ import annotations

import json
import secrets
import uuid
from pathlib import Path
from typing import Any

import pytest
from engine.strategy import risk_http
from fastapi.testclient import TestClient
from riskengine import app as risk_app
from riskengine import auth
from riskengine.app import create_app
from riskengine.halt import Halt

NOW = 1_765_000_000
A, B = str(uuid.uuid4()), str(uuid.uuid4())
KEY_A, KEY_B = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
OLD_A, OLD_B = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
SHARED = secrets.token_urlsafe(32).encode()
DOCUMENT: dict[str, Any] = {
    "bot-a": {"account_id": A, "key": KEY_A, "previous_key": OLD_A},
    "bot-b": {"account_id": B, "key": KEY_B, "previous_key": OLD_B},
    "bot-off": {
        "account_id": str(uuid.uuid4()),
        "key": secrets.token_urlsafe(32),
        "enabled": False,
    },
}
KEYS = auth.parse_key_map(DOCUMENT)


@pytest.fixture(autouse=True)
def clear_halt(monkeypatch: pytest.MonkeyPatch) -> None:
    async def not_halted(*_: object) -> Halt:
        return Halt(False, None, False, None)

    async def active(*_: object) -> bool:
        return True

    monkeypatch.setattr(risk_app, "_halt_of", not_halted)
    monkeypatch.setattr(risk_app, "_account_active", active)


def halt_body(account: str) -> bytes:
    return json.dumps({"account_id": account, "request_id": str(uuid.uuid4())}).encode()


def approval_body(account: str) -> bytes:
    return json.dumps(
        {
            "request_id": str(uuid.uuid4()),
            "account_id": account,
            "strategy": "trend_ema_rsi",
            "config_version": "3",
            "symbol": "BTC/USDT",
            "side": "buy",
            "entry_price": "64000.00",
            "stop_price": "63000.00",
            "signal_ts": "2026-12-15T00:00:00+00:00",
        }
    ).encode()


def post(path: str, body: bytes, key: str | bytes, key_id: str | None, **send: str) -> Any:
    secret = key if isinstance(key, bytes) else key.encode()
    headers = auth.signed_headers(secret, "POST", path, body, now=lambda: NOW, key_id=key_id)
    headers.update(send)
    app = create_app(None, SHARED, key_map=KEYS, clock=lambda: NOW)
    with TestClient(app) as client:
        return client.post(path, content=body, headers=headers)


PATHS = ["/v1/halt-check", "/v1/approvals"]


def body_for(path: str, account: str) -> bytes:
    return halt_body(account) if path == "/v1/halt-check" else approval_body(account)


@pytest.mark.parametrize("path", PATHS)
def test_a_key_for_one_account_is_refused_for_another_both_ways(path: str) -> None:
    for key, key_id, other in ((KEY_A, "bot-a", B), (KEY_B, "bot-b", A)):
        answer = post(path, body_for(path, other), key, key_id)
        assert answer.status_code == 403
        assert answer.json()["reasons"] == ["account_mismatch"]


def test_a_key_for_its_own_account_reaches_the_halt_check() -> None:
    answer = post("/v1/halt-check", halt_body(A), KEY_A, "bot-a")
    assert answer.status_code == 200 and answer.json()["halted"] is False


def test_an_approval_for_its_own_account_is_decided_not_refused_as_mismatch() -> None:
    answer = post("/v1/approvals", approval_body(A), KEY_A, "bot-a")
    assert "account_mismatch" not in answer.json()["reasons"]  # no database here: 503 refuse


@pytest.mark.parametrize("path", PATHS)
def test_rotation_is_per_key(path: str) -> None:
    assert post(path, body_for(path, A), OLD_A, "bot-a").status_code != 401  # A's previous: ok
    assert post(path, body_for(path, A), OLD_B, "bot-a").status_code == 401  # B's previous: no
    assert post(path, body_for(path, A), KEY_B, "bot-a").status_code == 401  # B's key under A's id


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    ("key", "key_id"),
    [
        (KEY_A, None),  # no key id once per-account keys exist (no fallback)
        (SHARED, None),  # the shared key is never accepted in this mode
        (KEY_A, "bot-unknown"),
        (KEY_A, "Bot-A"),  # malformed id
        (DOCUMENT["bot-off"]["key"], "bot-off"),  # a revoked (disabled) key
    ],
)
def test_unknown_missing_or_revoked_keys_are_refused(
    path: str, key: str | bytes, key_id: str | None
) -> None:
    answer = post(path, body_for(path, A), key, key_id)
    assert answer.status_code == 401
    assert answer.json()["reasons"] == ["unauthenticated"]


@pytest.mark.parametrize("path", PATHS)
def test_a_key_whose_account_is_disabled_is_refused(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requirement 5 (L-1), with the halt clear: the status alone refuses."""

    async def disabled(*_: object) -> bool:
        return False

    monkeypatch.setattr(risk_app, "_account_active", disabled)
    answer = post(path, body_for(path, A), KEY_A, "bot-a")
    assert answer.status_code == 403
    assert answer.json()["reasons"] == ["account_disabled"]


@pytest.mark.parametrize("path", PATHS)
def test_an_account_status_that_cannot_be_read_refuses(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unreadable(*_: object) -> bool:
        raise RuntimeError("database gone")

    monkeypatch.setattr(risk_app, "_account_active", unreadable)
    answer = post(path, body_for(path, A), KEY_A, "bot-a")
    out = answer.json()
    assert answer.status_code == 503
    assert out.get("halted") is True or out.get("decision") == "refuse"


def test_a_401_is_signed_with_the_shared_key_so_the_bot_cannot_verify_it() -> None:
    """L-2: the service cannot attribute an unauthenticated request, so it signs the refusal with
    the shared key; the bot, which holds only its own key, reads it as unverified (no entry)."""
    path, body = "/v1/halt-check", halt_body(A)
    headers = auth.signed_headers(
        OLD_B.encode(), "POST", path, body, now=lambda: NOW, key_id="bot-a"
    )
    with TestClient(create_app(None, SHARED, key_map=KEYS, clock=lambda: NOW)) as client:
        answer = client.post(path, content=body, headers=headers)
    assert answer.status_code == 401
    got = answer.headers[auth.RESPONSE_SIGNATURE_HEADER]
    sent = headers[auth.SIGNATURE_HEADER]
    assert got == auth.response_signature(SHARED, path, sent, answer.content)
    assert got != auth.response_signature(KEY_A.encode(), path, sent, answer.content)


def test_the_key_id_is_covered_by_the_signature() -> None:
    """Signed as bot-a, then relabelled bot-b: B's key cannot verify A's signature."""
    body = halt_body(B)
    answer = post("/v1/halt-check", body, KEY_A, "bot-a", **{auth.KEY_ID_HEADER: "bot-b"})
    assert answer.status_code == 401


def test_the_answer_is_signed_with_the_callers_own_key() -> None:
    path, body = "/v1/halt-check", halt_body(A)
    headers = auth.signed_headers(
        KEY_A.encode(), "POST", path, body, now=lambda: NOW, key_id="bot-a"
    )
    app = create_app(None, SHARED, key_map=KEYS, clock=lambda: NOW)
    with TestClient(app) as client:
        answer = client.post(path, content=body, headers=headers)
    expected = auth.response_signature(
        KEY_A.encode(), path, headers[auth.SIGNATURE_HEADER], answer.content
    )
    assert answer.headers[auth.RESPONSE_SIGNATURE_HEADER] == expected


def test_the_bot_signs_exactly_as_the_service_verifies() -> None:
    body = halt_body(A)
    bot = risk_http.signed_headers(KEY_A.encode(), "/v1/halt-check", body, NOW, key_id="bot-a")
    service = auth.signed_headers(
        KEY_A.encode(), "POST", "/v1/halt-check", body, now=lambda: NOW, key_id="bot-a"
    )
    assert bot[risk_http.SIGNATURE_HEADER] == service[auth.SIGNATURE_HEADER]
    assert bot[risk_http.KEY_ID_HEADER] == "bot-a"


@pytest.mark.parametrize(
    "document",
    [
        {},
        {"Bot-A": {"account_id": A, "key": KEY_A}},
        {"bot-a": {"account_id": A, "key": "short"}},
        {"bot-a": {"account_id": A.upper(), "key": KEY_A}},
        {"bot-a": {"account_id": A, "key": KEY_A, "previous_key": KEY_A}},
        {"bot-a": {"account_id": A, "key": KEY_A, "enabled": "yes"}},
        {"bot-a": {"account_id": A, "key": KEY_A, "extra": 1}},
        {"bot-a": {"account_id": A, "key": KEY_A}, "bot-b": {"account_id": A, "key": KEY_B}},
    ],
)
def test_an_invalid_key_map_stops_the_service(document: dict[str, Any]) -> None:
    with pytest.raises(auth.ServiceKeyError) as refused:
        auth.parse_key_map(document)
    assert KEY_A not in str(refused.value) and "short" not in str(refused.value)


def test_the_key_map_comes_from_a_secret_file_or_single_key_mode_stays(tmp_path: Path) -> None:
    assert auth.key_map_from_env({}) is None  # unset: single-key mode (TD-17), unchanged
    good = tmp_path / "keys.json"
    good.write_text(json.dumps(DOCUMENT), encoding="utf-8")
    assert set(auth.key_map_from_env({auth.KEY_MAP_ENV: str(good)}) or {}) == set(DOCUMENT)
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(auth.ServiceKeyError) as refused:
        auth.key_map_from_env({auth.KEY_MAP_ENV: str(bad)})
    assert "not json" not in str(refused.value)


@pytest.mark.parametrize("mine", ["key", "previous_key"])
@pytest.mark.parametrize("theirs", ["key", "previous_key"])
@pytest.mark.parametrize("enabled", [True, False])
def test_k1_two_entries_never_share_a_secret(mine: str, theirs: str, enabled: bool) -> None:
    """Else A's holder, naming B's key id, would be believed for B's account."""
    common = secrets.token_urlsafe(32)
    document: dict[str, Any] = {
        "bot-a": {"account_id": A, "key": KEY_A, mine: common},
        "bot-b": {"account_id": B, "key": KEY_B, theirs: common, "enabled": enabled},
    }
    with pytest.raises(auth.ServiceKeyError, match="bot-b: a secret is used") as refused:
        auth.parse_key_map(document)
    assert common not in str(refused.value)


@pytest.mark.parametrize("field", ["key", "previous_key"])
@pytest.mark.parametrize("name", [auth.KEY_ENV, auth.PREVIOUS_KEY_ENV])
def test_k1_no_entry_holds_the_services_own_key(tmp_path: Path, field: str, name: str) -> None:
    shared = secrets.token_urlsafe(32)
    path = tmp_path / "keys.json"
    path.write_text(json.dumps({"bot-a": {"account_id": A, "key": KEY_A, field: shared}}))
    environ = {auth.KEY_ENV: SHARED.decode(), auth.KEY_MAP_ENV: str(path)}
    assert auth.key_map_from_env(environ) is not None
    with pytest.raises(auth.ServiceKeyError) as refused:
        auth.key_map_from_env({**environ, name: shared})
    assert shared not in str(refused.value)


def test_k2_a_key_written_twice_stops_the_service(tmp_path: Path) -> None:
    """The last one would win: a revoked key id repeated without its flag would be enabled."""
    entry = f'"account_id": "{A}", "key": "{KEY_A}"'
    path = tmp_path / "keys.json"
    for document in (
        f'{{"bot-a": {{{entry}, "enabled": false}}, "bot-a": {{{entry}}}}}',
        f'{{"bot-a": {{{entry}, "enabled": false, "enabled": true}}}}',
    ):
        path.write_text(document, encoding="utf-8")
        with pytest.raises(auth.ServiceKeyError, match="repeats a key") as refused:
            auth.key_map_from_env({auth.KEY_MAP_ENV: str(path)})
        assert KEY_A not in str(refused.value)


def test_a_caller_key_never_shows_its_secret() -> None:
    assert KEY_A not in repr(KEYS["bot-a"]) and OLD_A not in repr(KEYS["bot-a"])


# --- TD-38 (#318): K-4 the account status in single-key mode too; K-5 the refusal counters ----


def send(path: str, body: bytes, *, key_map: bool, key: str | bytes = SHARED) -> tuple[Any, Any]:
    """One request; the answer and the app, whose counters a test reads afterwards."""
    secret = key if isinstance(key, bytes) else key.encode()
    key_id = "bot-a" if key_map else None
    headers = auth.signed_headers(secret, "POST", path, body, now=lambda: NOW, key_id=key_id)
    app = create_app(None, SHARED, key_map=KEYS if key_map else None, clock=lambda: NOW)
    with TestClient(app) as client:
        return client.post(path, content=body, headers=headers), app


def status_reads(monkeypatch: pytest.MonkeyPatch, active: bool | None) -> list[object]:
    """Replace the status read; ``None`` means it cannot be read. Records each account asked."""
    seen: list[object] = []

    async def read(_engine: object, account_id: object) -> bool:
        seen.append(account_id)
        if active is None:
            raise RuntimeError("database gone")
        return active

    monkeypatch.setattr(risk_app, "_account_active", read)
    return seen


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("key_map", [False, True])
def test_k4_a_disabled_account_is_refused_in_both_modes(
    path: str, key_map: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = status_reads(monkeypatch, active=False)
    answer, app = send(path, body_for(path, A), key_map=key_map, key=KEY_A if key_map else SHARED)
    assert answer.status_code == 403
    assert answer.json()["reasons"] == ["account_disabled"]
    assert [str(s) for s in seen] == [A]  # the body's account, the only one asked about
    assert app.state.auth_failures["account_disabled"] == 1  # K-5 on both endpoints


@pytest.mark.parametrize("path", PATHS)
def test_k4_an_unreadable_status_is_503_in_single_key_mode(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    status_reads(monkeypatch, active=None)
    answer, _ = send(path, body_for(path, A), key_map=False)
    out = answer.json()
    assert answer.status_code == 503
    assert out.get("halted") is True or out.get("decision") == "refuse"
    assert out.get("approval_id") is None


def test_k4_an_active_account_still_reaches_the_halt_check_in_single_key_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    status_reads(monkeypatch, active=True)
    answer, app = send("/v1/halt-check", halt_body(A), key_map=False)
    assert answer.status_code == 200 and answer.json()["halted"] is False
    assert sum(app.state.auth_failures.values()) == 0


@pytest.mark.parametrize("path", PATHS)
def test_k4_the_status_is_read_only_after_the_signature(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = status_reads(monkeypatch, active=False)
    answer, _ = send(path, body_for(path, A), key_map=False, key=b"not-the-shared-key")
    assert answer.status_code == 401 and seen == []


def test_k4_an_approval_without_a_readable_account_reads_no_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = status_reads(monkeypatch, active=False)
    body = json.loads(approval_body(A))
    body["account_id"] = "not-a-uuid"
    answer, _ = send("/v1/approvals", json.dumps(body).encode(), key_map=False)
    assert answer.json()["decision"] == "refuse" and seen == []
    assert "account_disabled" not in answer.json()["reasons"]


@pytest.mark.parametrize("path", PATHS)
def test_k5_a_mismatch_is_counted_on_both_endpoints(path: str) -> None:
    answer, app = send(path, body_for(path, B), key_map=True, key=KEY_A)
    assert answer.status_code == 403 and answer.json()["reasons"] == ["account_mismatch"]
    assert app.state.auth_failures["account_mismatch"] == 1
    assert app.state.auth_failures["account_disabled"] == 0


def test_k5_the_counters_appear_in_the_approval_refusal_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After a mismatch, the next unauthenticated approval logs every failure so far."""
    logged: list[dict[str, Any]] = []

    def warning(event: str, **fields: Any) -> None:
        logged.append({"event": event, **fields})

    monkeypatch.setattr(risk_app.log, "warning", warning)
    app = create_app(None, SHARED, key_map=KEYS, clock=lambda: NOW)
    path = "/v1/approvals"
    mismatch = approval_body(B)
    bad = approval_body(A)
    with TestClient(app) as client:
        for body, key in ((mismatch, KEY_A), (bad, KEY_B)):
            headers = auth.signed_headers(
                key.encode(), "POST", path, body, now=lambda: NOW, key_id="bot-a"
            )
            client.post(path, content=body, headers=headers)
    refused = [e for e in logged if e["event"] == "approval_unauthenticated"]
    assert refused and refused[-1]["failures"].get("account_mismatch") == 1
