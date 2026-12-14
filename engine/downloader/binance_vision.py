"""Public Binance spot kline archives from data.binance.vision (S1-08). No API key.

Monthly zip files, and daily zip files for the days after the last complete month (TD-29, #233),
are verified against their published SHA-256 checksum before parsing.
Timestamps are milliseconds until 2024 and microseconds from 2025; both are handled.
"""

from __future__ import annotations

import csv
import hashlib
import io
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

__all__ = [
    "BASE_URL",
    "DAILY_BASE_URL",
    "Candle",
    "ChecksumError",
    "archive_url",
    "daily_archive_url",
    "fetch",
    "parse_klines_zip",
    "verify_checksum",
]

BASE_URL = "https://data.binance.vision/data/spot/monthly/klines"
DAILY_BASE_URL = "https://data.binance.vision/data/spot/daily/klines"
_MICROSECOND_THRESHOLD = 10**14  # ms timestamps are ~1.7e12, us timestamps ~1.7e15


class ChecksumError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Candle:
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


def exchange_symbol(pair: str) -> str:
    return pair.replace("/", "")


def archive_url(pair: str, timeframe: str, year: int, month: int) -> str:
    symbol = exchange_symbol(pair)
    return f"{BASE_URL}/{symbol}/{timeframe}/{symbol}-{timeframe}-{year:04d}-{month:02d}.zip"


def daily_archive_url(pair: str, timeframe: str, day: date) -> str:
    """TD-29: one UTC day's archive, for the days after the last complete month."""
    symbol = exchange_symbol(pair)
    return f"{DAILY_BASE_URL}/{symbol}/{timeframe}/{symbol}-{timeframe}-{day.isoformat()}.zip"


def fetch(url: str, *, attempts: int = 5, timeout: float = 60, backoff: float = 2) -> bytes | None:
    """GET with retries and exponential backoff. Returns None for 404 (not published yet)."""
    if not url.startswith("https://"):
        raise ValueError("only https URLs are allowed")
    delay = backoff
    for attempt in range(1, attempts + 1):
        try:
            # https only, checked above (B310 is about file: and custom schemes)
            with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310  # nosec B310
                data: bytes = response.read()
                return data
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt == attempts or (exc.code < 500 and exc.code != 429):
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts:
                raise
        time.sleep(delay)
        delay *= 2
    return None  # pragma: no cover - loop always returns or raises


def verify_checksum(data: bytes, checksum_file: bytes, filename: str) -> None:
    parts = checksum_file.decode("ascii").split()
    expected = parts[0] if parts else ""
    if len(parts) < 2 or not parts[1].endswith(filename):
        raise ChecksumError(f"checksum file does not name {filename}")
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ChecksumError(f"{filename}: sha256 {actual} != published {expected}")


def _timestamp(raw: str) -> datetime:
    value = int(raw)
    seconds, micros = (
        divmod(value, 1_000_000)
        if value >= _MICROSECOND_THRESHOLD
        else divmod(value * 1000, 1_000_000)
    )
    return datetime.fromtimestamp(seconds, tz=UTC).replace(microsecond=micros)


def parse_klines_zip(data: bytes) -> list[Candle]:
    candles: list[Candle] = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            with archive.open(name) as handle:
                reader = csv.reader(io.TextIOWrapper(handle, encoding="ascii"))
                for row in reader:
                    if not row or not row[0].isdigit():
                        continue  # header row present in some files
                    candles.append(
                        Candle(
                            open_time=_timestamp(row[0]),
                            open=Decimal(row[1]),
                            high=Decimal(row[2]),
                            low=Decimal(row[3]),
                            close=Decimal(row[4]),
                            volume=Decimal(row[5]),
                        )
                    )
    return candles
