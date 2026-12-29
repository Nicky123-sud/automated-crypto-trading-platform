"""The practice runs of ``risk/e2e`` (S7-09, #335): honest results, and nothing of them in use."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import riskengine

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "risk" / "e2e"))

from practice_cases import FAILED, NOT_RUN, PASSED, Cases  # noqa: E402


def test_a_case_that_never_ran_is_not_passed() -> None:
    cases = Cases(SimpleNamespace(failed=0), ["first", "second"])
    with cases.case("first"):
        pass
    assert cases.results == {"first": PASSED, "second": NOT_RUN}
    assert not cases.passed()
    assert "| second | NOT RUN |" in cases.table()
    with cases.case("second"):
        pass
    assert cases.passed()


def test_a_failed_check_or_an_early_end_fails_the_case() -> None:
    run = SimpleNamespace(failed=0)
    cases = Cases(run, ["check", "stopped", "after"])
    with cases.case("check"):
        run.failed += 1
    with pytest.raises(SystemExit), cases.case("stopped"):
        raise SystemExit("stopped")
    with cases.case("after"):
        pass
    assert cases.results == {"check": FAILED, "stopped": FAILED, "after": PASSED}
    assert not cases.passed()


def test_only_planned_cases_run_and_each_once() -> None:
    cases = Cases(SimpleNamespace(failed=0), ["one"])
    with pytest.raises(KeyError), cases.case("another"):
        pass
    with cases.case("one"):
        pass
    with pytest.raises(ValueError, match="twice"), cases.case("one"):
        pass
    assert not Cases(SimpleNamespace(failed=0), []).passed()


def test_nothing_in_use_can_load_the_test_strategy_or_the_open_gate() -> None:
    """The images install the packages only, and no service, image or compose file names them."""
    package = Path(riskengine.__file__).parent
    assert not list(package.rglob("practice_app*"))
    assert not list((ROOT / "engine").rglob("practice_loop*"))
    used = [
        *(ROOT / "infra").rglob("*.y*ml"),
        *(ROOT / "engine").rglob("Dockerfile*"),
        *(ROOT / "risk").glob("Dockerfile*"),
        *(ROOT / "config").glob("*"),
        *(ROOT / "scripts").glob("*.py"),
        *(p for p in (ROOT / "engine").rglob("*.py") if "tests" not in p.parts),
        *package.rglob("*.py"),
    ]
    assert len(used) > 50
    words = ("risk/e2e", "practice_app", "practice_loop", "PracticeLoop", "PRACTICE_BREAK")
    named = [
        (str(path.relative_to(ROOT)), word)
        for path in used
        if path.is_file()
        for word in words
        if word in path.read_text(encoding="utf-8", errors="ignore")
    ]
    # `afrikafx practice-test` alone starts these programs (S7-09 Part C): in containers of its own,
    # without a network, which engine/tests/test_practice_tool.py proves.
    assert named == [("scripts/afrikafx_practice.py", "risk/e2e")]
    # The images' last stage takes the installed packages, never the folder with these files.
    for dockerfile in (ROOT / "risk" / "Dockerfile", ROOT / "engine/practicefeed/Dockerfile"):
        runtime = dockerfile.read_text(encoding="utf-8").split(" AS runtime")[1]
        assert "COPY risk" not in runtime
