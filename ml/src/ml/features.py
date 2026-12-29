"""Features of one pair at one moment, from what was known at that moment only (S5-02, FR-13).

:data:`FEATURES` is the one list of features. The leakage tests, the known answers, the scaler and
the hash all go through it, so a new feature cannot be left out of any of them.

- :func:`build` computes every feature from a :class:`ml.market.View`, which holds closed candles
  and books at or before ``as_of`` and nothing else. A value that cannot be measured is ``None``
  (unavailable) and never a stand-in number.
- :func:`feature_hash` names exactly what was computed: the features, their parameters and the code.
  A model is only ever used with the hash it was trained on.
- :class:`Scaler` takes its averages and deviations from the training window only.

Every window has a fixed length, also the exponential average, so a value never depends on how much
history was handed in. Decimal only, at :data:`PRECISION` digits whatever the caller's setting.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal, localcontext
from functools import cache, partial
from itertools import pairwise
from pathlib import Path
from typing import Final

from ml import market
from ml.market import Books, Candles, View
from tradecore import volatility

__all__ = ["FEATURES", "SIZES", "Feature", "Scaler", "Vector", "build", "feature_hash"]

PRECISION: Final = 28
ZERO: Final = Decimal(0)
SIZES: Final = ("5m", "1h")  # both are built from 1-minute candles
RETURNS: Final = (1, 3, 12)  # candles back
RSI_PERIOD: Final = 14
EMA_SPAN: Final = 20
EMA_WINDOW: Final = 4 * EMA_SPAN  # the closes it runs over; older ones would weigh under 0.3%
VOLUME_PERIOD: Final = 20
BOOK_LEVELS: Final = 10

Value = Decimal | None


# The measurements ---------------------------------------------------------------------------------


def _return(view: View, *, size: str, candles: int) -> Value:
    """The change of the close over the last ``candles`` candles, as a fraction."""
    found = view.closed(size, candles + 1)
    return None if found is None else found[-1].close / found[0].close - 1


def _atr(view: View, *, size: str, period: int) -> Value:
    """The average true range as a fraction of the close, the same code as the permission gate."""
    found = view.closed(size, period + 1)
    return None if found is None else volatility.atr_fraction(found)


def _rsi(view: View, *, size: str, period: int) -> Value:
    """The share of the last ``period`` moves that went up, 0 to 100, from simple sums. A price
    that did not move at all has no such share."""
    found = view.closed(size, period + 1)
    if found is None:
        return None
    moves = [after.close - before.close for before, after in pairwise(found)]
    total = sum((abs(m) for m in moves), ZERO)
    return None if total == 0 else 100 * sum((m for m in moves if m > 0), ZERO) / total


def _ema_distance(view: View, *, size: str, span: int, window: int) -> Value:
    """How far the close is from its exponential average, as a fraction of that average. The
    average starts as the simple mean of the first ``span`` closes of the window."""
    found = view.closed(size, window)
    if found is None:
        return None
    closes = [c.close for c in found]
    average = sum(closes[:span], ZERO) / span
    for close in closes[span:]:
        average += (close - average) * 2 / (span + 1)
    return closes[-1] / average - 1


def _volume_z(view: View, *, size: str, period: int) -> Value:
    """How unusual the last candle's volume is, in deviations of the ``period`` before it."""
    found = view.closed(size, period + 1)
    if found is None:
        return None
    volumes = [c.volume for c in found if c.volume is not None]
    if len(volumes) != len(found):
        return None
    mean, deviation = _spread_of(volumes[:-1])
    return None if deviation == 0 else (volumes[-1] - mean) / deviation


def _book_spread(view: View) -> Value:
    """The gap between the best prices, as a fraction of the middle."""
    book = view.book
    if book is None:
        return None
    bid, ask = book.bids[0][0], book.asks[0][0]
    return (ask - bid) / ((ask + bid) / 2)


def _imbalance(view: View, *, levels: int) -> Value:
    """Whether buyers or sellers offer more money in the best ``levels`` prices, -1 to 1."""
    book = view.book
    if book is None or min(len(book.bids), len(book.asks)) < levels:
        return None
    buyers = sum((p * q for p, q in book.bids[:levels]), ZERO)
    sellers = sum((p * q for p, q in book.asks[:levels]), ZERO)
    return (buyers - sellers) / (buyers + sellers)


def _hour(view: View) -> Value:
    """The hour of the day, UTC."""
    return Decimal(view.as_of.hour)


