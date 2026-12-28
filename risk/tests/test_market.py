"""S4-28 step 2 (#426, ADR-019): the order book, without a database."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from riskengine.market import Book

D = Decimal
BIDS = [["99", "1"], ["98", "2"], ["90", "100"]]
ASKS = [["101", "3"], ["102", "1"], ["110", "100"]]


def test_spread_and_depth_by_hand() -> None:
    book = Book.parse(BIDS, ASKS)
    assert book.middle == 100
    assert book.spread_fraction == D("0.02")
    # Within 2% of 100: bids 99 + 196 = 295, asks 303 + 102 = 405. The thinner side counts.
    assert book.depth(D("0.02")) == 295
    assert book.depth(D("0.01")) == 99
    assert book.depth(D("0.009")) == 0


def test_a_book_that_ends_inside_the_band_counts_only_what_was_seen() -> None:
    assert Book.parse(BIDS[:1], ASKS).depth(D("0.5")) == 99


@pytest.mark.parametrize(
    ("bids", "asks"),
    [
        (None, None),
        (None, ASKS),
        ([], ASKS),
        (BIDS, []),
        ({"99": "1"}, ASKS),
        ([["99"]], ASKS),
        ([["99", "1", "0"]], ASKS),
        (["99"], ASKS),
        ([[99, "1"]], ASKS),  # a JSON number would have been a float
        ([["99", 1.5]], ASKS),
        ([["x", "1"]], ASKS),
        ([["NaN", "1"]], ASKS),
        ([["Infinity", "1"]], ASKS),
        ([["0", "1"]], ASKS),
        ([["-99", "1"]], ASKS),
        ([["99", "0"]], ASKS),
        ([["98", "1"], ["99", "1"]], ASKS),  # out of order
        ([["99", "1"], ["99", "1"]], ASKS),  # twice
        (BIDS, [["102", "1"], ["101", "1"]]),
        ([["101", "1"]], ASKS),  # locked
        ([["105", "1"]], ASKS),  # crossed
    ],
)
def test_a_book_that_is_not_as_it_must_be_is_refused(bids: Any, asks: Any) -> None:
    with pytest.raises(ValueError):
        Book.parse(bids, asks)
