"""S5-02 (#75, A75): research only. No service imports ``ml``, no image holds its code, and ``ml``
itself uses no third-party package and reaches nothing that trades."""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLOSED_TO_ML = ("risk", "engine", "api", "db", "libs", "backtest", "scripts", "spikes")
ALLOWED_IN_ML = {"ml", "backtest", "tradecore"}


def imported(path: Path) -> set[str]:
    """The top package of everything a module imports, also by name through ``importlib``."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.add(node.module.split(".")[0])
        elif (
            isinstance(node, ast.Call)
            and ast.unparse(node.func).split(".")[-1] in {"import_module", "__import__"}
            and node.args
            and isinstance(node.args[0], ast.Constant)
        ):
            found.add(str(node.args[0].value).split(".")[0])
    return found


@pytest.mark.parametrize("folder", CLOSED_TO_ML)
def test_nothing_that_runs_imports_ml(folder: str) -> None:
    modules = [p for p in (ROOT / folder).rglob("*.py") if "node_modules" not in p.parts]
    assert modules, f"{folder} holds no Python: the folder moved"
    assert [str(p) for p in modules if "ml" in imported(p)] == []


@pytest.mark.parametrize(
    "line",
    [
        "import ml",
        "import ml.features as f",
        "from ml import features",
        "from ml.features import build",
        "import importlib\nimportlib.import_module('ml.features')",
        "__import__('ml')",
    ],
)
def test_the_check_sees_every_kind_of_import(tmp_path: Path, line: str) -> None:
    module = tmp_path / "service.py"
    module.write_text(line + "\n", encoding="utf-8")
    assert "ml" in imported(module)


def test_ml_uses_the_standard_library_and_two_of_our_packages_only() -> None:
    for path in (ROOT / "ml" / "src").rglob("*.py"):
        assert imported(path) <= ALLOWED_IN_ML | sys.stdlib_module_names, path
    project = tomllib.loads((ROOT / "ml" / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["dependencies"] == ["backtest", "tradecore"]


def test_no_package_of_a_service_depends_on_ml() -> None:
    for name in ("api", "risk", "backtest", "libs/tradecore"):
        project = tomllib.loads((ROOT / name / "pyproject.toml").read_text(encoding="utf-8"))
        assert "ml" not in project["project"]["dependencies"], name
    root = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "ml" not in root["project"]["dependencies"]
    assert "ml" in root["dependency-groups"]["dev"]


def test_no_image_holds_the_code_of_ml() -> None:
    files = [p for p in ROOT.rglob("Dockerfile*") if "node_modules" not in p.parts]
    lines = [line.split() for p in files for line in p.read_text(encoding="utf-8").splitlines()]
    copied = {word for line in lines if line[:1] == ["COPY"] for word in line[1:-1]}
    assert {c for c in copied if c.split("/")[0] == "ml"} == {"ml/pyproject.toml"}
    assert "." not in copied


def test_every_image_built_from_the_lock_file_copies_every_member() -> None:
    """``uv sync --locked`` stops if the definition of one workspace member is missing."""
    root = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    members = root["tool"]["uv"]["workspace"]["members"]
    assert "ml" in members
    checked = 0
    for path in (p for p in ROOT.rglob("Dockerfile*") if "node_modules" not in p.parts):
        text = path.read_text(encoding="utf-8")
        if not re.search(r"^RUN .*uv sync .*--locked", text, re.MULTILINE):
            continue
        checked += 1
        words = [line.split() for line in text.splitlines() if line.startswith("COPY ")]
        copied = {word for line in words for word in line[1:-1]}
        for member in members:
            assert {member, f"{member}/pyproject.toml"} & copied, f"{path} does not copy {member}"
    assert checked >= 5
