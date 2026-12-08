"""Revoking keys, the last-key rule, recovery, and where the routes exist (S2-05)."""

from __future__ import annotations

import io
from contextlib import redirect_stderr, redirect_stdout
from typing import Any

from fastapi.testclient import TestClient

from tradeapi.app import create_app
from tradeapi.bootstrap_owner import main as bootstrap_main
from tradeapi.rbac import check_declarations

from ..auth.conftest import (
    HMAC_KEY,
    OWNER_URL,
    Services,
    owner_rows,
    services,  # noqa: F401 - the session fixture
)
from ..conftest import make_settings
from .conftest import KeyClient, audit_rows

Factory = Any


def key_ids(client: KeyClient) -> list[str]:
    return [k["id"] for k in client.get("/webauthn/credentials").json() if k["revoked_at"] is None]


def revoke(client: KeyClient, target: str, *, using: str, payload_id: str | None = None) -> Any:
    payload = {"credential_id": payload_id or target}
    proof = client.proof(using, "webauthn.revoke", payload)
    return client.post(
        f"/webauthn/credentials/{target}/revoke", {"payload": payload, "step_up": proof}
    )


def test_revoke_the_backup_then_the_last_key_stays(
    make_keys: Factory,
    services: Services,  # noqa: F811
) -> None:
    client: KeyClient = make_keys()
    assert client.register("primary").status_code == 201
    assert client.register("backup", via="primary").status_code == 201
    primary, backup = key_ids(client)

    response = revoke(client, backup, using="primary")
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "revoked", "active_keys": 1}
    listed = client.get("/webauthn/credentials").json()
    assert [(k["label"], k["revoked_reason"]) for k in listed] == [
        ("primary", None),
        ("backup", "user"),
    ]

    last = revoke(client, primary, using="primary")
    assert last.status_code == 409
    assert last.json()["code"] == "last_key"
    assert key_ids(client) == [primary]
    actions = [a for a, _ in audit_rows(services, client.user.id, "auth.webauthn.revoked")]
    assert actions == ["auth.webauthn.revoked"]


def test_a_revoked_label_can_be_registered_again(make_keys: Factory) -> None:
    client: KeyClient = make_keys()
    assert client.register("primary").status_code == 201
    assert client.register("backup", via="primary").status_code == 201
    backup = key_ids(client)[1]
    assert revoke(client, backup, using="primary").status_code == 200
    assert client.register("backup", via="primary").status_code == 201


def test_the_payload_must_name_the_key_in_the_url(make_keys: Factory) -> None:
    client: KeyClient = make_keys()
    assert client.register("primary").status_code == 201
    assert client.register("backup", via="primary").status_code == 201
    primary, backup = key_ids(client)
    response = revoke(client, backup, using="primary", payload_id=primary)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_payload"
    assert key_ids(client) == [primary, backup]


def test_revoking_an_unknown_or_foreign_key_is_not_found(make_keys: Factory) -> None:
    alice: KeyClient = make_keys()
    bob: KeyClient = make_keys()
    for client in (alice, bob):
        assert client.register("primary").status_code == 201
        assert client.register("backup", via="primary").status_code == 201
    bobs_backup = key_ids(bob)[1]
    response = revoke(alice, bobs_backup, using="primary")
    assert response.status_code == 404
    assert len(key_ids(bob)) == 2
    bad = alice.post(
        "/webauthn/credentials/not-a-key/revoke", {"payload": {"credential_id": "not-a-key"}}
    )
    assert bad.status_code in {403, 422}  # no step-up, or an invalid id: never a revocation


def test_recovery_revokes_every_key_and_a_fresh_totp_registers_again(
    make_keys: Factory,
    services: Services,  # noqa: F811
) -> None:
    client: KeyClient = make_keys()
    assert client.register("primary").status_code == 201
    assert client.register("backup", via="primary").status_code == 201
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = bootstrap_main(
            ["webauthn-reset", "--email", client.user.email],
            env={"DATABASE_URL": OWNER_URL or "", "AUTH_HMAC_KEY": HMAC_KEY},  # TD-07
        )
    assert code == 0, err.getvalue()
    assert "hardware keys revoked: 2" in out.getvalue()
    assert OWNER_URL is not None and OWNER_URL.split("@")[0] not in out.getvalue() + err.getvalue()
    reasons = owner_rows(
        services,
        "SELECT revoked_reason FROM webauthn_credentials WHERE user_id = :u",
        u=client.user.id,
    )
    assert sorted(r[0] for r in reasons) == ["recovery", "recovery"]
    events = audit_rows(services, client.user.id, "auth.webauthn.recovery_reset")
    assert events[-1][1] == {"keys_revoked": 2}
    # With no active key, the next key needs a fresh TOTP code only.
    assert client.register("new-primary").status_code == 201


def test_recovery_input_errors() -> None:
    err = io.StringIO()
    with redirect_stderr(err):
        assert bootstrap_main(["webauthn-reset", "--email", "x@example.com"], env={}) == 2
        assert (
            bootstrap_main(
                ["webauthn-reset", "--email", "nobody@example.invalid"],
                env={"DATABASE_URL": OWNER_URL or "", "AUTH_HMAC_KEY": HMAC_KEY},
            )
            == 2
        )
        assert (
            bootstrap_main(
                ["webauthn-reset", "--email", "x@example.com"],
                env={
                    "DATABASE_URL": "postgresql+psycopg://n:placeholder-pw@127.0.0.1:1/none",
                    "AUTH_HMAC_KEY": HMAC_KEY,
                },
            )
            == 2
        )
    text = err.getvalue()
    assert "DATABASE_URL" in text and "AUTH_HMAC_KEY" in text  # both named when missing
    assert "no user has that email" in text
    assert "placeholder-pw" not in text


def test_ping_exists_only_outside_production(services: Services) -> None:  # noqa: F811
    production = create_app(
        make_settings(
            env="production",
            WEBAUTHN_RP_ID="platform.example.test",
            WEBAUTHN_ORIGINS="https://platform.example.test",
        ),
        checks={},
    )
    routes = check_declarations(production)  # expands included routers
    assert "POST /api/v1/owner/challenge" in routes
    assert "POST /api/v1/owner/ping" not in routes
    with TestClient(production, base_url="https://testserver") as client:
        assert client.post("/api/v1/owner/ping", json={}).status_code == 404


def test_without_a_relying_party_the_routes_fail_closed(make_keys: Factory) -> None:
    client: KeyClient = make_keys()
    client.http.app.state.webauthn = None  # type: ignore[attr-defined]
    response = client.options("primary")
    assert response.status_code == 503
    assert response.json()["code"] == "webauthn_unavailable"
    assert client.challenge("owner.ping", {}).status_code == 503
