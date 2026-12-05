"""TOTP: RFC 6238 known answers, the +/-1 step window and replay refusal (S2-03)."""

from __future__ import annotations

import base64
from urllib.parse import parse_qs, urlparse

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tradeapi.auth.totp import INTERVAL, code_at, matching_step, new_secret, provisioning_uri

# RFC 6238 appendix B: the SHA-1 seed is the ASCII string "12345678901234567890".
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()


@pytest.mark.parametrize(
    ("unix_time", "eight_digits"),
    [
        (59, "94287082"),
        (1111111109, "07081804"),
        (1111111111, "14050471"),
        (1234567890, "89005924"),
        (2000000000, "69279037"),
        (20000000000, "65353130"),
    ],
)
def test_rfc_6238_known_answers(unix_time: int, eight_digits: str) -> None:
    code = eight_digits[-6:]  # 6-digit codes are the low digits of the same value
    assert code_at(RFC_SECRET, unix_time // INTERVAL) == code
    assert matching_step(RFC_SECRET, code, unix_time, None) == unix_time // INTERVAL


NOW = 1_800_000_015.0
# Unicode digits that a \d pattern would accept; the code must be ASCII.
FULLWIDTH_DIGITS = "".join(chr(0xFF11 + i) for i in range(6))
STEP = int(NOW) // INTERVAL


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_codes_within_one_step_are_accepted(offset: int) -> None:
    secret = new_secret()
    assert matching_step(secret, code_at(secret, STEP + offset), NOW, None) == STEP + offset


@pytest.mark.parametrize("offset", [-3, -2, 2, 3])
def test_codes_outside_the_window_are_refused(offset: int) -> None:
    secret = new_secret()
    code = code_at(secret, STEP + offset)
    window = {code_at(secret, STEP + d) for d in (-1, 0, 1)}
    if code not in window:  # a 1-in-a-million collision would make this test meaningless
        assert matching_step(secret, code, NOW, None) is None


def test_a_used_step_or_an_earlier_one_is_refused() -> None:
    secret = new_secret()
    assert matching_step(secret, code_at(secret, STEP), NOW, last_used_step=STEP) is None
    assert matching_step(secret, code_at(secret, STEP - 1), NOW, last_used_step=STEP) is None
    assert matching_step(secret, code_at(secret, STEP + 1), NOW, last_used_step=STEP) == STEP + 1


@pytest.mark.parametrize("code", ["", "12345", "1234567", "12345a", " 123456", FULLWIDTH_DIGITS])
def test_malformed_codes_are_refused(code: str) -> None:
    assert matching_step(new_secret(), code, NOW, None) is None


# A correctness property, not a timing one: the default 200 ms per-example deadline tripped on a
# heavily loaded machine (S2-03). Every assertion still runs.
@settings(deadline=None)
@given(st.text(max_size=8))
def test_arbitrary_input_never_raises(code: str) -> None:
    result = matching_step(RFC_SECRET, code, NOW, None)
    assert result is None or code == code_at(RFC_SECRET, result)


def test_secrets_are_random_160_bit_base32() -> None:
    secrets_ = {new_secret() for _ in range(20)}
    assert len(secrets_) == 20
    assert all(len(base64.b32decode(s)) == 20 for s in secrets_)


def test_provisioning_uri() -> None:
    uri = urlparse(provisioning_uri(RFC_SECRET, "owner@example.invalid"))
    assert (uri.scheme, uri.netloc) == ("otpauth", "totp")
    query = parse_qs(uri.query)
    assert query["secret"] == [RFC_SECRET]
    assert query["issuer"] == ["Trading platform"]
    assert "owner%40example.invalid" in uri.path or "owner@example.invalid" in uri.path
