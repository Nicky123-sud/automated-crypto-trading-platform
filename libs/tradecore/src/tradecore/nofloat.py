"""AST check that bans floats in financial code (NEW-6).

Flags float literals, calls to ``float(...)``, the ``float`` annotation and ``math``-module use.
Run: ``python -m tradecore.nofloat <paths...>``; exit code 1 when anything is found.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

__all__ = ["find_float_usage", "main"]


def find_float_usage(source: str, filename: str = "<string>") -> list[str]:
    problems: list[str] = []
    for node in ast.walk(ast.parse(source, filename=filename)):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            problems.append(f"{filename}:{line}: float literal {node.value!r}")
        elif isinstance(node, ast.Name) and node.id == "float":
            problems.append(f"{filename}:{line}: use of 'float'")
        elif isinstance(node, ast.Import | ast.ImportFrom):
            names = [a.name for a in node.names]
            module = node.module if isinstance(node, ast.ImportFrom) else None
            if module == "math" or "math" in names:
                problems.append(f"{filename}:{line}: 'math' works in floats; use Decimal")
    return problems


# This checker must name ``float`` to detect it, so it is the one file it does not scan.
_SELF = Path(__file__).resolve()


def _python_files(paths: Iterable[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        files.extend(sorted(path.rglob("*.py")) if path.is_dir() else [path])
    return [f for f in files if f.resolve() != _SELF]


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    problems: list[str] = []
    for file in _python_files(args):
        problems.extend(find_float_usage(file.read_text(encoding="utf-8"), str(file)))
    for problem in problems:
        sys.stderr.write(problem + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
