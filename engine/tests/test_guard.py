import json
from pathlib import Path
from typing import Any

import pytest

from engine.downloader.__main__ import APPROVED_PAIRS as DOWNLOADER_PAIRS
from engine.guard.validate_config import APPROVED_PAIRS as GUARD_PAIRS
from engine.guard.validate_config import main, problems
from engine.recorder.session import APPROVED_PAIRS as RECORDER_PAIRS

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = REPO_ROOT / "engine" / "config" / "config.dry-run.json"


def load() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(CONFIG.read_text(encoding="utf-8"))
    return data


def test_repository_config_passes() -> None:
    assert problems(load()) == []
    assert main([str(CONFIG)]) == 0


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"dry_run": False}, "dry_run"),
        ({"dry_run": "true"}, "dry_run"),
        ({"force_entry_enable": True}, "force_entry_enable"),
        ({"position_adjustment_enable": True}, "position_adjustment_enable"),
        ({"position_adjustment_enable": None}, "position_adjustment_enable"),
        ({"trading_mode": "futures"}, "trading_mode"),
        ({"margin_mode": "isolated"}, "margin_mode"),
        ({"order_types": {"exit": "market"}}, "order_types"),  # TD-04
        ({"order_types": {}}, "order_types"),
        ({"order_time_in_force": {"entry": "GTC"}}, "order_time_in_force"),
        ({"unfilledtimeout": {"exit": 600}}, "unfilledtimeout"),
        ({"unfilledtimeout": None}, "unfilledtimeout"),
        ({"use_exit_signal": False}, "use_exit_signal"),  # #122
        ({"use_exit_signal": None}, "use_exit_signal"),
        ({"exit_profit_only": True}, "exit_profit_only"),
        ({"exit_profit_only": "false"}, "exit_profit_only"),
    ],
)
def test_refuses_unsafe_top_level(change: dict[str, Any], reason: str) -> None:
    config = {**load(), **change}
    found = problems(config)
    assert any(reason in p for p in found)


def test_dry_run_missing_is_refused() -> None:
    config = load()
    del config["dry_run"]
    assert problems(config)


@pytest.mark.parametrize("field", ["key", "secret", "password", "uid", "private_key"])
def test_refuses_credentials(field: str) -> None:
    config = load()
    config["exchange"][field] = "not-empty"
    assert any(field in p for p in problems(config))


@pytest.mark.parametrize("pairs", [[], ["BTC/USDT", "SOL/USDT"], ["BTC/USDC"]])
def test_refuses_unapproved_pairs(pairs: list[str]) -> None:
    config = load()
    config["exchange"]["pair_whitelist"] = pairs
    assert any("pair_whitelist" in p for p in problems(config))


def test_missing_exchange_section() -> None:
    config = load()
    del config["exchange"]
    assert problems(config) == ["exchange section is missing"]


def test_main_refuses_live_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "live.json"
    path.write_text(json.dumps({**load(), "dry_run": False}), encoding="utf-8")
    assert main([str(path)]) == 1
    assert "REFUSED: dry_run must be exactly true" in capsys.readouterr().err


@pytest.mark.parametrize("content", ["not json", "[1, 2]"])
def test_main_refuses_bad_files(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    assert main([str(path)]) == 1


def test_main_usage_and_missing_file(tmp_path: Path) -> None:
    assert main([]) == 1
    assert main([str(tmp_path / "missing.json")]) == 1


def test_position_adjustment_missing_is_refused() -> None:
    config = load()
    del config["position_adjustment_enable"]
    assert any("position_adjustment_enable" in p for p in problems(config))


def test_bnb_usdt_is_an_approved_pair() -> None:
    # A30 (ADR-013): BNB/USDT was added to the approved pairs on 5 Dec 2026.
    config = load()
    config["exchange"]["pair_whitelist"] = ["BNB/USDT"]
    assert problems(config) == []


def test_all_pair_allowlists_are_identical() -> None:
    # One approved set (A13, A30) in four places; a drift in any of them fails here.
    expected = {"BTC/USDT", "ETH/USDT", "BNB/USDT"}
    assert set(GUARD_PAIRS) == expected
    assert set(DOWNLOADER_PAIRS) == expected
    assert set(RECORDER_PAIRS) == expected
    assert set(load()["exchange"]["pair_whitelist"]) == expected


@pytest.mark.parametrize("pair", ["BNB/USDC", "BNB/BTC", "BNBUSDT", "bnb/usdt"])
def test_near_miss_bnb_pairs_are_refused(pair: str) -> None:
    config = load()
    config["exchange"]["pair_whitelist"] = [pair]
    assert any("pair_whitelist" in p for p in problems(config))
