"""TD-11: prices pushed to the dashboard are display-only (owner, 8 Dec 2026).

The price relay (``engine/marketfeed``) writes ``prices:last:<SYMBOL>`` and publishes on
``prices.<SYMBOL>``; the API's market module reads them for ``GET /api/v1/prices`` and
``WS /api/v1/ws/prices``. Nothing else may touch them: no order, risk, sizing, strategy or
financial-library code reads the price stream, so a WebSocket price update can never authorise or
trigger a trade. These tests fail if any other source file names the keys or channels, or if the
trading code imports the market module or a Redis client.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRICE_STREAM = re.compile(r"prices:last|[\"']prices\.|prices\.\*|/ws/prices")
ALLOWED = {
    "engine/marketfeed/__main__.py",  # the relay: writes
    "engine/marketfeed/binance_public.py",  # the relay: writes
    "api/src/tradeapi/market/routes.py",  # GET /api/v1/prices: reads for display
    "api/src/tradeapi/market/ws.py",  # WS /api/v1/ws/prices: relays for display
    # TD-13: the label table. It names the endpoints in its docstring only; it holds no Redis key,
    # channel or client (the import test below would also fail if trading code imported it).
    "api/src/tradeapi/market/sources.py",
    # S2-11: the CI end-to-end seed stands in for the relay (writes simulated prices, runs only in
    # the e2e job's throwaway stack). It is not trading code: the import test below still covers
    # every trading folder.
    ".github/scripts/e2e_seed.py",
}
TRADING_CODE = ["engine/strategy", "engine/guard", "libs/tradecore/src", "backtest/src", "risk"]
FORBIDDEN_IMPORTS = ("tradeapi.market", "redis", "engine.marketfeed", "websockets")


def _sources() -> list[Path]:
    skip = {".venv", "node_modules", ".next", "tests", "__pycache__", "container_tests"}
    return [
        p
        for p in ROOT.rglob("*.py")
        if not skip.intersection(p.relative_to(ROOT).parts) and not p.name.startswith("test_")
    ]


def test_only_the_relay_and_the_display_endpoints_touch_the_price_stream() -> None:
    touching = {
        p.relative_to(ROOT).as_posix()
        for p in _sources()
        if PRICE_STREAM.search(p.read_text(encoding="utf-8", errors="replace"))
    }
    assert touching == ALLOWED


def _forbidden_imports(path: Path) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        found += [name for name in names if name.startswith(FORBIDDEN_IMPORTS)]
    return found


@pytest.mark.parametrize("folder", TRADING_CODE)
def test_trading_code_cannot_read_the_price_stream(folder: str) -> None:
    base = ROOT / folder
    if not base.exists():
        pytest.skip(f"{folder} does not exist yet")
    for path in base.rglob("*.py"):
        assert not _forbidden_imports(path), f"{path}: imports {_forbidden_imports(path)}"


def test_the_e2e_seed_is_allowed_by_its_exact_path_only() -> None:
    """S2-11 (owner, 15 Dec 2026): one file, never a folder or a pattern; outside the code trees."""
    outside_code = {p for p in ALLOWED if not p.startswith(("engine/", "api/"))}
    assert outside_code == {".github/scripts/e2e_seed.py"}
    for entry in ALLOWED:
        assert not set("*?[]").intersection(entry), entry
        assert entry.endswith(".py") and (ROOT / entry).is_file(), entry


@pytest.mark.parametrize(
    "line",
    [
        "import redis",
        "from redis.asyncio import Redis",
        "from tradeapi.market import routes",
        "import engine.marketfeed",
        "import websockets",
    ],
)
def test_the_import_check_still_catches_each_forbidden_import(tmp_path: Path, line: str) -> None:
    module = tmp_path / "strategy.py"
    module.write_text(f"{line}\n", encoding="utf-8")
    assert _forbidden_imports(module)


def test_the_import_check_passes_a_clean_module(tmp_path: Path) -> None:
    module = tmp_path / "strategy.py"
    module.write_text("from decimal import Decimal\nimport json\n", encoding="utf-8")
    assert _forbidden_imports(module) == []
