"""S4-14 Part B (#72): adversarial tests for the merged S4-09 risk client and S4-10 order client.

Tests only, with fakes: no network, no testnet. Each test plays an attacker or a hostile network
against code that is already on ``main`` and checks that it fails closed:

- risk answers: forged (random signatures), replayed or reordered between two requests, and
  truncated at every length;
- a halt set between the approval and the send;
- a stake above the approved quantity (property over quantities);
- duplicate client order ids, and retries after timeouts that must look up before re-sending
  (property over failure schedules);
- a cancel never touches a protective stop (property over order types and list ids).

The partial-fill sequences run against the database functions in
``db/tests/test_adversarial_fills.py``.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from engine.execution.client import (
    CANCELLABLE_TYPES,
    NOT_IN_A_LIST,
    ExchangeError,
    OutcomeUnknownError,
    ProtectiveStopError,
)
from engine.strategy.risk_client import is_approved

from .test_execution import CID, LIMIT, FakeExchange, _deletes, _resting
from .test_execution import client as exchange_client
from .test_risk_http import (
    CLEAR,
    KEY,
    RESPONSE,
    Fake,
    approve_body,
    entry,
    signed_by,
)
from .test_risk_http import client as risk_client

APPROVED = Decimal("0.5")  # approve_body()'s quantity
FAST = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])


# Risk answers: forged, reordered, truncated -------------------------------------------------------


@FAST
@given(signature=st.text(alphabet="0123456789abcdef", min_size=64, max_size=64))
def test_a_forged_signature_never_verifies(signature: str) -> None:
    """A well-formed but guessed signature on a genuine approve body is never accepted."""
    fake = Fake(signer=lambda *_: {RESPONSE: signature})
    sized = risk_client(fake).size(entry())
    assert not is_approved(sized)
    assert sized.reason == "risk_answer_unverified"


def test_answers_delivered_to_the_other_request_are_refused() -> None:
    """Two requests in flight; the network swaps their genuine answers (reordering)."""
    genuine = Fake()
    risk = risk_client(genuine)
    assert is_approved(risk.size(entry(pair="BTC/USDT")))
    btc_answer = genuine.given[0]

    class Swapped(Fake):
        def __call__(
            self, url: str, body: bytes, headers: Mapping[str, str], timeout: float
        ) -> tuple[int, Mapping[str, str], bytes]:
            self.sent.append((url, body, headers, timeout))
            return btc_answer  # the answer to the earlier BTC request

    swapped = Swapped()
    other = risk_client(swapped)
    sized = other.size(entry(pair="ETH/USDT"))
    assert sized.reason == "risk_answer_unverified"
    assert other.approve(entry("0.1", pair="ETH/USDT")).reason == "approval_missing"


def test_a_truncated_answer_is_never_an_approval() -> None:
    """Every prefix of a genuine approve body: signed for the full body (truncated on the way)
    it does not verify; signed for the prefix itself (a broken service) it does not parse as a
    complete approval. Either way, no stake."""
    full = approve_body()
    for cut in range(len(full)):
        prefix = full[:cut]
        on_the_way = Fake(
            approvals=(200, prefix),
            signer=lambda path, sig, _raw: signed_by(KEY)(path, sig, full),
        )
        assert risk_client(on_the_way).size(entry()).reason == "risk_answer_unverified", cut
        signed_prefix = Fake(approvals=(200, prefix))
        assert not is_approved(risk_client(signed_prefix).size(entry())), cut


def test_a_truncated_halt_answer_is_halt_unknown() -> None:
    clear = CLEAR[1]
    for cut in range(len(clear)):
        fake = Fake(halt=(200, clear[:cut]))
        risk = risk_client(fake)
        assert is_approved(risk.size(entry()))
        assert risk.approve(entry("0.1")).reason == "halt_unknown", cut


# A halt between approval and send -----------------------------------------------------------------


@pytest.mark.parametrize(
    "halt",
    [
        (200, b'{"halted": true, "reasons": ["account_halt:L2"]}'),
        (200, b'{"halted": true, "reasons": ["platform_halt:L3"]}'),
        (503, b'{"halted": true, "reasons": ["halt_unknown"]}'),
    ],
)
def test_a_halt_set_after_the_approval_stops_the_send_and_spends_the_approval(
    halt: tuple[int, bytes],
) -> None:
    fake = Fake()
    risk = risk_client(fake)
    assert is_approved(risk.size(entry()))
    fake.answers["/v1/halt-check"] = halt  # the halt lands between approval and send
    assert not is_approved(risk.approve(entry("0.1")))
    fake.answers["/v1/halt-check"] = CLEAR  # cleared again: the old approval is still gone
    assert risk.approve(entry("0.1")).reason == "approval_missing"


# Stake above the approved quantity ----------------------------------------------------------------


@FAST
@given(
    quantity=st.decimals(min_value=Decimal("0"), max_value=Decimal("2"), places=8, allow_nan=False)
)
def test_only_an_amount_within_the_approved_quantity_is_confirmed(quantity: Decimal) -> None:
    """0 to 2 in steps of 1e-8 (a negative amount cannot even be built: EntryRequest refuses it)."""
    risk = risk_client(Fake())
    assert is_approved(risk.size(entry()))
    decided = risk.approve(entry(str(quantity)))
    assert is_approved(decided) is (Decimal(0) < quantity <= APPROVED), quantity
    if is_approved(decided):
        assert decided.quantity == quantity  # never more than asked, never above the approval


# Duplicate client order ids and retries -----------------------------------------------------------


@pytest.mark.parametrize("repeats", [2, 3, 5])
def test_the_same_client_order_id_places_exactly_one_order(repeats: int) -> None:
    exchange = FakeExchange()
    ids = {exchange_client(exchange).place(LIMIT).exchange_order_id for _ in range(repeats)}
    assert len(ids) == 1
    assert exchange.sends() == 1
    assert len(exchange.orders) == 1


FAILURES = st.sampled_from(["ok", "timeout", "timeout_after", "5xx", "429"])


def _sends_follow_lookups(requests: list[tuple[str, str]]) -> bool:
    """Every POST comes straight after a GET of the same order (lookup before send)."""
    return all(
        index > 0 and requests[index - 1] == ("GET", "/api/v3/order")
        for index, (method, _) in enumerate(requests)
        if method == "POST"
    )


@FAST
@given(script=st.lists(FAILURES, min_size=0, max_size=8))
def test_any_failure_schedule_looks_up_before_every_send_and_places_at_most_once(
    script: list[str],
) -> None:
    exchange = FakeExchange(script=list(script))
    try:
        placed = exchange_client(exchange).place(LIMIT)
    except OutcomeUnknownError:
        placed = None  # no definitive answer: left for reconcile, never re-sent blindly
    assert _sends_follow_lookups(exchange.requests), exchange.requests
    assert len(exchange.orders) <= 1  # never two orders for one client id
    if placed is not None:
        assert placed.client_order_id == CID


# A cancel never touches a protective stop ---------------------------------------------------------


@FAST
@given(
    order_type=st.one_of(
        st.sampled_from(
            [
                "LIMIT",
                "MARKET",
                "LIMIT_MAKER",
                "STOP_LOSS",
                "STOP_LOSS_LIMIT",
                "TAKE_PROFIT",
                "TAKE_PROFIT_LIMIT",
                "stop_loss",
                "",
                "LIMIT ",
            ]
        ),
        st.text(min_size=0, max_size=12),
    ),
    list_id=st.one_of(st.just(NOT_IN_A_LIST), st.integers(min_value=-5, max_value=10)),
)
def test_a_delete_is_sent_only_for_a_plain_entry_order(order_type: str, list_id: int) -> None:
    exchange = FakeExchange()
    _resting(exchange, type=order_type, orderListId=list_id)
    plain = order_type in CANCELLABLE_TYPES and list_id == NOT_IN_A_LIST
    try:
        exchange_client(exchange).cancel("BTC/USDT", CID)
    except ProtectiveStopError:
        assert not plain
    except (ExchangeError, OutcomeUnknownError) as error:
        # #272 L-1: only the exceptions the client documents for cancel; anything else (a
        # TypeError, a KeyError from a parsing bug) propagates and fails this test.
        assert _deletes(exchange) == 0, error
        return
    assert _deletes(exchange) == (1 if plain else 0), (order_type, list_id)
