"""S4-14 Part C (#72): adversarial tests for the bot's halt check (TD-36, #267).

Tests only, with fakes: no network, no testnet. The attacker here is stronger than a replay on the
wire: every answer carries a **valid** signature for the request it is given to, so only the
echoed request id stands between an old "not halted" and an entry.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from engine.strategy.risk_client import is_approved

from .test_risk_http import CLEAR, Fake, entry
from .test_risk_http import client as risk_client

FAST = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
HALT_CHECK = "/v1/halt-check"


@FAST
@given(checks=st.integers(1, 6), data=st.data())
def test_no_earlier_not_halted_answer_is_accepted_by_a_later_check(
    checks: int, data: st.DataObject
) -> None:
    """GOAL: keep trading through a halt by serving any earlier "not halted" answer again."""
    fake = Fake()
    risk = risk_client(fake)
    for _ in range(checks):
        assert risk.halt_reason() is None  # the control: genuine answers are accepted
    captured = [raw for _, _, raw in fake.given]
    fake.echo = False
    fake.answers[HALT_CHECK] = (200, data.draw(st.sampled_from(captured)))
    assert risk.halt_reason() == "halt_unknown"


def test_a_replayed_clear_between_approval_and_send_places_nothing() -> None:
    """GOAL: hide a halt raised after the approval behind an answer from before it. The approval
    is spent as well: a genuine "not halted" afterwards does not bring it back."""
    fake = Fake()
    risk = risk_client(fake)
    assert risk.halt_reason() is None
    old = fake.given[-1][2]
    assert is_approved(risk.size(entry()))
    fake.echo = False
    fake.answers[HALT_CHECK] = (200, old)
    assert risk.approve(entry("0.1")).reason == "halt_unknown"
    fake.echo = True
    fake.answers[HALT_CHECK] = CLEAR
    assert risk.approve(entry("0.1")).reason == "approval_missing"


@pytest.mark.parametrize(
    "mangle",
    [
        str.upper,
        lambda i: i.replace("-", ""),
        lambda i: i + " ",
        lambda i: [i],
        lambda i: {"id": i},
        lambda i: i[:-1],
    ],
)
def test_an_echo_that_is_only_similar_is_refused(mangle: Any) -> None:
    """GOAL: pass the echo check with something that is nearly this check's id."""

    class Similar(Fake):
        def __call__(self, url: str, body: bytes, headers: Any, timeout: float) -> Any:
            echo = mangle(json.loads(body)["request_id"])
            answer = {"halted": False, "reasons": [], "request_id": echo}
            self.answers[HALT_CHECK] = (200, json.dumps(answer).encode())
            return super().__call__(url, body, headers, timeout)

    assert risk_client(Similar()).halt_reason() == "halt_unknown"
