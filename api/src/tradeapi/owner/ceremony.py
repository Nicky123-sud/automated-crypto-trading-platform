"""WebAuthn ceremonies over py_webauthn (S2-05, decision A39).

Fixed choices (ticket decisions 3 and 8):

- user verification is **required** for registration and assertion;
- algorithms ES256 (-7) and EdDSA (-8) only;
- attestation ``none`` is requested: there is no attestation trust chain (documented limit); the
  AAGUID is stored for later review;
- the RP ID and the allowed origins come only from settings (:class:`WebAuthnConfig`);
- the sign count is checked **after** the signature is verified, so only a genuine assertion can be
  recorded as a counter regression (the rule is py_webauthn's: refused when the new count is not
  greater than the stored one, if either is non-zero).

Only the public key leaves this module for storage; the private key never reaches the server.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final, Literal
from uuid import UUID

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import bytes_to_base64url, options_to_json_dict
from webauthn.helpers.cose import COSEAlgorithmIdentifier
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.parse_authentication_credential_json import (
    parse_authentication_credential_json,
)
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    AuthenticatorTransport,
    CredentialDeviceType,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from tradeapi.settings import WebAuthnConfig

__all__ = [
    "ALGORITHMS",
    "CHALLENGE_BYTES",
    "CHALLENGE_TTL",
    "Assertion",
    "CeremonyError",
    "NewKey",
    "PayloadError",
    "assertion_options",
    "canonical_payload",
    "credential_ref",
    "decode_credential_id",
    "encode_credential_id",
    "payload_hash",
    "raw_id_of",
    "registration_options",
    "verify_assertion",
    "verify_registration",
]

ALGORITHMS: Final = [COSEAlgorithmIdentifier.ECDSA_SHA_256, COSEAlgorithmIdentifier.EDDSA]
CHALLENGE_BYTES: Final = 32
CHALLENGE_TTL: Final = timedelta(seconds=120)
TIMEOUT_MS: Final = int(CHALLENGE_TTL.total_seconds() * 1000)
MAX_PAYLOAD_BYTES: Final = 4096
KNOWN_TRANSPORTS: Final = frozenset(t.value for t in AuthenticatorTransport)


class PayloadError(ValueError):
    """The action payload cannot be canonicalised (not an object, a float, too large)."""


class CeremonyError(Exception):
    """A registration or assertion to refuse. ``reason`` is a fixed code for the audit."""

    def __init__(self, reason: Literal["malformed", "assertion", "registration", "sign_count"]):
        super().__init__(reason)
        self.reason = reason


# Payload binding ---------------------------------------------------------------------------------


def _no_floats(value: object) -> None:
    if isinstance(value, float):
        raise PayloadError("payload values must not be floats (send amounts as strings)")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise PayloadError("payload keys must be strings")
            _no_floats(item)
    elif isinstance(value, list):
        for item in value:
            _no_floats(item)


def canonical_payload(payload: object) -> bytes:
    """The payload as canonical JSON: sorted keys, no spaces, UTF-8, no floats, at most 4 KiB."""
    if not isinstance(payload, dict):
        raise PayloadError("the payload must be a JSON object")
    _no_floats(payload)
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise PayloadError("the payload is too large")
    return encoded


def payload_hash(payload: object) -> bytes:
    """SHA-256 of the canonical payload; computed by the server, never taken from a client."""
    return hashlib.sha256(canonical_payload(payload)).digest()


# Credential identifiers ---------------------------------------------------------------------------


def encode_credential_id(credential_id: bytes) -> str:
    return bytes_to_base64url(credential_id)


def decode_credential_id(value: str) -> bytes | None:
    """A base64url credential ID from a URL or body, or None if it is not one."""
    from webauthn.helpers import base64url_to_bytes  # noqa: PLC0415 - one helper, one place

    try:
        raw = base64url_to_bytes(value)
    except (ValueError, TypeError):
        return None
    return raw if 16 <= len(raw) <= 1023 and encode_credential_id(raw) == value else None


def credential_ref(credential_id: bytes) -> str:
    """A short hash prefix for logs and audit rows: never the full credential ID."""
    return hashlib.sha256(credential_id).hexdigest()[:12]


def raw_id_of(credential: dict[str, Any]) -> bytes:
    """The credential ID an assertion claims, before it is verified (to find the stored key)."""
    try:
        return bytes(parse_authentication_credential_json(credential).raw_id)
    except (WebAuthnException, ValueError, TypeError, KeyError) as exc:
        raise CeremonyError("malformed") from exc


# Registration ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class NewKey:
    credential_id: bytes
    public_key: bytes
    sign_count: int
    aaguid: UUID | None
    transports: tuple[str, ...]
    backup_eligible: bool
    backup_state: bool


def registration_options(
    config: WebAuthnConfig,
    *,
    user_id: UUID,
    user_name: str,
    challenge: bytes,
    exclude: list[bytes],
) -> dict[str, Any]:
    options = generate_registration_options(
        rp_id=config.rp_id,
        rp_name=config.rp_name,
        user_id=user_id.bytes,
        user_name=user_name,
        challenge=challenge,
        timeout=TIMEOUT_MS,
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.DISCOURAGED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=c) for c in exclude],
        supported_pub_key_algs=ALGORITHMS,
    )
    return options_to_json_dict(options)


def _transports(credential: dict[str, Any]) -> tuple[str, ...]:
    response = credential.get("response")
    raw = response.get("transports") if isinstance(response, dict) else None
    if not isinstance(raw, list):
        return ()
    return tuple(sorted({t for t in raw if isinstance(t, str) and t in KNOWN_TRANSPORTS}))


def verify_registration(
    config: WebAuthnConfig, credential: dict[str, Any], challenge: bytes
) -> NewKey:
    try:
        verified = verify_registration_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=config.rp_id,
            expected_origin=list(config.origins),
            require_user_presence=True,
            require_user_verification=True,
            supported_pub_key_algs=ALGORITHMS,
        )
    except (WebAuthnException, ValueError, TypeError, KeyError) as exc:
        raise CeremonyError("registration") from exc
    aaguid = UUID(verified.aaguid) if verified.aaguid else None
    return NewKey(
        credential_id=bytes(verified.credential_id),
        public_key=bytes(verified.credential_public_key),
        sign_count=int(verified.sign_count),
        aaguid=None if aaguid is None or aaguid.int == 0 else aaguid,
        transports=_transports(credential),
        backup_eligible=verified.credential_device_type is CredentialDeviceType.MULTI_DEVICE,
        backup_state=bool(verified.credential_backed_up),
    )


# Assertion ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Assertion:
    credential_id: bytes
    new_sign_count: int
    backup_state: bool


def assertion_options(
    config: WebAuthnConfig, *, challenge: bytes, allow: list[bytes]
) -> dict[str, Any]:
    options = generate_authentication_options(
        rp_id=config.rp_id,
        challenge=challenge,
        timeout=TIMEOUT_MS,
        allow_credentials=[PublicKeyCredentialDescriptor(id=c) for c in allow],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    return options_to_json_dict(options)


def verify_assertion(
    config: WebAuthnConfig,
    credential: dict[str, Any],
    *,
    challenge: bytes,
    public_key: bytes,
    stored_sign_count: int,
) -> Assertion:
    """Verify origin, RP ID hash, challenge, UP and UV flags and the signature, then the counter."""
    try:
        verified = verify_authentication_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=config.rp_id,
            expected_origin=list(config.origins),
            credential_public_key=public_key,
            # 0 here: the library checks the counter before the signature, so the counter is
            # checked below, after the signature has been verified (same rule, stricter order).
            credential_current_sign_count=0,
            require_user_verification=True,
        )
    except (WebAuthnException, ValueError, TypeError, KeyError) as exc:
        raise CeremonyError("assertion") from exc
    if not verified.user_verified:  # belt and braces: required above
        raise CeremonyError("assertion")
    new = int(verified.new_sign_count)
    if (new > 0 or stored_sign_count > 0) and new <= stored_sign_count:
        raise CeremonyError("sign_count")
    return Assertion(bytes(verified.credential_id), new, bool(verified.credential_backed_up))
