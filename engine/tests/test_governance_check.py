"""Issue #29: governance_check output is unchanged after renaming its detector table."""

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "governance_check.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("governance_check", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _repo_with(tmp_path: Path, name: str, text: str) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)  # noqa: S603, S607 - fixed git argv in a temp repo
    (tmp_path / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", name], check=True)  # noqa: S603, S607 - fixed git argv in a temp repo


def test_planted_fake_key_reports_label_and_path_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = "AKIA" + "Z" * 16  # built at run time so this file holds no key-shaped literal
    _repo_with(tmp_path, "notes.txt", f"value {fake}\n")
    monkeypatch.chdir(tmp_path)
    module = _load()
    monkeypatch.setattr(module, "REQUIRED", [])
    assert module.main() == 1
    out = capsys.readouterr().out
    assert "::error::possible aws_access_key in notes.txt" in out
    assert fake not in out


def test_clean_repository_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _repo_with(tmp_path, "notes.txt", "nothing sensitive\n")
    monkeypatch.chdir(tmp_path)
    module = _load()
    monkeypatch.setattr(module, "REQUIRED", [])
    assert module.main() == 0
    assert "checked 1 tracked files; 0 problem(s)" in capsys.readouterr().out


@pytest.mark.parametrize(
    "path",
    ["results/run.json", "backtest/results/summary.csv", "models/xgb.bin", "strategy.params.json"],
)
def test_planted_research_output_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], path: str
) -> None:
    """S3-10 (A32): results, models and tuned parameters never enter the public repository."""
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    _repo_with(tmp_path, path, "planted\n")
    monkeypatch.chdir(tmp_path)
    module = _load()
    monkeypatch.setattr(module, "REQUIRED", [])
    assert module.main() == 1
    assert f"research output tracked (keep it in the research store, A32): {path}" in (
        capsys.readouterr().out
    )


@pytest.mark.parametrize("path", ["docs/results-of-review.md", "backtest/src/params.py"])
def test_similar_names_are_not_research_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    _repo_with(tmp_path, path, "fine\n")
    monkeypatch.chdir(tmp_path)
    module = _load()
    monkeypatch.setattr(module, "REQUIRED", [])
    assert module.main() == 0
