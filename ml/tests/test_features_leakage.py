"""S5-02 (#75): no feature knows anything from after its moment.

Every test here runs over ``ml.features.FEATURES``, the list ``build`` itself uses.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from backtest.candles import TIMEFRAMES
from made_up import MINUTE, START, book, minutes
from ml.features import FEATURES, Feature, Scaler, Vector, build
from ml.market import Books, Candles, View

HISTORY = 90 * 60  # minutes; the longest window is 80 hours
CLOSES = START + HISTORY * MINUTE
MOMENTS = [
    pytest.param(CLOSES, id="an hour just closed"),
    pytest.param(CLOSES - 25 * MINUTE, id="five minutes just closed, the hour is open"),
    pytest.param(CLOSES - 23 * MINUTE, id="both are open"),
    pytest.param(CLOSES - timedelta(seconds=90), id="the minute is open too"),
    pytest.param(CLOSES - timedelta(microseconds=1), id="a moment before the hour closes"),
]
BEFORE = minutes(HISTORY)
# After the history: prices a hundred times higher, and a second book a moment later.
AFTER = minutes(3 * 60, start=CLOSES, scale=100, seed=9_999)


def known(as_of: datetime) -> tuple[Candles, Books]:
    """Only what existed at ``as_of``."""
    return (
        Candles.of(c for c in BEFORE if c.open_time + MINUTE <= as_of),
        Books.of([book(as_of - timedelta(seconds=40), 1), book(as_of - timedelta(seconds=2), 2)]),
    )


def with_future(as_of: datetime) -> tuple[Candles, Books]:
    """The same, and everything that came later: the unclosed candle with other values included."""
    candles, books = known(as_of)
    seen = set(candles.by_time)
    open_time = max(seen) + MINUTE
    later = [c for c in minutes(400, start=open_time, scale=100, seed=5_000)]
    return (
        Candles.of(
            [
                *candles.by_time.values(),
                *later,
                *(c for c in AFTER if c.open_time > later[-1].open_time),
            ]
        ),
        Books.of(
            [
                *books.books,
                book(as_of + timedelta(microseconds=1), 3, scale=100),
                book(as_of + timedelta(seconds=5), 4, scale=100),
            ]
        ),
    )


def looks_ahead(feature: Feature, as_of: datetime) -> bool:
    before = build(*known(as_of), as_of, [feature])
    after = build(*with_future(as_of), as_of, [feature])
    assert before.values[feature.name] is not None, "a missing value would prove nothing"
    return before != after


@pytest.mark.parametrize("as_of", MOMENTS)
@pytest.mark.parametrize("feature", FEATURES, ids=lambda f: f.name)
def test_later_data_never_changes_a_feature(feature: Feature, as_of: datetime) -> None:
    assert not looks_ahead(feature, as_of)


def _newest_price(view: View) -> Decimal:
    return view._candles.by_time[max(view._candles.by_time)].close


def _hour_under_way(view: View) -> Decimal | None:
    """The usual mistake: the hour that is still being built, taken as if it had closed."""
    opened = view.as_of.replace(minute=0, second=0, microsecond=0)
    candle = view._candle("1h", opened) or view._candle("1h", opened - timedelta(hours=1))
    return None if candle is None else candle.close


@pytest.mark.parametrize("cheat", [_newest_price, _hour_under_way])
def test_the_check_catches_a_feature_that_looks_ahead(cheat: object) -> None:
    feature = Feature("cheat", {}, cheat)  # type: ignore[arg-type]
    assert looks_ahead(feature, CLOSES - 25 * MINUTE)


@pytest.mark.parametrize("as_of", MOMENTS)
@pytest.mark.parametrize("size", ["5m", "1h"])
def test_later_data_never_changes_a_larger_candle(size: str, as_of: datetime) -> None:
    before = View(*known(as_of), as_of).closed(size, 60)
    after = View(*with_future(as_of), as_of).closed(size, 60)
    assert before is not None
    assert before == after
    assert (
        before[-1].open_time + TIMEFRAMES[size]
        <= as_of
        < before[-1].open_time + 2 * TIMEFRAMES[size]
    )


# The scaler ----------------------------------------

TRAIN_END = CLOSES - 60 * MINUTE


def _vectors() -> list[Vector]:
    candles = Candles.of(BEFORE)
    moments = [CLOSES - i * 20 * MINUTE for i in range(9)][::-1]
    books = Books.of(book(at, 60 + i) for i, at in enumerate(moments))
    return [build(candles, books, at) for at in moments]


@pytest.mark.parametrize("name", [f.name for f in FEATURES])
def test_the_scaler_learns_from_the_training_window_only(name: str) -> None:
    vectors = _VECTORS
    start = vectors[1].as_of
    inside = [v for v in vectors if start <= v.as_of < TRAIN_END]
    assert 2 < len(inside) < len(vectors) - 1  # something is left out on both sides
    alone = Scaler.fit(inside, start, TRAIN_END)
    changed = [
        v
        if v in inside
        else Vector(v.as_of, dict.fromkeys(v.values, Decimal(10**9)), v.feature_hash)
        for v in vectors
    ]
    everything = Scaler.fit(changed, start, TRAIN_END)
    assert alone.statistics[name] is not None
    assert everything.statistics[name] == alone.statistics[name]


_VECTORS = _vectors()


def test_the_end_of_the_training_window_is_outside_it() -> None:
    last = _VECTORS[-1]
    fitted = Scaler.fit(_VECTORS, _VECTORS[0].as_of, last.as_of)
    assert fitted == Scaler.fit(_VECTORS[:-1], _VECTORS[0].as_of, last.as_of)
