"""S5-02 (#75): what each feature is, when it is unavailable, the hash and the scaling."""

from __future__ import annotations

import decimal
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from backtest.candles import TIMEFRAMES
from backtest.fills import Candle
from made_up import MINUTE, D, Row, book, flat, ladder, minutes, split
from ml import features
from ml.features import FEATURES, SIZES, Feature, Scaler, Vector, build, feature_hash
from ml.market import BOOK_MAX_AGE, Book, Books, Candles, View

from tradecore.money import MoneyError

NOW = datetime(2024, 3, 1, 17, tzinfo=UTC)
NO_BOOKS = Books.of([])
NAMES = [f.name for f in FEATURES]
BY_NAME = {f.name: f for f in FEATURES}


def one(
    name: str, candles: list[Candle], books: Books = NO_BOOKS, at: datetime = NOW
) -> Decimal | None:
    return build(Candles.of(candles), books, at, [BY_NAME[name]]).values[name]


# Known answers, each worked out by hand ----------------------------------------

UP_AND_DOWN = [100 + 3 * ((i + 1) // 2) - i // 2 for i in range(15)]  # seven +3 and seven -1
ROWS: dict[str, tuple[list[Row], Decimal]] = {
    "return_1": ([flat(100), flat(110)], D("0.1")),
    "return_3": ([flat(100), flat(90), flat(95), flat(120)], D("0.2")),
    "return_12": ([flat(100), *[flat(90)] * 11, flat(150)], D("0.5")),
    # every candle spans 99 to 101 around a close of 100: a range of 2
    "atr": ([(D(100), D(101), D(99), D(100), D(1))] * 15, D("0.02")),
    # 21 up of 28 in all
    "rsi": ([flat(v) for v in UP_AND_DOWN], D(75)),
    # 79 closes of 100 keep the average at 100; 121 moves it by 21 * 2/21 to 102
    "ema_distance": ([*[flat(100)] * 79, flat(121)], D(121) / D(102) - 1),
    # 8 and 12 in turn: mean 10, deviation 2; the last one is 16
    "volume_z": ([*[flat(100, 8), flat(100, 12)] * 10, flat(100, 16)], D(3)),
}
# ten levels of 96 against ten of 32, and an eleventh that must not count
BIDS = [D(32) / 2**i for i in range(10)]
ASKS = [D(64) * 2**i for i in range(10)]
LADDERS = Book(
    NOW,
    1,
    (*ladder(BIDS, 96), (D("0.01"), D(10**9))),
    (*ladder(ASKS, 32), (D(10**6), D(10**9))),
)
OTHERS: dict[str, tuple[Books, Decimal]] = {
    "book_spread": (Books.of([Book(NOW, 1, ((D(99), D(1)),), ((D(101), D(1)),))]), D("0.02")),
    "book_imbalance": (Books.of([LADDERS]), D("0.5")),
    "hour": (NO_BOOKS, D(17)),
}


def test_every_feature_has_a_known_answer() -> None:
    of_candles = {f"{size}_{name}" for size in SIZES for name in ROWS}
    assert of_candles | set(OTHERS) == set(NAMES)
    assert len(set(NAMES)) == len(NAMES)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", ROWS)
def test_known_answer_of_a_candle_feature(name: str, size: str) -> None:
    rows, expected = ROWS[name]
    assert one(f"{size}_{name}", split(size, rows, end=NOW)) == expected


@pytest.mark.parametrize("name", OTHERS)
def test_known_answer_of_the_other_features(name: str) -> None:
    books, expected = OTHERS[name]
    assert one(name, [], books) == expected


# Unavailable, never filled in ----------------------------------------


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", ROWS)
@pytest.mark.parametrize("which", ["oldest", "middle", "newest"])
def test_one_missing_minute_makes_a_feature_unavailable(name: str, size: str, which: str) -> None:
    candles = split(size, ROWS[name][0], end=NOW)
    del candles[{"oldest": 0, "middle": len(candles) // 2, "newest": -1}[which]]
    assert one(f"{size}_{name}", candles) is None


def test_with_nothing_recorded_only_the_hour_is_known() -> None:
    vector = build(Candles.of([]), NO_BOOKS, NOW)
    assert set(vector.unavailable) == set(NAMES) - {"hour"}


def test_a_price_that_never_moved_has_no_rsi_and_an_even_volume_no_deviation() -> None:
    still = split("5m", [flat(100, 5)] * 21, end=NOW)
    assert one("5m_rsi", still) is None
    assert one("5m_volume_z", still) is None
    assert one("5m_return_1", still) == 0


def test_a_minute_without_a_volume_leaves_the_prices_usable() -> None:
    candles = split("5m", ROWS["volume_z"][0], end=NOW)
    candles[7] = replace(candles[7], volume=None)
    assert one("5m_volume_z", candles) is None
    assert one("5m_return_12", candles) == 0


def test_the_age_and_the_depth_a_book_must_have() -> None:
    at_limit = Books.of([book(NOW - BOOK_MAX_AGE, 5)])
    too_old = Books.of([book(NOW - BOOK_MAX_AGE - timedelta(microseconds=1), 5)])
    shallow = Books.of([book(NOW, 5, levels=9)])
    for name in ("book_spread", "book_imbalance"):
        assert one(name, [], at_limit) is not None
        assert one(name, [], too_old) is None
    assert one("book_spread", [], shallow) is not None
    assert one("book_imbalance", [], shallow) is None


# What goes in ----------------------------------------


def test_of_two_books_at_one_time_the_later_update_counts() -> None:
    first, second = replace(book(NOW, 5), update_id=1), replace(book(NOW, 6), update_id=2)
    assert Books.of([second, first]).newest(NOW) == second


def test_two_different_candles_for_one_minute_are_refused() -> None:
    candles = minutes(3)
    assert len(Candles.of([*candles, candles[0]]).by_time) == 3
    with pytest.raises(ValueError, match="two different candles"):
        Candles.of([*candles, replace(candles[0], volume=D(999))])


GOOD = ((D(99), D(1)),)


@pytest.mark.parametrize(
    ("bids", "asks", "message"),
    [
        ((), ((D(101), D(1)),), "empty"),
        (GOOD, ((D(101), D(0)),), "not positive"),
        (((D(98), D(1)), (D(99), D(1))), ((D(101), D(1)),), "not in order"),
        (GOOD, ((D(101), D(1)), (D(101), D(2))), "not in order"),
        (GOOD, ((D(99), D(1)),), "crossed"),
    ],
)
def test_a_book_that_cannot_be_real_is_refused(
    bids: tuple[tuple[Decimal, Decimal], ...],
    asks: tuple[tuple[Decimal, Decimal], ...],
    message: str,
) -> None:
    with pytest.raises(MoneyError, match=message):
        Book(NOW, 1, bids, asks)


def test_a_moment_needs_a_time_zone_and_may_be_in_any() -> None:
    with pytest.raises(ValueError, match="time zone"):
        build(Candles.of([]), NO_BOOKS, datetime(2024, 3, 1, 17))  # noqa: DTZ001 - refused
    with pytest.raises(ValueError, match="time zone"):
        replace(book(NOW, 1), exchange_ts=datetime(2024, 3, 1, 17))  # noqa: DTZ001 - refused
    nairobi = NOW.astimezone(timezone(timedelta(hours=3)))
    candles = split("1h", ROWS["return_3"][0], end=NOW)
    assert one("hour", [], at=nairobi) == 17
    assert one("1h_return_3", candles, at=nairobi) == D("0.2")


def test_a_larger_candle_adds_up_its_minutes() -> None:
    rows = minutes(5, start=NOW - 5 * MINUTE)
    found = View(Candles.of(rows), NO_BOOKS, NOW).closed("5m", 1)
    assert found == [
        Candle(
            rows[0].open_time,
            rows[0].open,
            max(c.high for c in rows),
            min(c.low for c in rows),
            rows[-1].close,
            sum((c.volume or D(0) for c in rows), D(0)),
        )
    ]
    with pytest.raises(ValueError, match="at least one"):
        View(Candles.of(rows), NO_BOOKS, NOW).closed("5m", 0)


def test_neither_older_history_nor_the_callers_precision_changes_a_value() -> None:
    longest = 80 * (TIMEFRAMES["1h"] // MINUTE)
    enough = minutes(longest, start=NOW - longest * MINUTE)
    older = minutes(500, start=NOW - (longest + 500) * MINUTE, scale=50)
    books = Books.of([book(NOW, 5)])
    expected = build(Candles.of(enough), books, NOW)
    assert expected.unavailable == ()
    assert build(Candles.of([*older, *enough]), books, NOW) == expected
    with decimal.localcontext(prec=6):
        assert build(Candles.of(enough), books, NOW) == expected


# The hash ----------------------------------------


def test_the_hash_changes_with_the_name_the_parameters_the_order_and_the_code() -> None:
    first, *rest = FEATURES
    renamed = replace(first, name="other")
    retuned = replace(first, parameters={**first.parameters, "candles": 2})
    hashes = [
        feature_hash(),
        feature_hash([renamed, *rest]),
        feature_hash([retuned, *rest]),
        feature_hash(rest),
        feature_hash([*rest, first]),
        feature_hash(code="another version"),
    ]
    assert len(set(hashes)) == len(hashes)
    assert feature_hash(list(FEATURES)) == hashes[0]
    assert build(Candles.of([]), NO_BOOKS, NOW).feature_hash == hashes[0]


@pytest.mark.parametrize("feature", FEATURES, ids=lambda f: f.name)
def test_the_named_parameters_are_the_ones_used(feature: Feature) -> None:
    used: Callable[..., Decimal | None] = feature.compute
    assert getattr(used, "keywords") == dict(feature.parameters)  # noqa: B009 - a partial


def test_the_code_version_covers_every_module_that_computes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read: list[str] = []
    original = Path.read_text

    def spy(self: Path, encoding: str | None = None) -> str:
        read.append(self.name)
        return original(self, encoding=encoding)

    monkeypatch.setattr(Path, "read_text", spy)
    assert features._code_version.__wrapped__() == features._code_version()
    assert set(read) >= {"features.py", "market.py", "volatility.py"}


# Scaling ----------------------------------------


def vector(minute: int, a: int | None, b: int | None = 1, mark: str = "h") -> Vector:
    values = {"a": None if a is None else D(a), "b": None if b is None else D(b)}
    return Vector(NOW + minute * MINUTE, values, mark)


def test_scaling_uses_the_training_mean_and_deviation() -> None:
    scaler = Scaler.fit([vector(0, 8), vector(1, 12), vector(2, None)], NOW, NOW + 3 * MINUTE)
    assert scaler.statistics == {"a": (D(10), D(2)), "b": None}
    assert scaler.transform(vector(9, 16)) == {"a": D(3), "b": None}
    assert scaler.transform(vector(9, None)) == {"a": None, "b": None}


def test_a_scaler_belongs_to_one_feature_set() -> None:
    with pytest.raises(ValueError, match="one feature set"):
        Scaler.fit([vector(0, 1), vector(1, 2, mark="other")], NOW, NOW + 3 * MINUTE)
    with pytest.raises(ValueError, match="one feature set"):
        Scaler.fit([vector(5, 1)], NOW, NOW + 3 * MINUTE)
    scaler = Scaler.fit([vector(0, 1), vector(1, 2)], NOW, NOW + 3 * MINUTE)
    with pytest.raises(ValueError, match="fitted on"):
        scaler.transform(vector(2, 1, mark="other"))
