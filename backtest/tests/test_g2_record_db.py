"""S4-28: the command that records a walk-forward's verdicts, against PostgreSQL (migration 0051).

The report is the one the real runner writes (only Freqtrade is a stand-in), so this also holds the
database function and the report's format together.
"""

from __future__ import annotations

import io
import json
import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from backtest import g2_record
from backtest import walkforward_run as wfr
from backtest.store import LocalStore, Store
from sqlalchemy import create_engine, text
from test_walkforward_run import ENV, FakeFreqtrade, Recorded, argv, files, seams

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; these tests run in CI", allow_module_level=True)

__all__ = ["files"]  # the fixture
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "db" / "alembic.ini"


@pytest.fixture(scope="module", autouse=True)
def migrated() -> None:
    command.upgrade(Config(str(ALEMBIC_INI)), "head")


def as_role(role: str) -> str:
    return f"{URL}?options=-c%20role%3D{role}"


SETTINGS = {
    "DATABASE_URL": as_role("research_app"),
    "VERDICT_DATABASE_URL": as_role("verdict_app"),
}


def walked(files: dict[str, Path]) -> str:
    """A walk-forward, stored and catalogued as the command does it; its run id."""
    s = seams(files, FakeFreqtrade(), Recorded())
    s.record = None
    assert wfr.main(argv(files), ENV | SETTINGS, s) == 0
    return s.out.getvalue().split("run=")[1].strip()  # type: ignore[attr-defined, no-any-return]


def recorded(files: dict[str, Path], run: str, **settings: str) -> tuple[int, str]:
    out = io.StringIO()

    def store(env: object) -> Store:
        return LocalStore(files["store"])

    return g2_record.main(["--run", run], SETTINGS | settings, store, out), out.getvalue()


def test_the_runners_own_report_becomes_one_record_per_pair(files: dict[str, Path]) -> None:
    run = walked(files)
    code, said = recorded(files, run)
    assert code == 0
    engine = create_engine(URL or "")
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT g.pair, g.verdict, g.id::text, g.record_hash, g.strategy, g.timeframe,"
                " g.code_sha256, g.trades, g.expected_edge::text, g.report_sha256, r.verdict,"
                ' g.params_hash, g2_params_hash(\'{"every": "12"}\'),'
                ' g2_params_hash(\'{"every": "24"}\')'
                " FROM g2_records g JOIN research_runs r ON r.id = g.run_id WHERE r.id = :r"
            ),
            {"r": run},
        ).one()
    engine.dispose()
    report = json.loads(LocalStore(files["store"]).get(row[9]))
    seen = report["by_pair"]["BTC/USDT"]
    assert said == f"BTC/USDT {row[1]} record={row[2]} hash={row[3]}\n"  # and nothing private
    assert row[1] == seen["verdict"]["with_whole_run"]
    assert row[4:7] == ("trend_ema_rsi", "5m", report["tested"]["code_sha256"])
    assert (row[7], row[8]) == (
        seen["edge_before_costs"]["trades"],
        seen["edge_before_costs"]["average"],
    )
    newest = report["windows"][-1]["params"]["every"]
    assert row[11] == {"12": row[12], "24": row[13]}[newest]
    assert recorded(files, run) == (0, said)  # again: the same record


def test_what_it_cannot_do_it_refuses_without_showing_the_report(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    assert recorded(files, str(uuid.uuid4()))[0] == g2_record.REFUSED
    assert recorded(files, str(uuid.uuid4()), VERDICT_DATABASE_URL="")[0] == g2_record.REFUSED
    assert recorded(files, str(uuid.uuid4()), DATABASE_URL="nonsense")[0] == g2_record.REFUSED
    run = walked(files)
    code, said = recorded(files, run, VERDICT_DATABASE_URL=as_role("research_app"))
    assert (code, said) == (g2_record.FAILED, "")  # the research login cannot add a record
    err = capsys.readouterr().err
    assert "FAILED: permission denied for function g2_record_add" in err
    assert "nonsense" not in err and "by_pair" not in err and "options" not in err
