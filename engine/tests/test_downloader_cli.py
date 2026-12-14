"""The candle downloader CLI without network or database (TD-01, S1-08).

``fetch`` and ``psycopg.connect`` are replaced by fakes; archive parsing and checksum verification
are the real functions, fed with archives built here, so the CLI's flow is tested end to end.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine.downloader import __main__ as cli
from engine.downloader.binance_vision import ChecksumError, archive_url, daily_archive_url
from engine.downloader.store import Gap

ROW = "1704067200000,42283.58,42554.57,42261.02,42475.23,1271.68108,1704070799999,5,6,7,8,0"


def archive(*rows: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zipped:
        zipped.writestr("x.csv", "\n".join(rows) + "\n")
    return buffer.getvalue()


def checksum_for(data: bytes, url: str) -> bytes:
    return f"{hashlib.sha256(data).hexdigest()}  {url.rsplit('/', 1)[1]}\n".encode()


class FakeCursor:
    def __init__(self, stored: int | None) -> None:
        self.stored = stored
        self.executed: list[tuple[str, tuple[object, ...]]] = []

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[object, ...]) -> None:
        self.executed.append((sql, params))

    def fetchone(self) -> tuple[int] | None:
        return None if self.stored is None else (self.stored,)


class FakeConnection:
    def __init__(self, stored: int | None = 3) -> None:
        self.cursor_obj = FakeCursor(stored)

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def cursor(self) -> FakeCursor:
        return self.cursor_obj


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """Fakes for the network and the database; returns what the CLI did."""
    state: dict[str, Any] = {
        "archives": {},  # url -> bytes (absent: 404)
        "checksums": {},  # url -> bytes (absent: none published)
        "inserted": [],  # (pair, timeframe, number of candles)
        "gaps": [],
        "dsn": None,
        "conn": FakeConnection(),
    }

    def fake_fetch(url: str) -> bytes | None:
        source: dict[str, bytes] = (
            state["checksums"] if url.endswith(".CHECKSUM") else state["archives"]
        )
        return source.get(url.removesuffix(".CHECKSUM"))

    def fake_insert(conn: object, exchange: str, pair: str, tf: str, candles: list[Any]) -> int:
        assert exchange == "binance"
        state["inserted"].append((pair, tf, len(candles)))
        return len(candles)

    def fake_gaps(*args: object) -> list[Gap]:
        return list(state["gaps"])

    @contextmanager
    def fake_connect(dsn: str) -> Iterator[FakeConnection]:
        state["dsn"] = dsn
        yield state["conn"]

    monkeypatch.setattr(cli, "fetch", fake_fetch)
    monkeypatch.setattr(cli, "insert_candles", fake_insert)
    monkeypatch.setattr(cli, "find_gaps", fake_gaps)
    monkeypatch.setattr(psycopg, "connect", fake_connect)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:placeholder-pw@db:5432/x")
    yield state


def publish(state: dict[str, Any], pair: str, tf: str, year: int, month: int) -> str:
    url = archive_url(pair, tf, year, month)
    data = archive(ROW)
    state["archives"][url] = data
    state["checksums"][url] = checksum_for(data, url)
    return url


# Argument validation -----------------------------------------------------------------------------


@pytest.mark.parametrize("pair", ["SOL/USDT", "BTC/EUR", "bnb/usdt", "BNB/USDC"])
def test_unapproved_pairs_are_refused(pair: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        cli.main(["--pairs", pair, "--start", "2024-01", "--end", "2024-01"])
    assert raised.value.code == 2
    assert "A13, A30" in capsys.readouterr().err


def test_unsupported_timeframes_are_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        cli.main(["--timeframes", "15m", "--start", "2024-01", "--end", "2024-01"])
    assert raised.value.code == 2
    assert "timeframes must be within" in capsys.readouterr().err


def test_start_and_end_are_required() -> None:
    with pytest.raises(SystemExit):
        cli.main(["--start", "2024-01"])


def test_the_approved_pairs_include_bnb() -> None:
    assert cli.APPROVED_PAIRS == ("BTC/USDT", "ETH/USDT", "BNB/USDT")


def test_months_are_inclusive_and_cross_the_year() -> None:
    assert cli._months("2023-11", "2024-02") == [(2023, 11), (2023, 12), (2024, 1), (2024, 2)]
    assert cli._months("2024-05", "2024-05") == [(2024, 5)]
    assert cli._months("2024-06", "2024-05") == []


def test_the_dsn_drops_the_sqlalchemy_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    assert cli._dsn() == "postgresql://u:p@h/db"
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(SystemExit, match="DATABASE_URL is not set"):
        cli._dsn()


# The download flow -------------------------------------------------------------------------------


def test_a_run_downloads_verifies_inserts_and_reports(
    env: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for month in (11, 12):
        publish(env, "BNB/USDT", "1h", 2023, month)
    env["gaps"] = [Gap(datetime(2023, 11, 5, tzinfo=UTC), datetime(2023, 11, 5, 2, tzinfo=UTC), 3)]
    report = tmp_path / "reports" / "candles.md"
    code = cli.main(
        [
            "--pairs",
            "BNB/USDT",
            "--timeframes",
            "1h",
            "--start",
            "2023-11",
            "--end",
            "2023-12",
            "--report",
            str(report),
        ]
    )
    assert code == 0
    assert env["dsn"] == "postgresql://u:placeholder-pw@db:5432/x"
    assert env["inserted"] == [("BNB/USDT", "1h", 1), ("BNB/USDT", "1h", 1)]
    text = report.read_text(encoding="utf-8")
    assert "| BNB/USDT | 1h | 2 | 0 | 2 | 3 | 1 | 3 |" in text
    assert "- BNB/USDT 1h: 2023-11-05 00:00:00+00:00 to 2023-11-05 02:00:00+00:00 (3)" in text
    assert "Total rows inserted: 2" in text
    assert text in capsys.readouterr().out
    # The stored-row count covers exactly the requested months: [2023-11-01, 2024-01-01).
    ((_, params),) = env["conn"].cursor_obj.executed
    assert params[3:] == (datetime(2023, 11, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC))


def test_missing_archives_are_counted_not_fatal(
    env: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    publish(env, "BTC/USDT", "1d", 2024, 2)  # January is not published (404)
    env["conn"] = FakeConnection(stored=None)  # and the count query returns nothing
    assert (
        cli.main(
            ["--pairs", "BTC/USDT", "--timeframes", "1d", "--start", "2024-01", "--end", "2024-02"]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "| BTC/USDT | 1d | 1 | 1 | 1 | 0 | 0 | 0 |" in out
    assert "## Gaps\n\nNone." in out


def test_an_archive_without_a_checksum_stops_the_run(env: dict[str, Any]) -> None:
    url = publish(env, "ETH/USDT", "5m", 2024, 3)
    del env["checksums"][url]
    with pytest.raises(SystemExit, match="no checksum published"):
        cli.main(
            ["--pairs", "ETH/USDT", "--timeframes", "5m", "--start", "2024-03", "--end", "2024-03"]
        )
    assert env["inserted"] == []


def test_a_checksum_mismatch_stops_the_run_before_any_insert(env: dict[str, Any]) -> None:
    """The CLI does not retry a mismatched archive: it stops (fail closed). Transient HTTP
    errors are retried inside ``fetch`` (tested in test_binance_vision.py)."""
    url = publish(env, "BTC/USDT", "1m", 2024, 1)
    env["checksums"][url] = checksum_for(b"something else", url)
    with pytest.raises(ChecksumError):
        cli.main(
            ["--pairs", "BTC/USDT", "--timeframes", "1m", "--start", "2024-01", "--end", "2024-01"]
        )
    assert env["inserted"] == []


def test_defaults_cover_every_approved_pair_and_timeframe(env: dict[str, Any]) -> None:
    for pair in cli.APPROVED_PAIRS:
        for tf in ("1m", "5m", "1h", "1d"):
            publish(env, pair, tf, 2024, 1)
    assert cli.main(["--start", "2024-01", "--end", "2024-01"]) == 0
    assert len(env["inserted"]) == 12
    assert {pair for pair, _, _ in env["inserted"]} == set(cli.APPROVED_PAIRS)


def test_a_rerun_reports_zero_new_rows(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    publish(env, "ETH/USDT", "1d", 2024, 4)
    monkeypatch.setattr(cli, "insert_candles", lambda *a: 0)  # everything already stored
    assert (
        cli.main(
            ["--pairs", "ETH/USDT", "--timeframes", "1d", "--start", "2024-04", "--end", "2024-04"]
        )
        == 0
    )
    assert "Total rows inserted: 0" in capsys.readouterr().out


# TD-29 (#233): daily archives after the last month --------------------------------------------


def publish_day(state: dict[str, Any], pair: str, tf: str, day: date) -> str:
    url = daily_archive_url(pair, tf, day)
    data = archive(ROW)
    state["archives"][url] = data
    state["checksums"][url] = checksum_for(data, url)
    return url


def test_the_daily_url_follows_binance_visions_layout() -> None:
    assert daily_archive_url("BTC/USDT", "5m", date(2026, 12, 1)) == (
        "https://data.binance.vision/data/spot/daily/klines/BTCUSDT/5m/BTCUSDT-5m-2026-12-01.zip"
    )


def test_days_run_to_the_last_complete_utc_day() -> None:
    assert cli._days(date(2026, 12, 1), date(2026, 12, 4)) == [
        date(2026, 12, 1),
        date(2026, 12, 2),
        date(2026, 12, 3),
    ]
    assert cli._days(date(2026, 12, 1), date(2026, 12, 1)) == []  # today is not complete
    assert cli._days(date(2027, 1, 1), date(2026, 12, 20)) == []


def test_today_is_the_utc_date() -> None:
    assert cli._today() == datetime.now(tz=UTC).date()


def test_daily_archives_follow_the_months_and_extend_the_counted_range(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_today", lambda: date(2026, 12, 4))
    publish(env, "BTC/USDT", "5m", 2026, 11)
    for day in (1, 2):
        publish_day(env, "BTC/USDT", "5m", date(2026, 12, day))  # the 3rd is not published yet
    argv = ["--pairs", "BTC/USDT", "--timeframes", "5m", "--start", "2026-11", "--end", "2026-11"]
    assert cli.main([*argv, "--daily"]) == 0
    out = capsys.readouterr().out
    assert "and daily archives to 2026-12-03" in out
    assert "| BTC/USDT | 5m | 3 | 1 | 3 | 3 | 0 | 0 |" in out  # 1 month + 2 days; 1 day absent
    ((_, params),) = env["conn"].cursor_obj.executed
    assert params[3:] == (datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 12, 4, tzinfo=UTC))


def test_without_daily_no_daily_archive_is_read(env: dict[str, Any]) -> None:
    publish(env, "BTC/USDT", "5m", 2026, 11)
    publish_day(env, "BTC/USDT", "5m", date(2026, 12, 1))
    argv = ["--pairs", "BTC/USDT", "--timeframes", "5m", "--start", "2026-11", "--end", "2026-11"]
    assert cli.main(argv) == 0
    assert env["inserted"] == [("BTC/USDT", "5m", 1)]


def test_a_daily_checksum_mismatch_refuses_the_file_before_any_insert(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "_today", lambda: date(2026, 12, 2))
    url = publish_day(env, "ETH/USDT", "1h", date(2026, 12, 1))
    env["checksums"][url] = checksum_for(b"tampered", url)
    argv = ["--pairs", "ETH/USDT", "--timeframes", "1h", "--start", "2026-11", "--end", "2026-11"]
    with pytest.raises(ChecksumError):
        cli.main([*argv, "--daily"])
    assert env["inserted"] == []


def test_a_daily_rerun_inserts_nothing_twice(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_today", lambda: date(2026, 12, 2))
    publish_day(env, "BNB/USDT", "1d", date(2026, 12, 1))
    monkeypatch.setattr(cli, "insert_candles", lambda *a: 0)  # already stored
    argv = ["--pairs", "BNB/USDT", "--timeframes", "1d", "--start", "2026-11", "--end", "2026-11"]
    assert cli.main([*argv, "--daily"]) == 0
    assert "Total rows inserted: 0" in capsys.readouterr().out
