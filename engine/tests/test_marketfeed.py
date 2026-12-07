"""The public price feed: parsing recorded frames, refusal, publishing and reconnects (S2-07).

``fixtures/marketfeed_frames.jsonl`` holds 12 frames recorded from the public market-data stream
(2 bookTicker and 2 miniTicker per approved pair). No network is used here.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from engine.marketfeed import __main__ as feed
from engine.marketfeed.binance_public import (
    APPROVED_PAIRS,
    PriceBook,
    channel_for,
    last_key_for,
    stream_url,
)

FRAMES = (
    (Path(__file__).parent / "fixtures" / "marketfeed_frames.jsonl")
    .read_text(encoding="utf-8")
    .splitlines()
)
NOW_MS = 1_800_000_000_123


def frames_of(kind: str) -> list[dict[str, Any]]:
    parsed = [json.loads(f) for f in FRAMES]
    return [p for p in parsed if p["stream"].endswith(kind)]


# The recorded frames ----------------------------------------------------------------------------


def test_the_fixture_covers_every_pair_and_both_streams() -> None:
    streams = {json.loads(f)["stream"] for f in FRAMES}
    for pair in APPROVED_PAIRS:
        symbol = pair.replace("/", "").lower()
        assert {f"{symbol}@bookTicker", f"{symbol}@miniTicker"} <= streams


def test_book_ticker_has_no_event_time_and_mini_ticker_has_one() -> None:
    """The fact the ticket asked to verify: bookTicker has no ``E``; miniTicker does."""
    for frame in frames_of("@bookTicker"):
        assert set(frame["data"]) == {"u", "s", "b", "B", "a", "A"}
    for frame in frames_of("@miniTicker"):
        assert isinstance(frame["data"]["E"], int)
        assert frame["data"]["e"] == "24hrMiniTicker"


def test_a_complete_quote_is_published_with_exact_strings() -> None:
    book = PriceBook()
    messages = [m for f in FRAMES if (m := book.handle(f, NOW_MS)) is not None]
    assert {m["symbol"] for m in messages} == set(APPROVED_PAIRS)
    assert book.dropped == 0
    for message in messages:
        assert set(message) == {
            "symbol",
            "bid",
            "ask",
            "last",
            "exchange_ts",
            "received_ts",
            "source",
        }
        assert message["source"] == "public"
        for field in ("bid", "ask", "last"):
            assert isinstance(message[field], str) and Decimal(message[field]) > 0
        assert message["received_ts"] == "2027-01-15T08:00:00.123000+00:00"


def test_exchange_ts_is_the_mini_tickers_event_time() -> None:
    book = PriceBook()
    mini = next(f for f in frames_of("@miniTicker") if f["data"]["s"] == "BTCUSDT")
    book_frame = next(f for f in frames_of("@bookTicker") if f["data"]["s"] == "BTCUSDT")
    assert book.handle(json.dumps(book_frame), NOW_MS) is None  # no last price yet
    message = book.handle(json.dumps(mini), NOW_MS)
    assert message is not None
    event_ms = mini["data"]["E"]
    assert message["exchange_ts"].startswith("20") and message["last"] == mini["data"]["c"]
    assert message["exchange_ts"].endswith(f".{event_ms % 1000:03d}000+00:00")
    assert message["bid"] == book_frame["data"]["b"] and message["ask"] == book_frame["data"]["a"]


def test_a_partial_quote_is_never_published() -> None:
    book = PriceBook()
    for frame in frames_of("@bookTicker"):
        assert book.handle(json.dumps(frame), NOW_MS) is None


# Refusal ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {"u": 1, "s": "SOLUSDT", "b": "1", "B": "1", "a": "1", "A": "1"},  # not approved
        {"u": 1, "s": "btcusdt", "b": "1", "B": "1", "a": "1", "A": "1"},  # wrong case
        {"u": 1, "s": "BTCUSDT", "b": 1.5, "B": "1", "a": "2", "A": "1"},  # a float
        {"u": 1, "s": "BTCUSDT", "b": "NaN", "B": "1", "a": "2", "A": "1"},
        {"u": 1, "s": "BTCUSDT", "b": "0", "B": "1", "a": "2", "A": "1"},
        {"u": 1, "s": "BTCUSDT", "b": "abc", "B": "1", "a": "2", "A": "1"},
        {"e": "24hrMiniTicker", "E": "1", "s": "BTCUSDT", "c": "1"},  # event time not an int
        {"e": "24hrMiniTicker", "E": True, "s": "BTCUSDT", "c": "1"},
        {"e": "24hrMiniTicker", "E": -5, "s": "BTCUSDT", "c": "1"},
        {"e": "trade", "E": 1, "s": "BTCUSDT", "p": "1"},  # another stream
        {"s": "BTCUSDT"},
    ],
)
def test_bad_or_unknown_frames_are_dropped_and_counted(data: dict[str, Any]) -> None:
    book = PriceBook()
    assert book.handle(json.dumps({"stream": "x", "data": data}), NOW_MS) is None
    assert book.dropped == 1


@pytest.mark.parametrize("raw", ["not json", "[]", '{"no": "data"}', b"\xff\xfe"])
def test_malformed_frames_are_dropped(raw: str | bytes) -> None:
    book = PriceBook()
    assert book.handle(raw, NOW_MS) is None
    assert book.dropped == 1


def test_only_approved_pairs_have_channels() -> None:
    assert channel_for("BNB/USDT") == "prices.BNBUSDT"
    assert last_key_for("ETH/USDT") == "prices:last:ETHUSDT"
    with pytest.raises(ValueError, match="A13, A30"):
        channel_for("SOL/USDT")


def test_the_stream_url_names_both_streams_for_every_pair() -> None:
    url = stream_url()
    assert url.startswith("wss://data-stream.binance.vision/stream?streams=")
    for symbol in ("btcusdt", "ethusdt", "bnbusdt"):
        assert f"{symbol}@bookTicker" in url and f"{symbol}@miniTicker" in url
    with pytest.raises(ValueError, match="wss"):
        stream_url("ws://insecure.example")


# Backoff, publishing and the run loop -----------------------------------------------------------


def test_backoff_is_capped_exponential_with_jitter() -> None:
    full, half = (lambda: 1000), (lambda: 500)
    assert [feed.backoff_ms(n, full) for n in (1, 2, 3, 7, 8, 30)] == [
        1_000,
        2_000,
        4_000,
        60_000,
        60_000,
        60_000,
    ]
    assert feed.backoff_ms(6, half) == 16_000  # half of 32 s with the lowest jitter
    assert feed.backoff_ms(1, half) == 1_000  # never below one second
    for attempt in range(1, 12):  # the real jitter stays within the bounds
        assert 1_000 <= feed.backoff_ms(attempt) <= 60_000


class FakeRedis:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.stored: dict[str, str] = {}
        self.published: list[tuple[str, str]] = []

    async def set(self, name: str, value: str) -> None:
        if self.fail:
            raise ConnectionError("redis down")
        self.stored[name] = value

    async def publish(self, channel: str, message: str) -> None:
        self.published.append((channel, message))


def fake_connect(*sessions: list[str] | Exception) -> Any:
    queue = list(sessions)

    @asynccontextmanager
    async def connect(url: str) -> AsyncIterator[AsyncIterator[str]]:
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item

        async def frames() -> AsyncIterator[str]:
            for frame in item:
                yield frame

        yield frames()

    return connect


def test_run_publishes_reconnects_and_logs(caplog: pytest.LogCaptureFixture) -> None:
    redis = FakeRedis()
    delays: list[int] = []

    async def sleep(milliseconds: int) -> None:
        delays.append(milliseconds)

    connect = fake_connect(FRAMES, OSError("unreachable"), FRAMES[:2])
    caplog.set_level("INFO", logger="engine.marketfeed")
    book = asyncio.run(
        feed.run(
            redis,
            connect,
            sleep_ms=sleep,
            clock_ms=lambda: NOW_MS,
            jitter=lambda: 1000,
            max_connections=3,
        )
    )
    assert book.dropped == 0
    assert set(redis.stored) == {last_key_for(p) for p in APPROVED_PAIRS}
    assert {channel for channel, _ in redis.published} == {channel_for(p) for p in APPROVED_PAIRS}
    stored = json.loads(redis.stored["prices:last:BNBUSDT"])
    assert stored["symbol"] == "BNB/USDT" and isinstance(stored["bid"], str)
    # closed (attempt 1), refused (attempt 2), closed (attempt 1 again after a good connection)
    assert delays == [1_000, 2_000, 1_000]
    text = caplog.text
    assert "reason=closed" in text and "reason=OSError" in text
    assert "data-stream" not in text  # no host in the logs


def test_a_redis_outage_is_logged_and_the_feed_keeps_running(
    caplog: pytest.LogCaptureFixture,
) -> None:
    redis = FakeRedis(fail=True)

    async def sleep(milliseconds: int) -> None:
        return None

    asyncio.run(feed.run(redis, fake_connect(FRAMES), sleep_ms=sleep, max_connections=1))
    assert "redis_unavailable error=ConnectionError" in caplog.text
    assert redis.published == []


def test_publish_reports_failure() -> None:
    message = {"symbol": "BTC/USDT", "bid": "1", "ask": "2", "last": "1.5"}
    assert asyncio.run(feed.publish(FakeRedis(), message)) is True
    assert asyncio.run(feed.publish(FakeRedis(fail=True), message)) is False
