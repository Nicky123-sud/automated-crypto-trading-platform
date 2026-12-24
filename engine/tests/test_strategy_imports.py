"""Import guard (S3-01): strategy code never imports a network, process or exchange-side module.

Modules are parsed, never imported. ``engine/strategy/container_tests`` is excluded: it is test
code that drives Freqtrade inside its image and is never loaded as a strategy.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from engine.strategy.guards import (
    BANNED_MODULES,
    BANNED_PREFIXES,
    BASE_PUBLIC_NAMES,
    SANCTIONED_IMPORTS,
    banned_imports,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SCANNED = [REPO_ROOT / "engine" / "user_data" / "strategies", REPO_ROOT / "engine" / "strategy"]
EXCLUDED = REPO_ROOT / "engine" / "strategy" / "container_tests"


def strategy_modules() -> list[Path]:
    files = [f for root in SCANNED for f in sorted(root.rglob("*.py"))]
    return [f for f in files if EXCLUDED not in f.parents]


def test_the_scan_covers_the_base_and_the_strategies() -> None:
    names = {f.name for f in strategy_modules()}
    assert {"base.py", "risk_client.py", "guards.py", "no_signal_strategy.py"} <= names


@pytest.mark.parametrize("path", strategy_modules(), ids=lambda p: p.name)
def test_strategy_modules_import_nothing_banned(path: Path) -> None:
    allowed = SANCTIONED_IMPORTS.get(path.relative_to(REPO_ROOT).as_posix(), frozenset())
    assert banned_imports(path.read_text(encoding="utf-8"), str(path), sanctioned=allowed) == []


@pytest.mark.parametrize("module", sorted(BANNED_MODULES))
def test_each_banned_module_is_caught(module: str) -> None:
    for source in (f"import {module}", f"import {module}.sub as x", f"from {module} import thing"):
        assert banned_imports(source) != [], source


@pytest.mark.parametrize("prefix", BANNED_PREFIXES)
def test_each_banned_freqtrade_area_is_caught(prefix: str) -> None:
    for source in (f"import {prefix}", f"from {prefix} import Something", f"import {prefix}.x"):
        assert banned_imports(source) != [], source


@pytest.mark.parametrize(
    "source",
    [
        "from freqtrade import exchange",
        "from freqtrade import rpc, strategy",
        "__import__('ccxt')",
        "import importlib\nimportlib.import_module('requests')",
        "from importlib import import_module\nimport_module('socket')",
        # Trade is allowed only for type hints; at run time it is refused.
        "from freqtrade.persistence import Trade",
        "if TYPE_CHECKING:\n    from freqtrade.persistence import Order",
        "if TYPE_CHECKING:\n    from freqtrade.persistence import Trade, Order",
    ],
)
def test_indirect_and_runtime_forms_are_caught(source: str) -> None:
    assert banned_imports(source) != []


@pytest.mark.parametrize(
    "source",
    [
        "from freqtrade.strategy import IStrategy",
        "from freqtrade.enums import RunMode",
        "import pandas as pd",
        "from decimal import Decimal",
        "if TYPE_CHECKING:\n    from freqtrade.persistence import Trade",
        "import typing\nif typing.TYPE_CHECKING:\n    from freqtrade.persistence import Trade",
        "from .risk_client import EntryRequest",
        "import httpxlike",  # a different module that merely shares a prefix
    ],
)
def test_allowed_imports_pass(source: str) -> None:
    assert banned_imports(source) == []


# S4-09: the one sanctioned network path -----------------------------------------------------------


def test_the_sanctioned_imports_are_exactly_the_risk_client_and_its_caller() -> None:
    assert {
        "engine/strategy/risk_http.py": frozenset({"urllib"}),
        "engine/strategy/base.py": frozenset(
            {"engine.strategy.risk_http", "freqtrade.persistence"}
        ),
    } == SANCTIONED_IMPORTS
    for name in SANCTIONED_IMPORTS:
        assert (REPO_ROOT / name).is_file(), name


@pytest.mark.parametrize(
    "source",
    [
        "from engine.strategy.risk_http import urllib_transport",
        "from engine.strategy import risk_http",
        "import engine.strategy.risk_http",
    ],
)
def test_a_strategy_cannot_import_the_risk_client(source: str) -> None:
    assert banned_imports(source) != []


def test_a_sanction_covers_only_its_own_modules() -> None:
    risk = SANCTIONED_IMPORTS["engine/strategy/risk_http.py"]
    assert banned_imports("import urllib.request", sanctioned=risk) == []
    for source in ("import socket", "import http.client", "import requests"):
        assert banned_imports(source, sanctioned=risk) != [], source
    assert banned_imports("import urllib.request") != []  # every other file


# S4-09 G1: from the base, only its public names --------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        "from engine.strategy.base import HttpRiskClient",
        "from engine.strategy.base import urllib_transport",
        "from engine.strategy.base import risk_http",
        "from engine.strategy.base import TradeSignalStrategy, HttpRiskClient",
        "from engine.strategy.base import os",
        "from engine.strategy.base import *",
        "import engine.strategy.base",
        "import engine.strategy.base as base",
        "from engine.strategy import base",
        "import engine.strategy.base.x",
    ],
)
def test_a_strategy_cannot_reach_the_risk_client_through_the_base(source: str) -> None:
    assert banned_imports(source) != [], source


@pytest.mark.parametrize("name", sorted(BASE_PUBLIC_NAMES))
def test_the_base_public_names_pass(name: str) -> None:
    assert banned_imports(f"from engine.strategy.base import {name}") == []
    assert banned_imports(f"from engine.strategy.base import {name} as alias") == []


def test_the_public_names_are_exactly_the_bases_exports() -> None:
    """The allowlist is the base's ``__all__`` (read from source; the base imports Freqtrade)."""
    import ast  # noqa: PLC0415

    tree = ast.parse((REPO_ROOT / "engine" / "strategy" / "base.py").read_text(encoding="utf-8"))
    exported = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
    )
    assert frozenset(exported) == BASE_PUBLIC_NAMES


def test_the_base_imports_the_risk_client_inside_a_function_only() -> None:
    """``risk_http`` is never a module attribute of the base (G1)."""
    import ast  # noqa: PLC0415

    tree = ast.parse((REPO_ROOT / "engine" / "strategy" / "base.py").read_text(encoding="utf-8"))
    for node in tree.body:  # module level only
        if isinstance(node, ast.ImportFrom):
            assert node.module != "engine.strategy.risk_http"
        if isinstance(node, ast.Import):
            assert all(a.name != "engine.strategy.risk_http" for a in node.names)
