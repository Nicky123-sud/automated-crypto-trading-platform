"""Tokens, keyed hashes and AES-GCM sealing of TOTP secrets (S2-03)."""

from __future__ import annotations

import dataclasses
import re
import secrets
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tradeapi.auth.crypto import (
    KEY_VERSION,
    DecryptionError,
    email_hash,
    ip_hash,
    keyed_hash,
    new_token,
    normalise_email,
    open_totp_secret,
    seal_totp_secret,
    token_hash,
)

KEK = secrets.token_bytes(32)
HEX64 = re.compile(r"[0-9a-f]{64}")
BASE32 = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", min_size=16, max_size=64)


@given(secret=BASE32, user=st.uuids())
def test_seal_and_open_round_trip(secret: str, user: uuid.UUID) -> None:
    sealed = seal_totp_secret(KEK, user, secret)
    assert sealed.key_version == KEY_VERSION
    assert secret.encode() not in sealed.ciphertext
    assert open_totp_secret(KEK, user, sealed) == secret


def test_a_ciphertext_moved_to_another_user_fails() -> None:
    sealed = seal_totp_secret(KEK, uuid.uuid4(), "JBSWY3DPEHPK3PXP")
    with pytest.raises(DecryptionError):
        open_totp_secret(KEK, uuid.uuid4(), sealed)


def test_a_wrong_or_rotated_key_fails_closed() -> None:
    user = uuid.uuid4()
    sealed = seal_totp_secret(KEK, user, "JBSWY3DPEHPK3PXP")
    with pytest.raises(DecryptionError):
        open_totp_secret(secrets.token_bytes(32), user, sealed)


@pytest.mark.parametrize(
    "change",
    [
        {"ciphertext": b"\x00" * 36},
        {"nonce": b"\x00" * 12},
        {"nonce": b"\x00" * 8},
        {"key_version": 2},
    ],
)
def test_tampering_fails_closed(change: dict[str, object]) -> None:
    user = uuid.uuid4()
    sealed = seal_totp_secret(KEK, user, "JBSWY3DPEHPK3PXP")
    with pytest.raises(DecryptionError) as raised:
        open_totp_secret(KEK, user, dataclasses.replace(sealed, **change))  # type: ignore[arg-type]
    assert str(raised.value) == ""  # carries nothing about the key or the ciphertext


def test_every_seal_uses_a_fresh_nonce() -> None:
    user = uuid.uuid4()
    nonces = {seal_totp_secret(KEK, user, "JBSWY3DPEHPK3PXP").nonce for _ in range(50)}
    assert len(nonces) == 50


def test_tokens_are_random_and_only_their_hash_is_stored() -> None:
    tokens = {new_token() for _ in range(50)}
    assert len(tokens) == 50
    token = tokens.pop()
    assert len(token) >= 43  # 32 bytes, URL-safe base64
    assert HEX64.fullmatch(token_hash(token))
    assert token not in token_hash(token)


def test_keyed_hashes_are_domain_separated_and_keyed() -> None:
    key = secrets.token_bytes(32)
    assert keyed_hash(key, "email", "x") != keyed_hash(key, "ip", "x")
    assert email_hash(key, "a@example.invalid") != email_hash(b"k" * 32, "a@example.invalid")
    assert ip_hash(key, "127.0.0.1") == ip_hash(key, "127.0.0.1")
    assert HEX64.fullmatch(email_hash(key, "a@example.invalid"))


@given(local=st.from_regex(r"[A-Za-z0-9]{1,20}", fullmatch=True))
def test_email_hash_ignores_case_and_surrounding_space(local: str) -> None:
    key = b"k" * 32
    email = f"{local}@Example.Invalid"
    assert email_hash(key, f"  {email} ") == email_hash(key, email.lower())
    assert normalise_email(f" {email}") == email.lower()
