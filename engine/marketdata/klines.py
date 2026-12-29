"""Closed candles from Binance's public market-data host (S3-15, #324). No API key.

``GET /api/v3/klines`` also returns the candle that is still forming. A stored candle is never
changed, so a forming one must never be stored: what counts as closed is decided by the exchange's
clock (``GET /api/v3/time``), never by this computer's.
"""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Final
from urllib.parse import urlencode

from engine.downloader.binance_vision import Candle, exchange_symbol
from engine.downloader.store import TIMEFRAMES
from engine.recorder.binance_public import REST_BASE_URL

__all__ = [
    "PAGE",
    "BinanceKlines",
    "RateLimitedError",
    "UpstreamError",
    "floor_time",
    "last_closed",
    "parse_klines",
]

PAGE: Final = 1000  # the most candles one request returns
TIMEOUT_SECONDS: Final = 15
MAX_ANSWER_BYTES: Final = 1 << 20  # 1,000 candles are about 180 KB
MIN_WAIT_SECONDS: Final = 60
MAX_WAIT_SECONDS: Final = 3 * 86_400  # the longest ban Binance documents
EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)

Get = Callable[[str], bytes]


class UpstreamError(Exception):
    """The exchange could not be read, or answered something that is not what was asked."""


class RateLimitedError(UpstreamError):
    """The exchange asks for silence (429, or 418 after ignoring it)."""

    def __init__(self, wait_seconds: int) -> None:
        super().__init__(f"rate limited for {wait_seconds} s")
        self.wait_seconds = wait_seconds


def floor_time(at: datetime, timeframe: str) -> datetime:
    """The open time of the candle that contains ``at``. All six timeframes divide a UTC day."""
    step = TIMEFRAMES[timeframe]
    return at - (at - EPOCH) % step


def last_closed(at: datetime, timeframe: str) -> datetime:
    """The open time of the newest candle that is closed at ``at``."""
    return floor_time(at, timeframe) - TIMEFRAMES[timeframe]


def _time(value: object) -> datetime:
    if type(value) is not int:
        raise UpstreamError("a time is not a whole number of milliseconds")
    return EPOCH + timedelta(milliseconds=value)


def _price(value: object) -> Decimal:
    if not isinstance(value, str):  # a JSON number would already have been rounded
        raise UpstreamError("a price is not text")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise UpstreamError("a price is not a number") from None
    if not number.is_finite():
        raise UpstreamError("a price is not a number")
    return number


def _candle(row: Any, step: timedelta) -> Candle:
    if not isinstance(row, list) or len(row) < 7:
        raise UpstreamError("a candle has the wrong shape")
    open_time = _time(row[0])
    if _time(row[6]) != open_time + step - timedelta(milliseconds=1):
        raise UpstreamError("a candle has another length than the timeframe")
    return Candle(open_time, *(_price(value) for value in row[1:6]))


def parse_klines(raw: bytes, timeframe: str, first: datetime, last: datetime) -> list[Candle]:
    """The candles of one answer: in order, on the timeframe's grid and from ``first`` to ``last``
    only. Anything else means that the answer cannot be trusted, and nothing of it is used."""
    try:
        rows = json.loads(raw)
    except ValueError:
        raise UpstreamError("the answer is not JSON") from None
    if not isinstance(rows, list):
        raise UpstreamError("the answer is not a list of candles")
    candles = [_candle(row, TIMEFRAMES[timeframe]) for row in rows]
    previous = None
    for candle in candles:
        at = candle.open_time
        if at != floor_time(at, timeframe) or not first <= at <= last:
            raise UpstreamError("a candle was not asked for")
        if previous is not None and at <= previous:
            raise UpstreamError("the candles are not in order")
        previous = at
    return candles


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def _wait(header: str | None) -> int:
    asked = int(header) if header is not None and header.isdigit() else 0
    return min(max(asked, MIN_WAIT_SECONDS), MAX_WAIT_SECONDS)


def http_get(url: str) -> bytes:
    """GET without a key and without following a redirect."""
    if not url.startswith("https://"):
        raise ValueError("only https URLs are allowed")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(url, timeout=TIMEOUT_SECONDS) as answer:
            body = bytes(answer.read(MAX_ANSWER_BYTES + 1))
    except urllib.error.HTTPError as error:
        if error.code in {418, 429}:
            raise RateLimitedError(_wait(error.headers.get("Retry-After"))) from None
        raise UpstreamError(f"HTTP {error.code}") from None
    except (OSError, http.client.HTTPException) as error:
        raise UpstreamError(type(error).__name__) from None
    if len(body) > MAX_ANSWER_BYTES:
        raise UpstreamError("the answer is too large")
    return body


class BinanceKlines:
    """The two public reads the candle service needs."""

    def __init__(self, get: Get = http_get, base: str = REST_BASE_URL) -> None:
        self._get = get
        self._base = base

    def server_time(self) -> datetime:
        try:
            body = json.loads(self._get(f"{self._base}/api/v3/time"))
            return _time(body["serverTime"])
        except (ValueError, KeyError, TypeError):
            raise UpstreamError("the exchange's time cannot be read") from None

    def candles(self, pair: str, timeframe: str, first: datetime, last: datetime) -> list[Candle]:
        """Up to :data:`PAGE` candles that open from ``first`` to ``last``, oldest first."""
        query = urlencode(
            {
                "symbol": exchange_symbol(pair),
                "interval": timeframe,
                "startTime": (first - EPOCH) // timedelta(milliseconds=1),
                "endTime": (last - EPOCH) // timedelta(milliseconds=1),
                "limit": PAGE,
            }
        )
        raw = self._get(f"{self._base}/api/v3/klines?{query}")
        return parse_klines(raw, timeframe, first, last)
