"""A0 (#219, ADR-014 and A60): no service can reach ``TestnetClient.place`` or ``amend_quantity``.

Freqtrade is the only order placer. ``engine/execution`` reads, reconciles and cancels entry
orders on a halt; its placing path exists for the S4-10 tests and the owner-authorised testnet
runs only. This test reads every first-party module's imports (AST, nothing is executed) and
fails if any module under ``risk/``, ``api/``, ``engine/strategy``, ``engine/marketfeed``,
``engine/recorder`` (or ``engine/user_data``, ``engine/guard``), or any service entry point (a
``__main__`` module, or the API and risk-service apps named in their Dockerfiles) can reach a
module that calls ``.place(`` or ``.amend_quantity(``, or that speaks to the exchange's order
endpoint itself.

The placing modules outside the tests are pinned: today only ``engine.execution.lifecycle``
(S4-10's place-at-most-once), and only test modules import it. A new placing path fails here and
needs a review against ADR-014. The M19 probe (``spikes/m19/stop_orders.py``) is a standalone
script outside every package: nothing imports it.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Mapping
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PACKAGES = {  # import name -> its directory
    "engine": REPO / "engine",
    "riskengine": REPO / "risk" / "src" / "riskengine",
    "tradeapi": REPO / "api" / "src" / "tradeapi",
    "tradecore": REPO / "libs" / "tradecore" / "src" / "tradecore",
    "backtest": REPO / "backtest" / "src" / "backtest",
}
PLACING_CALLS = frozenset({"place", "amend_quantity"})
ORDER_ENDPOINT = "/api/v3/order"
CLIENT = "engine.execution.client"  # defines the calls; it is the thing being guarded
GUARDED_ROOTS = (
    "riskengine",
    "tradeapi",
    "engine.strategy",
    "engine.marketfeed",
    "engine.recorder",
    "engine.user_data",
    "engine.guard",
)
DOCKER_ENTRY_POINTS = ("tradeapi.app", "riskengine.app")  # api/Dockerfile, risk/Dockerfile CMD
ALLOWED_PLACERS = frozenset({"engine.execution.lifecycle"})


def is_test_module(name: str) -> bool:
    parts = name.split(".")
    return "tests" in parts or "container_tests" in parts or parts[-1].startswith("test_")


def module_name(package: str, root: Path, path: Path) -> str:
    parts = path.relative_to(root).with_suffix("").parts
    name = ".".join((package, *parts))
    return name.removesuffix(".__init__")


def resolve(current: str, is_package: bool, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    base = current.split(".")
    base = base if is_package else base[:-1]
    base = base[: len(base) - (node.level - 1)]
    return ".".join([*base, node.module] if node.module else base)


def parents(name: str) -> list[str]:
    parts = name.split(".")
    return [".".join(parts[:i]) for i in range(1, len(parts) + 1)]


class Module:
    def __init__(self, name: str, path: Path) -> None:
        self.name = name
        tree = ast.parse(path.read_text(encoding="utf-8"))
        is_package = path.name == "__init__.py"
        self.imports: set[str] = set()
        self.places = False
        self.speaks_to_orders = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports.update(parents(alias.name))
            elif isinstance(node, ast.ImportFrom):
                target = resolve(name, is_package, node)
                self.imports.update(parents(target))
                self.imports.update(f"{target}.{alias.name}" for alias in node.names)
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in PLACING_CALLS
            ):
                self.places = True
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.speaks_to_orders |= ORDER_ENDPOINT in node.value

    @property
    def placer(self) -> bool:
        return self.name != CLIENT and (self.places or self.speaks_to_orders)


def load(packages: Mapping[str, Path]) -> dict[str, Module]:
    modules: dict[str, Module] = {}
    for package, root in packages.items():
        for path in sorted(root.rglob("*.py")):
            if ".venv" in path.parts or "__pycache__" in path.parts:
                continue
            name = module_name(package, root, path)
            modules[name] = Module(name, path)
    return modules


def reachable(modules: Mapping[str, Module], start: str) -> set[str]:
    seen: set[str] = set()
    todo = [start]
    while todo:
        current = todo.pop()
        if current in seen or current not in modules:
            continue
        seen.add(current)
        todo.extend(modules[current].imports)
    return seen


def roots(modules: Iterable[str]) -> list[str]:
    found = []
    for name in modules:
        if is_test_module(name):
            continue
        guarded = any(name == r or name.startswith(r + ".") for r in GUARDED_ROOTS)
        if guarded or name.endswith(".__main__") or name in DOCKER_ENTRY_POINTS:
            found.append(name)
    return sorted(found)


MODULES = load(PACKAGES)


def test_the_scan_sees_the_client_and_every_entry_point() -> None:
    assert CLIENT in MODULES
    assert {"tradeapi.app", "riskengine.app", "engine.strategy.base"} <= set(MODULES)
    mains = {m for m in MODULES if m.endswith(".__main__")}
    assert {"engine.recorder.__main__", "engine.marketfeed.__main__"} <= mains
    assert len(roots(MODULES)) > 50  # every module of the API and the risk service, at least


@pytest.mark.parametrize("root", roots(MODULES))
def test_no_service_module_can_reach_a_placing_path(root: str) -> None:
    placers = sorted(m for m in reachable(MODULES, root) if MODULES[m].placer)
    assert placers == [], f"{root} reaches {placers}"


def test_the_placing_modules_are_pinned_and_only_tests_import_them() -> None:
    placers = {m for m, mod in MODULES.items() if mod.placer and not is_test_module(m)}
    assert placers == ALLOWED_PLACERS
    importers = {
        m
        for m, mod in MODULES.items()
        if not is_test_module(m) and m not in placers and mod.imports & ALLOWED_PLACERS
    }
    assert importers == set()


def test_the_scan_flags_a_module_that_places(tmp_path: Path) -> None:
    """The detector itself: a service module that imports a placer, or places, is caught."""
    pkg = tmp_path / "svc"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "helper.py").write_text("def go(c):\n    return c.amend_quantity('p', 'x', 1)\n")
    (pkg / "worker.py").write_text("from . import helper\n", encoding="utf-8")
    (pkg / "direct.py").write_text("URL = 'https://h/api/v3/order'\n", encoding="utf-8")
    (pkg / "clean.py").write_text("import json\n", encoding="utf-8")
    scanned = load({"svc": pkg})
    assert sorted(m for m in reachable(scanned, "svc.worker") if scanned[m].placer) == [
        "svc.helper"
    ]
    assert scanned["svc.direct"].placer
    assert not any(scanned[m].placer for m in reachable(scanned, "svc.clean"))