def _spread_of(values: Sequence[Decimal]) -> tuple[Decimal, Decimal]:
    """The mean and the standard deviation (of these values, not an estimate for more)."""
    mean = sum(values, ZERO) / len(values)
    return mean, (sum(((v - mean) ** 2 for v in values), ZERO) / len(values)).sqrt()


# The list -----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Feature:
    name: str
    parameters: Mapping[str, str | int]
    compute: Callable[[View], Value]


def _feature(name: str, compute: Callable[..., Value], **parameters: str | int) -> Feature:
    return Feature(name, parameters, partial(compute, **parameters))


def _of_candles(size: str) -> tuple[Feature, ...]:
    return (
        *(_feature(f"{size}_return_{n}", _return, size=size, candles=n) for n in RETURNS),
        _feature(f"{size}_atr", _atr, size=size, period=volatility.ATR_PERIOD),
        _feature(f"{size}_rsi", _rsi, size=size, period=RSI_PERIOD),
        _feature(
            f"{size}_ema_distance", _ema_distance, size=size, span=EMA_SPAN, window=EMA_WINDOW
        ),
        _feature(f"{size}_volume_z", _volume_z, size=size, period=VOLUME_PERIOD),
    )


FEATURES: Final[tuple[Feature, ...]] = (
    *(feature for size in SIZES for feature in _of_candles(size)),
    _feature("book_spread", _book_spread),
    _feature("book_imbalance", _imbalance, levels=BOOK_LEVELS),
    _feature("hour", _hour),
)


@cache
def _code_version() -> str:
    """A digest of the code that computes a feature. Line endings do not count, so Windows and
    Linux agree."""
    digest = hashlib.sha256()
    for module in (__file__, market.__file__, volatility.__file__):
        digest.update(Path(module).read_text(encoding="utf-8").encode("utf-8"))
    return digest.hexdigest()


def feature_hash(features: Sequence[Feature] = FEATURES, *, code: str | None = None) -> str:
    """Names, parameters (in their order) and code version, as one SHA-256."""
    content = {
        "features": [[f.name, dict(f.parameters)] for f in features],
        "base": market.BASE,
        "book_max_age": str(market.BOOK_MAX_AGE),
        "code": _code_version() if code is None else code,
    }
    raw = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# One moment ---------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Vector:
    """Every feature at one moment. ``None`` means that it could not be measured."""

    as_of: datetime
    values: Mapping[str, Value]
    feature_hash: str

    @property
    def unavailable(self) -> tuple[str, ...]:
        return tuple(name for name, value in self.values.items() if value is None)


def build(
    candles: Candles, books: Books, as_of: datetime, features: Sequence[Feature] = FEATURES
) -> Vector:
    """Every feature of one pair at ``as_of``."""
    view = View(candles, books, as_of)
    with localcontext(Context(prec=PRECISION)):
        values = {f.name: f.compute(view) for f in features}
    return Vector(view.as_of, values, feature_hash(features))


# Scaling ------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Scaler:
    """The mean and deviation of each feature in the training window ``[start, end)``."""

    start: datetime
    end: datetime
    feature_hash: str
    statistics: Mapping[str, tuple[Decimal, Decimal] | None]

    @classmethod
    def fit(cls, vectors: Iterable[Vector], start: datetime, end: datetime) -> Scaler:
        """From the vectors inside the window; every other one is left out, whatever was handed
        in. A feature with fewer than two values, or that never changed, cannot be scaled."""
        inside = [v for v in vectors if start <= v.as_of < end]
        hashes = {v.feature_hash for v in inside}
        if len(hashes) != 1:
            raise ValueError("the training window needs vectors of one feature set")
        statistics: dict[str, tuple[Decimal, Decimal] | None] = {}
        with localcontext(Context(prec=PRECISION)):
            for name in inside[0].values:
                seen = [value for v in inside if (value := v.values[name]) is not None]
                found = _spread_of(seen) if len(seen) > 1 else None
                statistics[name] = found if found is not None and found[1] > 0 else None
        return cls(start, end, hashes.pop(), statistics)

    def transform(self, vector: Vector) -> dict[str, Value]:
        """Each value in deviations from the training mean; unavailable stays unavailable."""
        if vector.feature_hash != self.feature_hash:
            raise ValueError("these features are not the ones the scaler was fitted on")
        scaled: dict[str, Value] = {}
        with localcontext(Context(prec=PRECISION)):
            for name, value in vector.values.items():
                known = self.statistics[name]
                scaled[name] = (
                    None if value is None or known is None else (value - known[0]) / known[1]
                )
        return scaled
