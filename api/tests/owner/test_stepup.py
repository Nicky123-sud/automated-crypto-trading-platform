"""Per-action step-up: every row of the S2-05 failure-mode table (decision A39).

The protected action is ``POST /api/v1/owner/ping`` (action ``owner.ping``, phrase ``PING``, bound
to the session's active account). Each refusal is checked for its status, its error code, its audit
reason, and that the action did not happen.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text

from ..auth.conftest import (
    Services,
    owner_execute,
    owner_rows,
    services,  # noqa: F401 - the session fixture
)
from .conftest import ORIGIN, RP_ID, KeyClient, audit_rows
from .soft_authenticator import SoftAuthenticator, other_key

Factory = Any
PAYLOAD = {"note": "hello", "n": 1}


@pytest.fixture
def owner(make_keys: Factory) -> KeyClient:
    client: KeyClient = make_keys()
    assert client.register("primary").status_code == 201
    return client


def stepups(services: Services, client: KeyClient) -> list[tuple[str, str | None]]:  # noqa: F811
    rows = audit_rows(services, client.user.id, "auth.stepup")
    return [(str(action), details.get("reason")) for action, details in rows]


def assert_refused(
    services: Services,  # noqa: F811
    client: KeyClient,
    response: Any,
    expected: tuple[str, str],
    status: int = 403,
) -> None:
    code, reason = expected
    assert response.status_code == status, response.text
    assert response.json()["code"] == code
    assert stepups(services, client)[-1] == ("auth.stepup.failed", reason)


# The happy path ----------------------------------------------------------------------------------


def test_a_valid_step_up_authorises_the_action_once(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    proof = owner.proof("primary", "owner.ping", PAYLOAD)
    response = owner.ping(PAYLOAD, proof)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok" and body["action"] == "owner.ping"
    ok = audit_rows(services, owner.user.id, "auth.stepup.ok")
    assert len(ok) == 1 and ok[0][1]["payload_hash"] == body["payload_hash"]
    assert ok[0][1]["step_action"] == "owner.ping"

    replayed = owner.ping(PAYLOAD, proof)  # the same assertion again
    assert_refused(services, owner, replayed, ("step_up_failed", "challenge"))


def test_an_eddsa_key_works_too(make_keys: Factory) -> None:
    client: KeyClient = make_keys()
    key = SoftAuthenticator(RP_ID, ORIGIN, "EdDSA")
    assert client.register("primary", key).status_code == 201
    proof = client.proof("primary", "owner.ping", PAYLOAD)
    assert client.ping(PAYLOAD, proof).status_code == 200


def test_the_challenge_carries_the_binding_and_the_phrase(owner: KeyClient) -> None:
    response = owner.challenge("owner.ping", PAYLOAD)
    body = response.json()
    assert body["confirmation"] == "PING" and body["expires_in"] == 120
    assert len(bytes.fromhex(body["payload_hash"])) == 32
    options = body["options"]
    assert options["rpId"] == RP_ID and options["userVerification"] == "required"
    assert [c["id"] for c in options["allowCredentials"]] == [
        k["id"] for k in owner.get("/webauthn/credentials").json()
    ]


# Signature, origin, RP ID, flags -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("assertion"),
    [
        {"origin": "https://evil.example.test"},
        {"origin": "http://platform.example.test"},
        {"rp_id": "evil.example.test"},
        {"tamper_signature": True},
        {"signing_key": "other"},
        {"user_verified": False},
        {"user_present": False},
        {"kind": "webauthn.create"},
    ],
    ids=["origin", "http-origin", "rp-id", "signature", "other-key", "no-uv", "no-up", "type"],
)
def test_assertion_checks_are_enforced(
    owner: KeyClient,
    services: Services,  # noqa: F811
    assertion: dict[str, Any],
) -> None:
    if assertion.get("signing_key") == "other":
        assertion = {"signing_key": other_key()}
    proof = owner.proof("primary", "owner.ping", PAYLOAD, **assertion)
    assert_refused(services, owner, owner.ping(PAYLOAD, proof), ("step_up_failed", "assertion"))


def test_a_lower_sign_count_is_refused_and_audited_but_the_key_stays(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    assert owner.ping(PAYLOAD, owner.proof("primary", "owner.ping", PAYLOAD)).status_code == 200
    stale = owner.proof("primary", "owner.ping", PAYLOAD, counter=1)  # not above the stored 1
    assert_refused(services, owner, owner.ping(PAYLOAD, stale), ("step_up_failed", "sign_count"))
    regressions = audit_rows(services, owner.user.id, "auth.webauthn.sign_count_regression")
    assert len(regressions) == 1 and regressions[0][1]["stored"] == 1
    keys = owner.get("/webauthn/credentials").json()
    assert keys[0]["revoked_at"] is None


def test_a_counter_of_zero_is_accepted_only_while_both_are_zero(make_keys: Factory) -> None:
    client: KeyClient = make_keys()
    assert client.register("primary").status_code == 201
    for _ in range(2):  # an authenticator without a counter always reports 0
        proof = client.proof("primary", "owner.ping", PAYLOAD, counter=0)
        assert client.ping(PAYLOAD, proof).status_code == 200


# Challenge binding -------------------------------------------------------------------------------


def test_an_expired_challenge_is_refused(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    proof = owner.proof("primary", "owner.ping", PAYLOAD)
    owner_execute(
        services,
        "UPDATE webauthn_challenges SET created_at = now() - interval '3 minutes',"
        " expires_at = now() - interval '1 minute' WHERE id = CAST(:c AS uuid)",
        c=proof["challenge_id"],
        u=owner.user.id,
    )
    assert_refused(services, owner, owner.ping(PAYLOAD, proof), ("step_up_failed", "challenge"))


def test_another_actions_challenge_cannot_authorise_this_one(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    proof = owner.proof("primary", "webauthn.revoke", {"credential_id": "x" * 22})
    proof["confirmation"] = "PING"
    assert_refused(services, owner, owner.ping(PAYLOAD, proof), ("step_up_failed", "challenge"))


def test_another_payload_cannot_use_this_challenge(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    proof = owner.proof("primary", "owner.ping", PAYLOAD)
    changed = {**PAYLOAD, "n": 2}
    assert_refused(services, owner, owner.ping(changed, proof), ("step_up_failed", "challenge"))
    # A binding mismatch consumes nothing: only the exact bound request can still use it.
    assert owner.ping(PAYLOAD, proof).status_code == 200


def test_a_challenge_from_another_session_is_refused(
    owner: KeyClient,
    make_keys: Factory,
    services: Services,  # noqa: F811
) -> None:
    proof = owner.proof("primary", "owner.ping", PAYLOAD)
    owner.auth.sign_in(owner.user)  # a new session for the same user (new cookie)
    assert_refused(services, owner, owner.ping(PAYLOAD, proof), ("step_up_failed", "challenge"))


def test_a_challenge_for_another_user_is_refused(
    owner: KeyClient,
    make_keys: Factory,
    services: Services,  # noqa: F811
) -> None:
    mallory: KeyClient = make_keys()
    assert mallory.register("primary").status_code == 201
    stolen = owner.proof("primary", "owner.ping", PAYLOAD)  # alice's challenge and assertion
    assert_refused(
        services, mallory, mallory.ping(PAYLOAD, stolen), ("step_up_failed", "challenge")
    )
    # Mallory's own challenge answered with alice's key: the key is not mallory's.
    response = mallory.challenge("owner.ping", PAYLOAD).json()
    from .soft_authenticator import unb64url  # noqa: PLC0415

    forged = {
        "challenge_id": response["challenge_id"],
        "credential": owner.keys["primary"].assert_(unb64url(response["options"]["challenge"])),
        "confirmation": "PING",
    }
    assert_refused(
        services, mallory, mallory.ping(PAYLOAD, forged), ("step_up_failed", "credential")
    )


def test_a_challenge_for_another_account_is_refused(
    make_keys: Factory,
    services: Services,  # noqa: F811
) -> None:
    client: KeyClient = make_keys(accounts=2)
    first, second = client.user.accounts
    switched = client.post("/auth/account", {"account_id": str(first)})
    assert switched.status_code == 200, switched.text
    assert client.register("primary").status_code == 201
    proof = client.proof("primary", "owner.ping", PAYLOAD)  # bound to the first account
    from tradeapi.auth.crypto import token_hash  # noqa: PLC0415

    token = client.http.cookies.get("__Host-session")
    assert token is not None
    owner_execute(
        services,
        "UPDATE sessions SET active_account_id = :acct WHERE id_hash = :h",
        acct=second,
        h=token_hash(token),
        u=client.user.id,
    )
    assert_refused(services, client, client.ping(PAYLOAD, proof), ("step_up_failed", "challenge"))


def test_an_account_action_needs_an_active_account(make_keys: Factory) -> None:
    client: KeyClient = make_keys(accounts=2)  # two accounts: none chosen yet
    assert client.register("primary").status_code == 201
    response = client.challenge("owner.ping", PAYLOAD)
    assert response.status_code == 403
    assert response.json()["code"] == "no_active_account"


# Typed confirmation ------------------------------------------------------------------------------


@pytest.mark.parametrize("phrase", ["", "ping", "PING ", "CLEAR HALT"])
def test_a_wrong_confirmation_changes_nothing(
    owner: KeyClient,
    services: Services,  # noqa: F811
    phrase: str,
) -> None:
    proof = owner.proof("primary", "owner.ping", PAYLOAD)
    wrong = {**proof, "confirmation": phrase}
    assert_refused(
        services, owner, owner.ping(PAYLOAD, wrong), ("confirmation_required", "confirmation")
    )
    # Nothing changed: the challenge is still unused, so the right phrase still works.
    assert owner.ping(PAYLOAD, proof).status_code == 200


def test_without_a_step_up_the_action_is_refused(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    assert_refused(services, owner, owner.ping(PAYLOAD, None), ("step_up_required", "missing"))


# Keys ---------------------------------------------------------------------------------------------


def test_a_revoked_key_cannot_step_up(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    assert owner.register("backup", via="primary").status_code == 201
    backup_id = owner.get("/webauthn/credentials").json()[1]["id"]
    proof = owner.proof(
        "primary", "webauthn.revoke", {"credential_id": backup_id}, confirmation="REVOKE KEY"
    )
    revoked = owner.post(
        f"/webauthn/credentials/{backup_id}/revoke",
        {"payload": {"credential_id": backup_id}, "step_up": proof},
    )
    assert revoked.status_code == 200, revoked.text
    late = owner.proof("backup", "owner.ping", PAYLOAD)
    assert_refused(services, owner, owner.ping(PAYLOAD, late), ("step_up_failed", "credential"))


def test_no_key_no_challenge(make_keys: Factory) -> None:
    client: KeyClient = make_keys()
    response = client.challenge("owner.ping", PAYLOAD)
    assert response.status_code == 409
    assert response.json()["code"] == "no_keys"


# Requests that never reach the key ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"action": "risk.halt.clear", "payload": {}}, "unknown_action"),
        ({"action": "owner.ping", "payload": {"amount": 1.5}}, "invalid_payload"),
        ({"action": "owner.ping", "payload": {"big": "x" * 5000}}, "invalid_payload"),
    ],
)
def test_bad_challenge_requests(owner: KeyClient, body: dict[str, Any], code: str) -> None:
    response = owner.post("/owner/challenge", body)
    assert response.status_code == 422
    assert response.json()["code"] == code


def test_a_malformed_assertion_is_refused(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    proof = owner.proof("primary", "owner.ping", PAYLOAD)
    proof["credential"] = {"id": "not-base64url!", "type": "public-key"}
    assert_refused(services, owner, owner.ping(PAYLOAD, proof), ("step_up_failed", "malformed"))


def test_at_most_ten_open_challenges(owner: KeyClient) -> None:
    for _ in range(10):
        assert owner.challenge("owner.ping", PAYLOAD).status_code == 200
    response = owner.challenge("owner.ping", PAYLOAD)
    assert response.status_code == 429
    assert response.json()["code"] == "too_many_challenges"


# Failing closed ----------------------------------------------------------------------------------


def test_an_audit_failure_fails_the_step_up_closed(
    owner: KeyClient,
    services: Services,  # noqa: F811
) -> None:
    proof = owner.proof("primary", "owner.ping", PAYLOAD)
    with services.owner.begin() as conn:
        seq, digest = conn.execute(text("SELECT seq, hash FROM audit_chain_head")).one()
        conn.execute(text("DELETE FROM audit_chain_head"))
    try:
        response = owner.ping(PAYLOAD, proof)
        assert response.status_code == 500
        assert response.json()["code"] == "internal_error"
    finally:
        owner_execute(
            services,
            "INSERT INTO audit_chain_head (id, seq, hash) VALUES (1, :s, :h)",
            s=seq,
            h=digest,
        )
    # The step-up rolled back as a whole: the challenge is unused and the counter unchanged.
    ((used, count),) = owner_rows(
        services,
        "SELECT c.used_at IS NOT NULL, k.sign_count"
        " FROM webauthn_challenges c, webauthn_credentials k"
        " WHERE c.id = CAST(:c AS uuid) AND k.user_id = :u",
        c=proof["challenge_id"],
        u=owner.user.id,
    )
    assert (used, count) == (False, 0)


def test_no_assertion_or_challenge_reaches_the_log(owner: KeyClient, logs: Any) -> None:
    proof = owner.proof("primary", "owner.ping", PAYLOAD)
    assert owner.ping(PAYLOAD, proof).status_code == 200
    text_out = logs.stream.getvalue()
    for secret in (
        proof["credential"]["response"]["signature"],
        proof["credential"]["response"]["clientDataJSON"],
        proof["credential"]["id"],
    ):
        assert secret not in text_out
