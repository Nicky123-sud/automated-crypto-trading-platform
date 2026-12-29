"""TD-69 (#449): our order rules against the ones Binance publishes. Every value is made up."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from riskengine.exchange_rules import CHANGED, NAMES, UNKNOWN, Published, differences, refusal
from test_pre_trade import decide, ready

from tradecore.money import SymbolRules

D = Decimal
NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
OURS = SymbolRules("BTC/USDT", D("0.01"), D("0.00001"), D("0.0001"), D(5))
SAME = Published(NOW, D("0.01000000"), D("0.00001000"), D("0.00010000"), D("5.00000000"))


def test_equal_values_are_equal_however_they_are_written() -> None:
    assert differences(OURS, SAME) == ()
    assert refusal(OURS, SAME, NOW) is None


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("value", [None, D(7), D("0.000001")])
def test_one_changed_or_missing_value_refuses(name: str, value: Decimal | None) -> None:
    """Looser or stricter makes no difference: nobody decided to use it."""
    theirs = replace(SAME, **{name: value})  # type: ignore[arg-type]
    assert differences(OURS, theirs) == (name,)
    assert refusal(OURS, theirs, NOW) == CHANGED


@pytest.mark.parametrize(("age", "allowed"), [(-6, False), (-5, True), (30, True), (31, False)])
def test_only_a_fresh_answer_counts(age: int, allowed: bool) -> None:
    at = NOW - timedelta(seconds=age)
    assert refusal(OURS, replace(SAME, seen_at=at), NOW) == (None if allowed else UNKNOWN)
    changed = replace(SAME, seen_at=at, tick_size=D(1))
    assert refusal(OURS, changed, NOW) == (CHANGED if allowed else UNKNOWN)


def test_never_read_refuses() -> None:
    assert refusal(OURS, None, NOW) == UNKNOWN


@pytest.mark.parametrize("why", [CHANGED, UNKNOWN])
def test_the_pipeline_refuses_a_request_that_is_otherwise_sound(why: str) -> None:
    sound, found = decide(ready()), decide(ready(rules_refusal=why))
    assert sound.decision == "approve"
    assert (found.decision, found.reasons, found.quantity) == ("refuse", (why,), None)
