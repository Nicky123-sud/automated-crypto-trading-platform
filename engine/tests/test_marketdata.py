"""S3-15 (#324): the candle service, the gap finder and the retention rule, without a network.

``fixtures/klines_month_end.json`` holds real BTC/USDT candles around 30 November 2026, 24:00 UTC,
from the public archive (data.binance.vision, checksum verified), in the shape of the REST answer.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from engine.downloader.store import TIMEFRAMES
from engine.marketdata import klines
from engine.marketdata.__main__ import main, seconds_to_next_round
from engine.marketdata.klines import (
    BinanceKlines,
    RateLimitedError,
    UpstreamError,
    floor_time,
    last_closed,
    parse_klines,
)
from engine.marketdata.retention import CONFIG, GB, Chunk, Rule, read_rule, to_drop
from engine.recorder.continuity import Continuity

FIXTURE = json.loads((Path(__file__).parent / "fixtures/klines_month_end.json").read_text())
MIDNIGHT = datetime(2026, 12, 1, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
FIRST, LAST = MIDNIGHT - 10 * MINUTE, MIDNIGHT + 9 * MINUTE


@pytest.mark.parametrize(
    ("at", "timeframe", "expected"),
    [
        (MIDNIGHT, "1m", MIDNIGHT - MINUTE),
        (MIDNIGHT - timedelta(milliseconds=1), "1m", MIDNIGHT - 2 * MINUTE),
        (MIDNIGHT, "1d", datetime(2026, 11, 30, tzinfo=UTC)),
        (MIDNIGHT - timedelta(milliseconds=1), "1d", datetime(2026, 11, 29, tzinfo=UTC)),
        (MIDNIGHT + timedelta(hours=3, minutes=59), "4h", datetime(2026, 11, 30, 20, tzinfo=UTC)),
        (datetime(2028, 3, 1, tzinfo=UTC), "1d", datetime(2028, 2, 29, tzinfo=UTC)),
        (datetime(2027, 1, 1, 0, 15, tzinfo=UTC), "15m", datetime(2027, 1, 1, tzinfo=UTC)),
    ],
)
def test_the_newest_closed_candle_at_midnight_and_month_end(
    at: datetime, timeframe: str, expected: datetime
) -> None:
    assert last_closed(at, timeframe) == expected


def test_every_timeframe_starts_at_utc_midnight() -> None:
    assert all(floor_time(MIDNIGHT, timeframe) == MIDNIGHT for timeframe in TIMEFRAMES)


def test_real_candles_across_the_month_end() -> None:
    minutes = parse_klines(json.dumps(FIXTURE["1m"]).encode(), "1m", FIRST, LAST)
    assert [c.open_time for c in minutes] == [FIRST + i * MINUTE for i in range(20)]
    days = parse_klines(
        json.dumps(FIXTURE["1d"]).encode(), "1d", MIDNIGHT - timedelta(days=1), MIDNIGHT
    )
    assert str(days[1].open) == "59612.77000000"  # the text of the exchange, never a float


def changed(index: int, value: object) -> list[Any]:
    rows = json.loads(json.dumps(FIXTURE["1m"]))
    rows[3][index] = value
    return list(rows)


@pytest.mark.parametrize(
    "answer",
    [
        {"code": -1121, "msg": "Invalid symbol."},
        [[1, 2]],
        ["x"],
        changed(0, FIXTURE["1m"][2][0]),  # twice the same
        changed(0, "1796082780000"),
        changed(1, 59612.77),  # a number would already be rounded
        changed(1, "NaN"),
        changed(1, "abc"),
        changed(6, FIXTURE["1m"][3][6] + 60_000),  # another timeframe
        FIXTURE["1m"][::-1],
        FIXTURE["1m"] + [[row + 1200000 if type(row) is int else row for row in FIXTURE["1m"][0]]],
    ],
)
def test_an_answer_that_is_not_what_was_asked_is_not_used(answer: object) -> None:
    with pytest.raises(UpstreamError):
        parse_klines(json.dumps(answer).encode(), "1m", FIRST, LAST)


def test_an_answer_that_is_not_json() -> None:
    with pytest.raises(UpstreamError):
        parse_klines(b"<html>", "1m", FIRST, LAST)


def test_the_two_requests_are_public_and_carry_no_key() -> None:
    asked: list[str] = []

    def get(url: str) -> bytes:
        asked.append(url)
        return json.dumps(
            {"serverTime": 1796083203000} if url.endswith("time") else FIXTURE["1m"]
        ).encode()

    source = BinanceKlines(get)
    assert source.server_time() == MIDNIGHT + timedelta(seconds=3)
    assert len(source.candles("BTC/USDT", "1m", FIRST, LAST)) == 20
    base = "https://data-api.binance.vision/api/v3"
    assert asked == [
        f"{base}/time",
        f"{base}/klines?symbol=BTCUSDT&interval=1m&startTime=1796082600000"
        "&endTime=1796083740000&limit=1000",
    ]


@pytest.mark.parametrize("body", [b"{}", b"[]", b"x", b'{"serverTime": "1"}'])
def test_an_unreadable_exchange_clock_is_never_replaced_by_ours(body: bytes) -> None:
    with pytest.raises(UpstreamError):
        BinanceKlines(lambda _url: body).server_time()


class Opener:
    def __init__(self, answer: bytes | Exception) -> None:
        self.answer = answer

    def open(self, _url: str, timeout: int) -> io.BytesIO:
        assert timeout > 0
        if isinstance(self.answer, Exception):
            raise self.answer
        return io.BytesIO(self.answer)


def http_error(code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://x", code, "no", headers, None)


def test_http_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    def answer(value: bytes | Exception) -> None:
        monkeypatch.setattr(urllib.request, "build_opener", lambda *_: Opener(value))

    answer(b"ok")
    assert klines.http_get("https://x") == b"ok"
    with pytest.raises(ValueError, match="https"):
        klines.http_get("http://x")
    for failure in (http_error(451), http_error(302), TimeoutError(), urllib.error.URLError("x")):
        answer(failure)
        with pytest.raises(UpstreamError) as caught:
            klines.http_get("https://x")
        assert not isinstance(caught.value, RateLimitedError)
    answer(b"x" * (klines.MAX_ANSWER_BYTES + 1))
    with pytest.raises(UpstreamError, match="large"):
        klines.http_get("https://x")
    for code, header, wait in ((429, "120", 120), (418, "999999", 259200), (429, "soon", 60)):
        answer(http_error(code, header))
        with pytest.raises(RateLimitedError) as limited:
            klines.http_get("https://x")
        assert limited.value.wait_seconds == wait


@pytest.mark.parametrize(("second", "wait"), [(3, 60), (4, 59), (59, 4), (0, 63)])
def test_a_round_starts_three_seconds_into_a_minute(second: int, wait: int) -> None:
    assert seconds_to_next_round(MIDNIGHT + timedelta(seconds=second)) == wait


def test_no_database_address_is_an_error() -> None:
    assert main({}) == 2


# What the recorder missed -------------------------------------------------------------------------


def test_a_missing_order_book_or_trade_is_found_once() -> None:
    second = timedelta(seconds=1)
    seen = Continuity(5 * second)
    assert seen.snapshot("BTC/USDT", MIDNIGHT) == []  # nothing before: nothing to miss
    assert seen.snapshot("BTC/USDT", MIDNIGHT + 15 * second) == []  # late, not lost
    after = MIDNIGHT + 75 * second
    assert seen.snapshot("BTC/USDT", after) == [
        ("BTC/USDT", "book", 11, MIDNIGHT + 15 * second, after)
    ]
    assert seen.snapshot("BTC/USDT", after) == []
    assert seen.snapshot("ETH/USDT", after) == []

    assert seen.trade("BTC/USDT", 100, MIDNIGHT) == []
    assert seen.trade("BTC/USDT", 101, MIDNIGHT) == []
    assert seen.trade("BTC/USDT", 105, after) == [("BTC/USDT", "trades", 3, MIDNIGHT, after)]
    assert seen.trade("BTC/USDT", 105, after) == []  # sent twice
    assert seen.trade("BTC/USDT", 106, after) == []


# Retention ----------------------------------------------------------------------------------------


def days(*sizes: int) -> list[Chunk]:
    return [Chunk("public_trades", MIDNIGHT + timedelta(days=i), s) for i, s in enumerate(sizes)]


def test_retention_is_off_until_the_owner_approves_it() -> None:
    rule = read_rule(CONFIG.read_text(encoding="utf-8"))
    assert (rule.max_gb, rule.keep_days, rule.on) == (0, 0, False)
    for off in (rule, Rule(1, 0), Rule(0, 1)):
        assert to_drop(days(9 * GB), off, MIDNIGHT + timedelta(days=900)) == []


def test_only_the_oldest_days_over_the_limit_and_never_a_young_one() -> None:
    held = days(GB, GB, GB, GB)
    late = MIDNIGHT + timedelta(days=100)
    assert to_drop(held, Rule(2, 7), late) == held[:2]
    assert to_drop(held, Rule(4, 7), late) == []
    assert to_drop(held, Rule(1, 7), MIDNIGHT + timedelta(days=8)) == held[:2]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[retention]\nmax_gb = 5",
        "[retention]\nmax_gb = 5\nkeep_days = 0.5",
        "[retention]\nmax_gb = -1\nkeep_days = 1",
        "[retention]\nmax_gb = true\nkeep_days = 1",
        "[retention]\nmax_gb = 1\nkeep_days = 1\nkeep_day = 3",
    ],
)
def test_a_mistyped_rule_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="must"):
        read_rule(text)
