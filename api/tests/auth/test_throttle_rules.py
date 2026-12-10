"""The TD-03 throttle rules as a pure function (no database): pair, address and email delays.

Replaces the S2-03 lockout rule tests: nothing here locks an account (owner decision, 8 Dec 2026).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from tradeapi.auth.throttle import (
    ADDRESS,
    EMAIL,
    PAIR,
    Attempt,
    decide,
    retry_after,
)

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
VICTIM = "e" * 64
ME = "a" * 64  # the victim's own address
DEVICE = "d" * 64


def ago(seconds: float) -> datetime:
    return NOW - timedelta(seconds=seconds)


def fail(seconds: float, email: str = VICTIM, ip: str = ME, device: str | None = None) -> Attempt:
    return Attempt(ago(seconds), False, email, ip, device)


def ok(seconds: float, email: str = VICTIM, ip: str = ME, device: str | None = None) -> Attempt:
    return Attempt(ago(seconds), True, email, ip, device)


def verdict(
    attempts: list[Attempt], ip: str = ME, device: str | None = None
) -> tuple[str, int] | None:
    d = decide(attempts, email_hash=VICTIM, ip_hash=ip, device_hash=device, now=NOW)
    return None if d is None else (d.scope, d.retry_after)


# Pair --------------------------------------------------------------------------------------------


def test_four_pair_failures_do_not_delay() -> None:
    assert verdict([fail(s) for s in (40, 30, 20, 10)]) is None


def test_the_fifth_pair_failure_starts_a_sixty_second_delay() -> None:
    assert verdict([fail(s) for s in (50, 40, 30, 20, 10)]) == ("pair", 50)


def test_the_pair_delay_doubles_and_caps_at_one_hour() -> None:
    expected = [60, 120, 240, 480, 960, 1920, 3600, 3600, 3600]
    for extra, delay in enumerate(expected):
        failures = [NOW - timedelta(seconds=1) * (5 + extra - i) for i in range(5 + extra)]
        assert retry_after(failures, PAIR, NOW) == delay - 1, extra


def test_failures_spread_over_more_than_fifteen_minutes_do_not_delay() -> None:
    assert verdict([fail(s) for s in (4 * 240, 3 * 240, 2 * 240, 240, 1)]) is None


def test_a_pair_success_clears_its_count() -> None:
    attempts = [fail(s) for s in (60, 50, 40, 30)] + [ok(25)] + [fail(10)]
    assert verdict(attempts) is None


def test_another_address_is_not_affected_by_a_throttled_pair() -> None:
    attacker = "b" * 64
    attempts = [fail(s, ip=attacker) for s in (50, 40, 30, 20, 10)]
    assert verdict(attempts, ip=attacker) == ("pair", 50)
    assert verdict(attempts, ip=ME) is None


# Address -----------------------------------------------------------------------------------------


def test_one_address_guessing_many_emails_is_delayed() -> None:
    attacker = "b" * 64
    attempts = [fail(60 - i, email=f"{i:064x}", ip=attacker) for i in range(19)]
    assert verdict(attempts, ip=attacker) is None
    attempts.append(fail(1, email=f"{99:064x}", ip=attacker))
    assert verdict(attempts, ip=attacker) == ("address", ADDRESS.base.seconds - 1)


# Email (distributed guessing) --------------------------------------------------------------------


def test_a_thousand_failures_from_many_addresses_delay_the_victim_at_most_sixty_seconds() -> None:
    attempts = [fail(0.5 + i * 0.5, ip=f"{i:064x}") for i in range(1000)]
    scope, wait = verdict(attempts) or ("", 0)
    assert scope == "email"
    assert wait <= int(EMAIL.cap.total_seconds())


def test_a_device_cookie_holder_is_not_delayed_by_other_peoples_failures() -> None:
    attempts = [fail(0.5 + i * 0.5, ip=f"{i:064x}") for i in range(1000)]
    attempts += [fail(s, ip=ME) for s in (50, 40, 30, 20, 10)]  # even from the same address
    assert verdict(attempts, device=DEVICE) is None


def test_a_device_holder_is_still_throttled_by_its_own_failures() -> None:
    attempts = [fail(s, device=DEVICE) for s in (50, 40, 30, 20, 10)]
    assert verdict(attempts, device=DEVICE) == ("pair", 50)
    assert verdict(attempts, device=None) is None  # and they do not count against the address


def test_the_email_delay_starts_at_ten_failures_and_caps_at_sixty_seconds() -> None:
    nine = [fail(10 + i, ip=f"{i:064x}") for i in range(9)]
    assert verdict(nine) is None
    ten = [fail(1, ip=f"{99:064x}"), *nine]
    assert verdict(ten) == ("email", 1)
    many = [fail(1 + i * 0.01, ip=f"{i:064x}") for i in range(40)]
    assert verdict(many) == ("email", 59)


def test_failures_older_than_a_day_are_forgotten() -> None:
    assert verdict([fail(25 * 3600 + s) for s in (50, 40, 30, 20, 10)]) is None


# Properties --------------------------------------------------------------------------------------


@given(
    gaps=st.lists(st.integers(min_value=0, max_value=3600), min_size=0, max_size=60),
    outcomes=st.lists(st.booleans(), min_size=60, max_size=60),
    ips=st.lists(st.integers(min_value=0, max_value=3), min_size=60, max_size=60),
    device=st.booleans(),
)
def test_properties(gaps: list[int], outcomes: list[bool], ips: list[int], device: bool) -> None:
    attempts: list[Attempt] = []
    t = 0
    for i, gap in enumerate(gaps):
        t += gap
        attempts.append(Attempt(ago(t), outcomes[i], VICTIM, f"{ips[i]:064x}", None))
    d = decide(
        attempts,
        email_hash=VICTIM,
        ip_hash=f"{0:064x}",
        device_hash=DEVICE if device else None,
        now=NOW,
    )
    if d is None:
        return
    assert 1 <= d.retry_after <= 3600  # never longer than the pair and address cap
    if d.scope == "email":
        assert d.retry_after <= 60
    if device:
        assert False, "anonymous failures never delay a device holder"  # noqa: B011
