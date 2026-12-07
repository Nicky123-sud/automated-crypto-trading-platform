"""A software FIDO2 authenticator for tests (S2-05, decision A39 item 5).

It holds a real ES256 or Ed25519 private key and produces genuine ``none`` attestations and
signed assertions. Every field a server must check can be chosen per call (origin, RP ID, flags,
counter, challenge, signing key), so tests exercise the real verification and never switch a check
off. The private key stays in this object, as it would stay in a hardware key.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import struct
from dataclasses import dataclass, field
from typing import Any, Literal

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

UP, UV, BE, BS, AT = 0x01, 0x04, 0x08, 0x10, 0x40
Algorithm = Literal["ES256", "EdDSA"]


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@dataclass
class SoftAuthenticator:
    rp_id: str
    origin: str
    algorithm: Algorithm = "ES256"
    counter: int = 0
    backup_eligible: bool = False
    credential_id: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    aaguid: bytes = field(default_factory=lambda: secrets.token_bytes(16))
    _key: Any = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._key = (
            ec.generate_private_key(ec.SECP256R1())
            if self.algorithm == "ES256"
            else ed25519.Ed25519PrivateKey.generate()
        )

    # Keys and encodings --------------------------------------------------------------------------

    def cose_public_key(self) -> bytes:
        if self.algorithm == "ES256":
            numbers = self._key.public_key().public_numbers()
            return cbor2.dumps(
                {
                    1: 2,
                    3: -7,
                    -1: 1,
                    -2: numbers.x.to_bytes(32, "big"),
                    -3: numbers.y.to_bytes(32, "big"),
                }
            )
        raw = self._key.public_key().public_bytes_raw()
        return cbor2.dumps({1: 1, 3: -8, -1: 6, -2: raw})

    def _sign(self, data: bytes, key: Any = None) -> bytes:
        signer = key or self._key
        if isinstance(signer, ec.EllipticCurvePrivateKey):
            return signer.sign(data, ec.ECDSA(hashes.SHA256()))
        return bytes(signer.sign(data))

    @staticmethod
    def _client_data(kind: str, challenge: bytes, origin: str) -> bytes:
        return json.dumps(
            {"type": kind, "challenge": b64url(challenge), "origin": origin, "crossOrigin": False}
        ).encode()

    def _flags(self, *, user_verified: bool, user_present: bool, extra: int = 0) -> int:
        flags = (UP if user_present else 0) | (UV if user_verified else 0) | extra
        if self.backup_eligible:
            flags |= BE
        return flags

    # Ceremonies ----------------------------------------------------------------------------------

    def register(  # noqa: PLR0913 - one keyword per field a server must check
        self,
        challenge: bytes,
        *,
        origin: str | None = None,
        rp_id: str | None = None,
        user_verified: bool = True,
        user_present: bool = True,
        kind: str = "webauthn.create",
    ) -> dict[str, Any]:
        """A ``navigator.credentials.create()`` result with ``none`` attestation."""
        rp_hash = hashlib.sha256((rp_id or self.rp_id).encode()).digest()
        flags = self._flags(user_verified=user_verified, user_present=user_present, extra=AT)
        attested = (
            self.aaguid
            + struct.pack(">H", len(self.credential_id))
            + self.credential_id
            + self.cose_public_key()
        )
        auth_data = rp_hash + bytes([flags]) + struct.pack(">I", self.counter) + attested
        attestation = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        client_data = self._client_data(kind, challenge, origin or self.origin)
        return {
            "id": b64url(self.credential_id),
            "rawId": b64url(self.credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64url(client_data),
                "attestationObject": b64url(attestation),
                "transports": ["usb", "nfc"],
            },
            "clientExtensionResults": {},
            "authenticatorAttachment": "cross-platform",
        }

    def assert_(  # noqa: PLR0913 - one keyword per field a server must check
        self,
        challenge: bytes,
        *,
        origin: str | None = None,
        rp_id: str | None = None,
        user_verified: bool = True,
        user_present: bool = True,
        counter: int | None = None,
        signing_key: Any = None,
        tamper_signature: bool = False,
        kind: str = "webauthn.get",
        credential_id: bytes | None = None,
    ) -> dict[str, Any]:
        """A ``navigator.credentials.get()`` result; the counter goes up by one unless given."""
        if counter is None:
            self.counter += 1
            counter = self.counter
        rp_hash = hashlib.sha256((rp_id or self.rp_id).encode()).digest()
        flags = self._flags(user_verified=user_verified, user_present=user_present)
        auth_data = rp_hash + bytes([flags]) + struct.pack(">I", counter)
        client_data = self._client_data(kind, challenge, origin or self.origin)
        signature = self._sign(auth_data + hashlib.sha256(client_data).digest(), signing_key)
        if tamper_signature:
            signature = signature[:-1] + bytes([signature[-1] ^ 0x01])
        cid = credential_id or self.credential_id
        return {
            "id": b64url(cid),
            "rawId": b64url(cid),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64url(client_data),
                "authenticatorData": b64url(auth_data),
                "signature": b64url(signature),
                "userHandle": None,
            },
            "clientExtensionResults": {},
            "authenticatorAttachment": "cross-platform",
        }


def other_key(algorithm: Algorithm = "ES256") -> Any:
    """A private key that is not registered anywhere (for wrong-signature tests)."""
    return (
        ec.generate_private_key(ec.SECP256R1())
        if algorithm == "ES256"
        else ed25519.Ed25519PrivateKey.generate()
    )
