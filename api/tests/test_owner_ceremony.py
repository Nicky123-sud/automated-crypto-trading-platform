"""Payload binding, identifiers, ceremonies and settings for S2-05, without a database."""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from pydantic import ValidationError

from tradeapi.owner import ceremony
from tradeapi.owner.ceremony import (
    CeremonyError,
    PayloadError,
    canonical_payload,
    credential_ref,
    decode_credential_id,
    encode_credential_id,
    payload_hash,
    raw_id_of,
    verify_assertion,
    verify_registration,
)
from tradeapi.owner.stepup import ACTIONS, step_up
from tradeapi.settings import WebAuthnConfig

from .conftest import make_settings
from .owner.soft_authenticator import SoftAuthenticator

CONFIG = WebAuthnConfig("platform.example.test", "Test", ("https://platform.example.test",))


# Payload binding ---------------------------------------------------------------------------------


def test_canonical_payload_is_order_and_space_independent() -> None:
    assert canonical_payload({"b": 1, "a": [1, {"z": "é", "y": None}]}) == (
        '{"a":[1,{"y":null,"z":"é"}],"b":1}'.encode()
    )
    assert payload_hash({"a": 1, "b": 2}) == payload_hash({"b": 2, "a": 1})
    assert payload_hash({"a": 1}) == hashlib.sha256(b'{"a":1}').digest()
    assert payload_hash({"a": 1}) != payload_hash({"a": 2})


@pytest.mark.parametrize(
    "payload",
    [[1], "x", None, {"amount": 1.5}, {"a": [0.1]}, {"a": {"b": float("nan")}}, {"x": "y" * 5000}],
)
def test_bad_payloads_are_refused(payload: Any) -> None:
    with pytest.raises(PayloadError):
        canonical_payload(payload)


def test_non_string_keys_are_refused() -> None:
    with pytest.raises(PayloadError):
        canonical_payload({"a": {1: "x"}})


# Identifiers -------------------------------------------------------------------------------------


def test_credential_ids_round_trip_and_never_appear_in_full_in_a_ref() -> None:
    raw = bytes(range(32))
    encoded = encode_credential_id(raw)
    assert decode_credential_id(encoded) == raw
    assert len(credential_ref(raw)) == 12 and credential_ref(raw) not in encoded


@pytest.mark.parametrize(
    "value", ["", "short", "not base64url!", "A" * 2000, "AAAAAAAAAAAAAAAAAAAAAA=="]
)
def test_invalid_credential_ids_decode_to_none(value: str) -> None:
    assert decode_credential_id(value) is None


def test_raw_id_of_a_malformed_assertion() -> None:
    with pytest.raises(CeremonyError) as raised:
        raw_id_of({"id": 3})
    assert raised.value.reason == "malformed"


# Ceremonies (genuine signatures, no database) ----------------------------------------------------


def registered(algorithm: Any = "ES256") -> tuple[SoftAuthenticator, ceremony.NewKey]:
    key = SoftAuthenticator(CONFIG.rp_id, CONFIG.origins[0], algorithm, backup_eligible=True)
    new = verify_registration(CONFIG, key.register(b"\x01" * 32), b"\x01" * 32)
    return key, new


@pytest.mark.parametrize("algorithm", ["ES256", "EdDSA"])
def test_registration_and_assertion_round_trip(algorithm: Any) -> None:
    key, new = registered(algorithm)
    assert new.credential_id == key.credential_id
    assert new.public_key == key.cose_public_key()
    assert new.backup_eligible is True and new.transports == ("nfc", "usb")
    result = verify_assertion(
        CONFIG,
        key.assert_(b"\x02" * 32),
        challenge=b"\x02" * 32,
        public_key=new.public_key,
        stored_sign_count=0,
    )
    assert result.credential_id == key.credential_id and result.new_sign_count == 1


def test_an_unknown_transport_is_dropped() -> None:
    key = SoftAuthenticator(CONFIG.rp_id, CONFIG.origins[0])
    credential = key.register(b"\x01" * 32)
    credential["response"]["transports"] = ["usb", "carrier-pigeon", 3]
    assert verify_registration(CONFIG, credential, b"\x01" * 32).transports == ("usb",)
    credential["response"]["transports"] = "usb"
    assert verify_registration(CONFIG, credential, b"\x01" * 32).transports == ()


def test_a_wrong_registration_challenge_is_refused() -> None:
    key = SoftAuthenticator(CONFIG.rp_id, CONFIG.origins[0])
    with pytest.raises(CeremonyError) as raised:
        verify_registration(CONFIG, key.register(b"\x01" * 32), b"\x09" * 32)
    assert raised.value.reason == "registration"


def test_the_counter_is_checked_after_the_signature() -> None:
    key, new = registered()
    # A forged assertion with a low counter fails on the signature, not as a counter regression.
    with pytest.raises(CeremonyError) as raised:
        verify_assertion(
            CONFIG,
            key.assert_(b"\x02" * 32, counter=1, tamper_signature=True),
            challenge=b"\x02" * 32,
            public_key=new.public_key,
            stored_sign_count=5,
        )
    assert raised.value.reason == "assertion"
    with pytest.raises(CeremonyError) as raised:
        verify_assertion(
            CONFIG,
            key.assert_(b"\x02" * 32, counter=5),
            challenge=b"\x02" * 32,
            public_key=new.public_key,
            stored_sign_count=5,
        )
    assert raised.value.reason == "sign_count"


