from pathlib import Path

from tradecore.nofloat import find_float_usage, main

SRC = Path(__file__).resolve().parents[1] / "src" / "tradecore"


def test_tradecore_source_has_no_floats() -> None:
    assert main([str(SRC)]) == 0


def test_detects_float_literal_call_annotation_and_math(tmp_path: Path) -> None:
    source = "import math\nx: float = float('1') + 0.5\n"
    problems = find_float_usage(source)
    assert len(problems) == 4
    bad = tmp_path / "bad.py"
    bad.write_text(source, encoding="utf-8")
    assert main([str(bad)]) == 1


def test_from_math_import_is_flagged() -> None:
    assert find_float_usage("from math import floor\n")
