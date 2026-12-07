"""The lockout rule as a pure function over the attempt log (S2-03)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tradeapi.auth.lockout import (
    FIRST_LOCKOUT,
    MAX_FAILURES,
    MAX_LOCKOUT,
    Attempt,
    locked_until,
    lockout_length,
)

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
SECOND = timedelta(seconds=1)


def failures(n: int, start: datetime = T0, gap: timedelta = SECOND) -> list[Attempt]:
    return [(start + i * gap, False) for i in range(n)]


def test_four_failures_do_not_lock() -> None:
    attempts = failures(MAX_FAILURES - 1)
    assert locked_until(attempts, attempts[-1][0] + SECOND) is None


def test_the_fifth_failure_locks_for_fifteen_minutes() -> None:
    attempts = failures(MAX_FAILURES)
    last = attempts[-1][0]
    assert locked_until(attempts, last + SECOND) == last + FIRST_LOCKOUT
    assert locked_until(attempts, last + FIRST_LOCKOUT - SECOND) == last + FIRST_LOCKOUT
    assert locked_until(attempts, last + FIRST_LOCKOUT) is None


def test_failures_spread_over_more_than_fifteen_minutes_do_not_lock() -> None:
    attempts = failures(10, gap=timedelta(minutes=4))  # never 5 within any 15-minute window
    assert locked_until(attempts, attempts[-1][0] + SECOND) is None


def test_a_success_clears_the_failure_count() -> None:
    attempts = [*failures(4), (T0 + 5 * SECOND, True), *failures(4, start=T0 + 6 * SECOND)]
    assert locked_until(attempts, T0 + 20 * SECOND) is None


@pytest.mark.parametrize(
    ("lockouts", "minutes"), [(1, 15), (2, 30), (3, 60), (4, 120), (5, 240), (6, 240), (9, 240)]
)
def test_each_further_lockout_doubles_up_to_four_hours(lockouts: int, minutes: int) -> None:
    assert lockout_length(lockouts) == timedelta(minutes=minutes)


def test_repeated_lockouts_within_a_day_escalate() -> None:
    first = failures(MAX_FAILURES)
    second_start = first[-1][0] + FIRST_LOCKOUT + SECOND
    second = failures(MAX_FAILURES, start=second_start)
    last = second[-1][0]
    assert locked_until(first + second, last + SECOND) == last + 2 * FIRST_LOCKOUT


def test_attempts_made_while_locked_are_ignored() -> None:
    first = failures(MAX_FAILURES)
    during = failures(MAX_FAILURES, start=first[-1][0] + timedelta(minutes=1))
    last = first[-1][0]
    # The attempts during the lockout neither extend it nor count as a second lockout.
    assert locked_until(first + during, last + timedelta(minutes=2)) == last + FIRST_LOCKOUT


def test_attempts_older_than_a_day_are_forgotten() -> None:
    old = failures(MAX_FAILURES)
    later = old[-1][0] + timedelta(hours=25)
    assert locked_until(old, later) is None
    recent = failures(MAX_FAILURES, start=later)
    # The old lockout no longer counts towards doubling.
    end = recent[-1][0]
    assert locked_until(old + recent, end + SECOND) == end + FIRST_LOCKOUT


@given(
    gaps=st.lists(st.integers(min_value=0, max_value=3600), min_size=0, max_size=40),
    outcomes=st.lists(st.booleans(), min_size=40, max_size=40),
    probe=st.integers(min_value=0, max_value=200_000),
)
def test_properties(gaps: list[int], outcomes: list[bool], probe: int) -> None:
    attempts: list[Attempt] = []
    at = T0
    for gap, success in zip(gaps, outcomes, strict=False):
        at += timedelta(seconds=gap)
        attempts.append((at, success))
    now = T0 + timedelta(seconds=probe)
    until = locked_until(attempts, now)
    if until is not None:
        assert until > now
        assert until - now <= MAX_LOCKOUT
    if sum(1 for _, ok in attempts if not ok) < MAX_FAILURES:
        assert until is None
