"""TD-31 Part B (#254, A82): the list of leaked passwords itself. No service is needed."""

from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from tradeapi.auth import leaked
from tradeapi.auth.leaked import DIGEST_BYTES, LIST_FILE, LIST_SHA256, LeakedPasswords, digest
from tradeapi.auth.passwords import MIN_PASSWORD_LENGTH

SCRIPT = Path(__file__).parents[2] / "scripts" / "build_leaked_passwords.py"


def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_leaked_passwords", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_file_is_the_pinned_one_sorted_and_without_repeats() -> None:
    raw = LIST_FILE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == LIST_SHA256
    entries = [raw[i : i + DIGEST_BYTES] for i in range(0, len(raw), DIGEST_BYTES)]
    assert len(entries) == len(set(entries)) == len(leaked.load()) == 46_296
    assert entries == sorted(entries)
    assert LIST_FILE.with_suffix(".LICENSE.txt").read_text().count("MIT License") == 1


@pytest.mark.parametrize("known", ["1234567890" + "12", "qwerty" * 2, "QWERTY" * 2, "Qwerty" * 2])
def test_well_known_passwords_are_on_it_however_they_are_written(known: str) -> None:
    assert known in leaked.load()


@pytest.mark.parametrize(
    "other", ["", "short", "vat-ladder-9-quiet-Mongoose", "\ud800" * 12, "é" * 12]
)
def test_others_are_not(other: str) -> None:
    assert other not in leaked.load()


def test_the_first_and_last_entries_are_found_and_neighbours_are_not() -> None:
    entries = LeakedPasswords(b"".join(sorted(digest(f"made-up entry {n}") for n in range(50))))
    assert len(entries) == 50
    assert all(f"made-up entry {n}" in entries for n in range(50))
    assert all(f"made-up entry {n}" not in entries for n in range(50, 500))


@pytest.mark.parametrize("raw", [b"", b"1234567"])
def test_an_empty_or_cut_off_list_is_refused(raw: bytes) -> None:
    with pytest.raises(ValueError, match="cut off"):
        LeakedPasswords(raw)


def test_a_changed_or_missing_file_stops_the_start(tmp_path: Path) -> None:
    changed = tmp_path / "list.bin"
    changed.write_bytes(LIST_FILE.read_bytes()[DIGEST_BYTES:])
    with pytest.raises(ValueError, match="not the pinned one"):
        leaked.load(changed)
    with pytest.raises(FileNotFoundError):
        leaked.load(tmp_path / "missing.bin")


def test_the_script_keeps_only_entries_our_rule_would_accept() -> None:
    short, exact = "x" * (MIN_PASSWORD_LENGTH - 1), "y" * MIN_PASSWORD_LENGTH
    built = script().build([short, exact, "z" * 40, exact, ""])
    assert built == b"".join(sorted([digest(exact), digest("z" * 40)]))


def test_the_script_writes_nothing_from_another_file(tmp_path: Path) -> None:
    before = LIST_FILE.read_bytes()
    other = tmp_path / "other.txt"
    other.write_text("not the pinned list\n")
    assert script().main([str(other)]) == 1
    assert script().main([]) == 2
    assert LIST_FILE.read_bytes() == before
