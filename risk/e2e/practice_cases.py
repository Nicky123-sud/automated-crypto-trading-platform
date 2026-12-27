"""The recorded result of every planned case of a practice run (S7-09, #335).

A case that was never reached stays ``NOT RUN`` and fails the run: it is never shown as passed.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Final, Protocol

PASSED: Final = "PASS"
FAILED: Final = "FAIL"
NOT_RUN: Final = "NOT RUN"


class Counted(Protocol):
    failed: int  # checks failed so far


class Cases:
    def __init__(self, run: Counted, names: Iterable[str]) -> None:
        self.run = run
        self.results = dict.fromkeys(names, NOT_RUN)

    @contextmanager
    def case(self, name: str) -> Iterator[None]:
        """Pass only if the body ends normally, without a failed check."""
        if self.results[name] != NOT_RUN:  # an unplanned name raises too
            raise ValueError(f"the case ran twice: {name}")
        self.results[name] = FAILED
        before = self.run.failed
        yield
        if self.run.failed == before:
            self.results[name] = PASSED

    def passed(self) -> bool:
        return bool(self.results) and set(self.results.values()) == {PASSED}

    def table(self) -> str:
        rows = [f"| {name} | {result} |" for name, result in self.results.items()]
        return "\n".join(["", "| Case | Result |", "|---|---|", *rows, ""])
