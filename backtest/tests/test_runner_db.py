"""S3-04: the runner against PostgreSQL: candles from ``candles``, a report and a ``research_runs``
row in the catalog (S3-10). The Freqtrade step is a seam (Docker runs in the PR's local evidence).

Needs ``DATABASE_URL`` (an owner connection); CI's quality job provides it. Without it the module
skips, unless ``REQUIRE_DB=1``.
"""

from __future__ import annotations

import io
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from backtest import g1, run
from backtest.fills import Candle
from backtest.minutes import MINUTE, from_database
from backtest.store import LocalStore, StoreError
from backtest_synthetic import STEP, calibration_toml, candles, export, trade
from sqlalchemy import create_engine, text

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; runner database tests run in CI", allow_module_level=True)

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "db" / "alembic.ini"
# A period of its own, far from every other test's candles (the same rows on every run).
START = datetime(2031, 3, 1, tzinfo=UTC)
COUNT = 300


@pytest.fixture(scope="module", autouse=True)
def migrated() -> None:
    command.upgrade(Config(str(ALEMBIC_INI)), "head")


def plain(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


@pytest.fixture
def seeded() -> list[Candle]:
    assert URL is not None
    data = candles("BTC/USDT", COUNT, start=START)
    with psycopg.connect(plain(URL)) as conn, conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO candles (exchange, symbol, timeframe, open_time, open, high, low, close,"
            " volume) VALUES ('binance', 'BTC/USDT', '5m', %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT DO NOTHING",
            [(c.open_time, c.open, c.high, c.low, c.close, c.volume) for c in data],
        )
        cur.executemany(
            "INSERT INTO candles (exchange, symbol, timeframe, open_time, open, high, low, close,"
            " volume) VALUES ('binance', 'BTC/USDT', '1m', %s, %s, %s, %s, %s, 10)"
            " ON CONFLICT DO NOTHING",
            [
                (c.open_time + i * MINUTE, c.open, c.high, c.low, c.close)
                for c in data
                for i in range(5)
            ],
        )
        conn.commit()
    return data


def test_a_run_reads_candles_and_records_its_report(seeded: list[Candle], tmp_path: Path) -> None:
    assert URL is not None
    calibration = tmp_path / "costs.toml"
    calibration.write_text(calibration_toml())
    strategy = tmp_path / "s.py"
    strategy.write_text("class SignalWithStop: pass\n")
    entry = seeded[61]
    trades = [trade("BTC/USDT", START + 60 * STEP, START + 80 * STEP, str(entry.high), "1")]
    out = io.StringIO()
    seams = run.Seams(
        backtest=lambda *_: export("SignalWithStop", trades),
        store=lambda env: LocalStore(tmp_path / "store"),
        out=out,
    )
    (tmp_path / "store").mkdir()
    env = {"DATABASE_URL": URL, "BACKTEST_CODE_COMMIT": "e" * 40}
    args = [
        "--strategy",
        "SignalWithStop",
        "--strategy-file",
        str(strategy),
        "--from",
        START.isoformat(),
        "--to",
        (START + COUNT * STEP).isoformat(),
        "--pairs",
        "BTC/USDT",
        "--calibration",
        str(calibration),
    ]
    assert run.main(args, env, seams) == 0, out.getvalue()
    run_id = out.getvalue().split("run=")[1].strip()
    engine = create_engine(URL)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT strategy, run_kind, pairs, verdict, metrics, a.kind, a.code_commit"
                " FROM research_runs r JOIN research_artifacts a ON a.sha256 = r.artifact_sha256"
                " WHERE r.id = :id"
            ),
            {"id": run_id},
        ).one()
    engine.dispose()
    assert row[0] == "signal_with_stop" and row[1] == "backtest" and row[2] == ["BTC/USDT"]
    assert row[3] == "fail" and row[5] == "report" and row[6] == "e" * 40  # the G1 verdict
    assert {k for k in row[4] if k.startswith("g1_")} == {f"g1_{c}" for c in g1.CRITERIA}
    assert all(isinstance(v, str) for v in row[4].values())  # Decimal strings only
    assert row[4]["g1rule_sideways"] == "proposed"  # B1: provisional until #223 is decided


def test_a_gap_in_the_database_refuses(seeded: list[Candle], tmp_path: Path) -> None:
    assert URL is not None
    calibration = tmp_path / "costs.toml"
    calibration.write_text(calibration_toml())
    strategy = tmp_path / "s.py"
    strategy.write_text("x")
    later = START + COUNT * STEP + timedelta(days=30)  # no candles there at all
    args = [
        "--strategy",
        "SignalWithStop",
        "--strategy-file",
        str(strategy),
        "--from",
        later.isoformat(),
        "--to",
        (later + timedelta(days=1)).isoformat(),
        "--pairs",
        "BTC/USDT",
        "--calibration",
        str(calibration),
    ]
    env = {"DATABASE_URL": URL, "BACKTEST_CODE_COMMIT": "e" * 40}
    seams = run.Seams(store=lambda env: LocalStore(tmp_path), out=io.StringIO())
    assert run.main(args, env, seams) == run.REFUSED


def test_without_a_database_url_the_run_is_refused(tmp_path: Path) -> None:
    loader = run._load_from_database({})
    with pytest.raises(ValueError, match="DATABASE_URL"):
        loader(["BTC/USDT"], "5m", START, START + STEP)
    recorder = run._record_in_database({})
    with pytest.raises(StoreError, match="DATABASE_URL"):
        recorder(LocalStore(tmp_path), b"{}", b"", None, "x")  # type: ignore[arg-type]


def test_the_one_minute_candles_are_read_counted_and_hashed(seeded: list[Candle]) -> None:
    """TD-46: the digest covers every row, a missing minute is counted, and nothing outside the
    period is used."""
    assert URL is not None
    end = START + COUNT * STEP
    hole = START + 100 * MINUTE
    with psycopg.connect(plain(URL)) as conn:
        whole = from_database(conn, ["BTC/USDT"], START, end)
        assert whole.missing == {"BTC/USDT": 0}
        at = whole.opening("BTC/USDT", hole)
        assert at is not None and at.volume == 10 and at.atr is not None and at.atr > 0
        # The last minute of the period is there; the next one, and the history before it, are not.
        assert whole.opening("BTC/USDT", end - MINUTE) is not None
        assert whole.opening("BTC/USDT", end) is None
        first = whole.opening("BTC/USDT", START)
        assert first is not None and first.atr is None
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM candles WHERE symbol = 'BTC/USDT' AND timeframe = '1m'"
                " AND open_time = %s",
                (hole,),
            )
        holed = from_database(conn, ["BTC/USDT"], START, end)
        assert holed.missing == {"BTC/USDT": 1} and holed.opening("BTC/USDT", hole) is None
        assert holed.digests != whole.digests
        with pytest.raises(ValueError, match="no 1m candles for ETH/USDT"):
            from_database(conn, ["ETH/USDT"], START, end)
        conn.rollback()