def test_options_require_user_verification_and_only_two_algorithms() -> None:
    import uuid  # noqa: PLC0415

    options = ceremony.registration_options(
        CONFIG,
        user_id=uuid.uuid4(),
        user_name="u@example.invalid",
        challenge=b"\x03" * 32,
        exclude=[b"\x04" * 32],
    )
    assert options["authenticatorSelection"]["userVerification"] == "required"
    assert options["attestation"] == "none"
    assert [p["alg"] for p in options["pubKeyCredParams"]] == [-7, -8]
    assert options["timeout"] == 120000 and len(options["excludeCredentials"]) == 1


def test_step_up_rejects_an_unknown_action() -> None:
    with pytest.raises(ValueError, match="unknown step-up action"):
        step_up("risk.halt.clear")
    assert set(ACTIONS) == {
        "owner.ping",
        "webauthn.register",
        "webauthn.revoke",
        # S2-13a, decision 4
        "platform.invite",
        "platform.invitation.withdraw",  # S2-25
        "platform.user.disable",
        "platform.user.enable",
        "platform.user.password_reset",  # TD-54
        "platform.user.totp_reset",  # TD-70
        "platform.account.disable",
        "platform.account.enable",
        "account.viewer.grant",
        "account.viewer.revoke",
        "user.erase",  # TD-07
        "account.exchange_key.put",  # S2-14a
        "account.exchange_key.delete",  # S2-14a
        "strategy_config.approve",  # S3-09a
        "strategy_config.withdraw",  # TD-48
        "halt.stop.account",  # S4-07a
        "halt.stop.platform",
        "halt.clear",
        "capital.starting.set",  # S4-03
        "capital.ratchet.set",
        "capital.sweep.confirm",  # S4-13
        "risk.limits.change",  # TD-67
    }
    # Every action has its own phrase, so a typed confirmation names exactly one action.
    assert len({spec.phrase for spec in ACTIONS.values()}) == len(ACTIONS)
    # Platform actions are never bound to an account; the account owner's always are.
    assert {a for a, s in ACTIONS.items() if s.scope == "account"} == {
        "owner.ping",
        "account.viewer.grant",
        "account.viewer.revoke",
        "account.exchange_key.put",  # S2-14a: bound to the session's account
        "account.exchange_key.delete",
        "strategy_config.approve",  # S3-09a: bound to the session's account
        "strategy_config.withdraw",
        "halt.stop.account",  # S4-07a: bound to the session's account
        "capital.sweep.confirm",  # S4-13: bound to the session's account
        "risk.limits.change",  # TD-67: bound to the session's account
    }


# Settings ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        {"WEBAUTHN_RP_ID": "platform.example.test"},
        {"WEBAUTHN_ORIGINS": "https://platform.example.test"},
        {
            "WEBAUTHN_RP_ID": "Platform.Example.Test",
            "WEBAUTHN_ORIGINS": "https://platform.example.test",
        },
        {"WEBAUTHN_RP_ID": "x.test:443", "WEBAUTHN_ORIGINS": "https://x.test"},
        {"WEBAUTHN_RP_ID": "x.test", "WEBAUTHN_ORIGINS": "http://x.test"},
        {"WEBAUTHN_RP_ID": "x.test", "WEBAUTHN_ORIGINS": "https://evil.test"},
        {"WEBAUTHN_RP_ID": "x.test", "WEBAUTHN_ORIGINS": "https://notx.test"},
        {"WEBAUTHN_RP_ID": "x.test", "WEBAUTHN_ORIGINS": "https://x.test/path"},
        {"WEBAUTHN_RP_ID": "x.test", "WEBAUTHN_ORIGINS": "https://user@x.test"},
        {
            "env": "production",
            "WEBAUTHN_RP_ID": "localhost",
            "WEBAUTHN_ORIGINS": "https://localhost",
        },
        {
            "env": "production",
            "WEBAUTHN_RP_ID": "localhost",
            "WEBAUTHN_ORIGINS": "http://localhost:5173",
        },
    ],
)
def test_invalid_relying_party_settings_stop_the_api(values: dict[str, str]) -> None:
    with pytest.raises(ValidationError) as raised:
        make_settings(**values)
    assert "evil" not in str(raised.value.errors(include_input=False))


def test_valid_relying_party_settings() -> None:
    local = make_settings(WEBAUTHN_RP_ID="localhost", WEBAUTHN_ORIGINS="http://localhost:5173")
    assert local.webauthn == WebAuthnConfig(
        "localhost", "Trading platform", ("http://localhost:5173",)
    )
    production = make_settings(
        env="production",
        WEBAUTHN_RP_ID="example.test",
        WEBAUTHN_ORIGINS="https://example.test, https://app.example.test:8443",
        WEBAUTHN_RP_NAME="Platform",
    )
    assert production.webauthn is not None
    assert production.webauthn.origins == ("https://example.test", "https://app.example.test:8443")
    assert make_settings().webauthn is None
