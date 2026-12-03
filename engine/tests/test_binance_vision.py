import hashlib
import io
import urllib.error
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from unittest import mock

import pytest

from engine.downloader import binance_vision as bv

ROW_MS = "1704067200000,42283.58,42554.57,42261.02,42475.23,1271.68108,1704070799999,5,6,7,8,0"
ROW_US = "1735689600000000,93576.00,93610.93,93537.50,93610.93,8.21827,1735689659999999,1,2,3,4,0"


def make_zip(*rows: str, header: bool = False) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        lines = (["open_time,open,high,low,close,volume,a,b,c,d,e,f"] if header else []) + list(
            rows
        )
        archive.writestr("x.csv", "\n".join(lines) + "\n")
    return buffer.getvalue()


def test_archive_url() -> None:
    assert bv.archive_url("BTC/USDT", "1m", 2024, 1) == (
        "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2024-01.zip"
    )


def test_parse_milliseconds_and_microseconds_with_header() -> None:
    candles = bv.parse_klines_zip(make_zip(ROW_MS, ROW_US, header=True))
    assert candles[0].open_time == datetime(2024, 1, 1, tzinfo=UTC)
    assert candles[0].close == Decimal("42475.23")
    assert candles[1].open_time == datetime(2025, 1, 1, tzinfo=UTC)
    assert candles[1].volume == Decimal("8.21827")


def test_checksum_ok_and_mismatch() -> None:
    data = make_zip(ROW_MS)
    good = f"{hashlib.sha256(data).hexdigest()}  BTCUSDT-1m-2024-01.zip\n".encode()
    bv.verify_checksum(data, good, "BTCUSDT-1m-2024-01.zip")
    with pytest.raises(bv.ChecksumError):
        bv.verify_checksum(data + b"x", good, "BTCUSDT-1m-2024-01.zip")
    with pytest.raises(bv.ChecksumError):
        bv.verify_checksum(data, good, "OTHER.zip")
    with pytest.raises(bv.ChecksumError):
        bv.verify_checksum(data, b"", "BTCUSDT-1m-2024-01.zip")


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x", code, "err", {}, None)  # type: ignore[arg-type]


def test_fetch_retries_then_succeeds() -> None:
    effects: list[Any] = [http_error(503), urllib.error.URLError("reset"), FakeResponse(b"ok")]
    with (
        mock.patch("urllib.request.urlopen", side_effect=effects),
        mock.patch("time.sleep") as sleep,
    ):
        assert bv.fetch("https://x", backoff=1) == b"ok"
    assert [c.args[0] for c in sleep.call_args_list] == [1, 2]


def test_fetch_404_is_none_and_4xx_raises() -> None:
    with mock.patch("urllib.request.urlopen", side_effect=http_error(404)):
        assert bv.fetch("https://x") is None
    with (
        mock.patch("urllib.request.urlopen", side_effect=http_error(403)),
        pytest.raises(urllib.error.HTTPError),
    ):
        bv.fetch("https://x")


def test_fetch_gives_up_after_attempts() -> None:
    with (
        mock.patch("urllib.request.urlopen", side_effect=TimeoutError()),
        mock.patch("time.sleep"),
        pytest.raises(TimeoutError),
    ):
        bv.fetch("https://x", attempts=3)


def test_fetch_rate_limit_is_retried() -> None:
    effects: list[Any] = [http_error(429), FakeResponse(b"ok")]
    with mock.patch("urllib.request.urlopen", side_effect=effects), mock.patch("time.sleep"):
        assert bv.fetch("https://x") == b"ok"


def test_fetch_refuses_non_https() -> None:
    with pytest.raises(ValueError, match="https"):
        bv.fetch("http://x")
