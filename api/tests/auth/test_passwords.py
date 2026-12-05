"""Argon2id hashing and enumeration-safe verification (S2-03)."""

from __future__ import annotations

from typing import Literal

from argon2 import PasswordHasher, Type

from tradeapi.auth.passwords import ARGON2_PROFILE, Passwords

FAST = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


def test_the_production_profile_is_rfc_9106_low_memory_argon2id() -> None:
    assert ARGON2_PROFILE.type is Type.ID
    assert (ARGON2_PROFILE.memory_cost, ARGON2_PROFILE.time_cost) == (65536, 3)
    assert ARGON2_PROFILE.parallelism == 4
    # Above the OWASP Argon2id minimum (19 MiB, 2 passes, 1 lane).
    assert ARGON2_PROFILE.memory_cost >= 19 * 1024
    assert ARGON2_PROFILE.time_cost >= 2


def test_default_hasher_uses_the_production_profile() -> None:
    stored = Passwords().hash("correct horse battery staple")
    assert stored.startswith("$argon2id$v=19$m=65536,t=3,p=4$")


def test_verify() -> None:
    passwords = Passwords(FAST)
    stored = passwords.hash("correct horse battery staple")
    assert passwords.verify(stored, "correct horse battery staple") is True
    assert passwords.verify(stored, "Correct horse battery staple") is False
    assert passwords.verify("not-an-argon2-hash", "anything") is False


class CountingHasher(PasswordHasher):
    def __init__(self) -> None:
        super().__init__(time_cost=1, memory_cost=8, parallelism=1)
        self.verifications = 0

    def verify(self, hash: str | bytes, password: str | bytes) -> Literal[True]:
        self.verifications += 1
        return super().verify(hash, password)


def test_an_unknown_user_costs_one_verification_and_never_succeeds() -> None:
    hasher = CountingHasher()
    passwords = Passwords(hasher)
    assert passwords.verify(None, "anything") is False
    assert hasher.verifications == 1
    # Even the dummy hash's own password (unknowable to a caller) is refused for a missing user.
    assert passwords.verify(None, "") is False
