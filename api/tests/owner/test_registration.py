"""Registering hardware keys: primary and backup, TOTP and step-up rules (S2-05)."""

from __future__ import annotations

from typing import Any

import pytest

from ..auth.conftest import (
    Services,
    owner_rows,
    services,  # noqa: F401 - the session fixture
)
from .conftest import ORIGIN, RP_ID, KeyClient, audit_rows
from .soft_authenticator import SoftAuthenticator, unb64url

Factory = Any


def test_primary_then_backup_key(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    first = owner.register("primary")
    assert first.status_code == 201, first.text
    assert first.json()["active_keys"] == 1
    assert first.json()["backup_registered"] is False

    without_step_up = owner.options("backup")
    assert without_step_up.status_code == 403
    assert without_step_up.json()["code"] == "step_up_required"

    second = owner.register("backup", SoftAuthenticator(RP_ID, ORIGIN, "EdDSA"), via="primary")
    assert second.status_code == 201, second.text
    assert second.json()["active_keys"] == 2
    assert second.json()["backup_registered"] is True

    listed = owner.get("/webauthn/credentials")
    assert listed.status_code == 200
    assert [k["label"] for k in listed.json()] == ["primary", "backup"]
    for key in listed.json():
        assert "public_key" not in key and key["revoked_at"] is None
        assert key["transports"] == ["nfc", "usb"]


def test_the_first_key_needs_a_valid_totp_code(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    wrong = owner.options("primary", code="000000" if owner.next_code() != "000000" else "111111")
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "invalid_code"


def test_a_totp_code_is_never_accepted_twice(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    code = owner.next_code()
    assert owner.options("primary", code=code).status_code == 200
    owner.auth.clock.now -= 61  # back into the same TOTP step: the same code again
    replay = owner.options("primary", code=code)
    assert replay.status_code == 401


def test_a_further_key_needs_a_fresh_totp_code_too(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    assert owner.register("primary").status_code == 201
    proof = owner.proof("primary", "webauthn.register", {"label": "backup"})
    wrong = owner.options("backup", step_up=proof, code="000000")
    if wrong.status_code != 401:  # the 1-in-a-million chance that 000000 is the right code
        pytest.skip("000000 happened to be the current code")
    assert wrong.json()["code"] == "invalid_code"


def test_a_step_up_for_another_label_cannot_add_a_key(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    assert owner.register("primary").status_code == 201
    proof = owner.proof("primary", "webauthn.register", {"label": "backup"})
    response = owner.options("spare", step_up=proof)
    assert response.status_code == 403
    assert response.json()["code"] == "step_up_failed"


@pytest.mark.parametrize(
    ("change", "value"),
    [
        ("origin", "https://evil.example.test"),
        ("origin", "http://platform.example.test"),
        ("rp_id", "evil.example.test"),
        ("user_verified", False),
        ("user_present", False),
        ("kind", "webauthn.get"),
    ],
)
def test_registration_checks_are_enforced(make_keys: Factory, change: str, value: object) -> None:
    owner: KeyClient = make_keys()
    options = owner.options("primary")
    assert options.status_code == 200, options.text
    body = options.json()
    key = SoftAuthenticator(RP_ID, ORIGIN)
    changes: Any = {change: value}
    credential = key.register(unb64url(body["options"]["challenge"]), **changes)
    response = owner.verify(body["challenge_id"], "primary", credential)
    assert response.status_code == 403
    assert response.json()["code"] == "registration_failed"
    assert owner.get("/webauthn/credentials").json() == []


def test_a_registration_challenge_is_single_use(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    body = owner.options("primary").json()
    challenge = unb64url(body["options"]["challenge"])
    first = owner.verify(
        body["challenge_id"], "primary", SoftAuthenticator(RP_ID, ORIGIN).register(challenge)
    )
    assert first.status_code == 201
    again = owner.verify(
        body["challenge_id"], "primary", SoftAuthenticator(RP_ID, ORIGIN).register(challenge)
    )
    assert again.status_code == 403


def test_the_label_is_bound_from_options_to_verify(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    body = owner.options("primary").json()
    credential = SoftAuthenticator(RP_ID, ORIGIN).register(unb64url(body["options"]["challenge"]))
    swapped = owner.verify(body["challenge_id"], "other", credential)
    assert swapped.status_code == 403
    assert swapped.json()["code"] == "registration_failed"


def test_a_wrong_challenge_is_refused(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    body = owner.options("primary").json()
    credential = SoftAuthenticator(RP_ID, ORIGIN).register(b"\x07" * 32)
    assert owner.verify(body["challenge_id"], "primary", credential).status_code == 403


def test_the_same_authenticator_cannot_be_registered_twice(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    key = SoftAuthenticator(RP_ID, ORIGIN)
    assert owner.register("primary", key).status_code == 201
    again = owner.register("again", key, via="primary")
    assert again.status_code == 409
    assert again.json()["code"] == "key_exists"


def test_labels_are_unique_and_valid(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    assert owner.register("primary").status_code == 201
    proof = owner.proof("primary", "webauthn.register", {"label": "primary"})
    taken = owner.options("primary", step_up=proof)
    assert taken.status_code == 409
    assert taken.json()["code"] == "label_taken"
    for bad in ("", "x" * 41, "<script>"):
        assert owner.options(bad).status_code == 422


def test_at_most_ten_active_keys(make_keys: Factory) -> None:
    owner: KeyClient = make_keys()
    assert owner.register("k0").status_code == 201
    for i in range(1, 10):
        assert owner.register(f"k{i}", via="k0").status_code == 201
    proof = owner.proof("k0", "webauthn.register", {"label": "k10"})
    response = owner.options("k10", step_up=proof)
    assert response.status_code == 409
    assert response.json()["code"] == "too_many_keys"


def test_a_user_sees_only_their_own_keys(make_keys: Factory) -> None:
    alice: KeyClient = make_keys()
    bob: KeyClient = make_keys()
    assert alice.register("primary").status_code == 201
    assert bob.get("/webauthn/credentials").json() == []


def test_only_the_public_key_and_metadata_are_stored(
    make_keys: Factory,
    services: Services,  # noqa: F811
) -> None:
    owner: KeyClient = make_keys()
    key = SoftAuthenticator(RP_ID, ORIGIN)
    assert owner.register("primary", key).status_code == 201
    columns = [
        r[0]
        for r in owner_rows(
            services,
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'webauthn_credentials' ORDER BY ordinal_position",
        )
    ]
    assert columns == [
        "credential_id",
        "user_id",
        "public_key",
        "sign_count",
        "created_at",
        "label",
        "aaguid",
        "transports",
        "backup_eligible",
        "backup_state",
        "last_used_at",
        "revoked_at",
        "revoked_reason",
    ]
    ((public_key, aaguid),) = owner_rows(
        services,
        "SELECT public_key, aaguid FROM webauthn_credentials WHERE user_id = :u",
        u=owner.user.id,
    )
    assert bytes(public_key) == key.cose_public_key()
    assert aaguid.bytes == key.aaguid


def test_registration_is_audited_without_the_credential_id(
    make_keys: Factory,
    services: Services,  # noqa: F811
) -> None:
    owner: KeyClient = make_keys()
    key = SoftAuthenticator(RP_ID, ORIGIN)
    assert owner.register("primary", key).status_code == 201
    rows = audit_rows(services, owner.user.id, "auth.webauthn")
    assert [r[0] for r in rows] == ["auth.webauthn.registered"]
    details = rows[0][1]
    assert details["label"] == "primary" and details["keys"] == 1
    assert len(details["credential"]) == 12
    from .soft_authenticator import b64url  # noqa: PLC0415

    flat = str(rows)
    assert b64url(key.credential_id) not in flat and key.credential_id.hex() not in flat
