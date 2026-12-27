"""S6-15 (#333): the encrypted backup file, the backup folder and the commands, without Docker.

A real backup, its restore and the loss of the whole database are proven in the CI ``local-start``
job (``.github/scripts/local_start_check.py``).
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from engine.tests.test_local_stack_tool import FakeRun, env_file, full_env, tool, write_env  # noqa: F401

backup = tool.backups
KEY = b"k" * 32
FACTS = {"revision": "0030", "tables": {}, "chain": [1, "00"], "erased": []}
FRAMES = [b"facts", b"a" * 1000, b"", b"end"]


def sealed(frames: list[bytes] | None = None, key: bytes = KEY) -> bytes:
    out = io.BytesIO()
    backup.seal(out, key, FRAMES if frames is None else frames)
    return out.getvalue()


def opened(content: bytes, key: bytes = KEY) -> list[bytes]:
    return list(backup.unseal(io.BytesIO(content), key))


# The encrypted file -------------------------------------------------------------------------------


@pytest.mark.parametrize("frames", [FRAMES, [b"only"], [b""]])
def test_a_file_opens_with_its_key_and_shows_nothing_without(frames: list[bytes]) -> None:
    content = sealed(frames)
    assert opened(content) == frames
    assert b"facts" not in content and b"a" * 16 not in content
    assert content != sealed(frames)  # a new salt each time
    with pytest.raises(backup.BackupError, match="BACKUP_KEY"):
        opened(content, b"x" * 32)


def test_every_shortened_file_is_refused() -> None:
    content = sealed()
    for size in range(len(content)):
        with pytest.raises(backup.BackupError):
            opened(content[:size])


def test_every_changed_byte_is_refused() -> None:
    content = sealed([b"facts", b"dump"])
    for i in range(len(content)):
        changed = bytearray(content)
        changed[i] ^= 1
        with pytest.raises(backup.BackupError):
            opened(bytes(changed))


def test_added_dropped_and_swapped_frames_are_refused() -> None:
    header = len(backup.MAGIC) + backup.SALT_BYTES
    content = sealed([b"one", b"two", b"end"])
    size = 4 + 3 + 16  # length, frame, tag
    one, two, end = (content[header + size * i : header + size * (i + 1)] for i in range(3))
    head = content[:header]
    assert opened(head + one + two + end) == [b"one", b"two", b"end"]
    for wrong in (
        one + end,
        two + one + end,
        one + two,
        one + two + end + end,
        one + two + end + b"x",
    ):
        with pytest.raises(backup.BackupError):
            opened(head + wrong)


# The folder ---------------------------------------------------------------------------------------


class FakeDatabase:
    """Answers like the database in use: facts, then the dump in pieces."""

    def __init__(self, *pieces: bytes, error: Exception | None = None) -> None:
        self.pieces, self.error = pieces, error
        self.told: list[str] = []

    @contextmanager
    def connect(self) -> Iterator[Any]:
        class Conn:
            def execute(self, *_: object) -> Any:
                return type("Row", (), {"scalar_one": lambda _: "snapshot"})()

        yield Conn()

    def output(self, *_: str) -> str:
        return "CREATE ROLE api_app;"

    def sql(self, name: str, *statements: str) -> None:
        assert name == backup.DATABASE
        self.told += statements

    def stream(self, *args: str) -> Iterator[bytes]:
        assert "--snapshot=snapshot" in args  # the facts and the dump see the same moment
        yield from self.pieces
        if self.error:
            raise self.error


@pytest.fixture(autouse=True)
def facts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(backup, "facts_of", lambda _: dict(FACTS))


def test_a_backup_is_private_complete_and_logged(tmp_path: Path) -> None:
    folder = tmp_path / "new" / "folder"
    path = backup.take(FakeDatabase(b"PGDMP", b"rest"), folder, KEY)
    if backup.os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
    first, *dump = opened(path.read_bytes())
    assert dump == [b"PGDMP", b"rest"]
    assert json.loads(first) == {**FACTS, "roles": "CREATE ROLE api_app;"}
    assert sorted(p.name for p in folder.iterdir()) == [path.name, backup.LOG_NAME]
    ok, words = backup.last_result(folder)
    assert ok and "1 kept" in words


def test_a_failed_backup_leaves_no_file_and_is_visible(tmp_path: Path) -> None:
    good = backup.take(FakeDatabase(b"x"), tmp_path, KEY)
    failure = backup.BackupError("pg_dump failed: no space", "x")
    for error in (failure, OSError("disk"), KeyError("secret-row-value")):
        with pytest.raises(backup.BackupError):
            backup.take(FakeDatabase(b"half", error=error), tmp_path, KEY)
        ok, words = backup.last_result(tmp_path)
        assert not ok and "FAILED" in words and "secret-row-value" not in words
    assert backup.backups(tmp_path) == [good]
    assert not list(tmp_path.glob("*.partial"))


def test_the_running_system_is_told_how_a_backup_ended(tmp_path: Path) -> None:
    """S6-16 Part B: the risk service raises the alert; a database that is away changes nothing."""
    good, bad = FakeDatabase(b"x"), FakeDatabase(error=OSError("disk"))
    backup.take(good, tmp_path, KEY)
    with pytest.raises(backup.BackupError):
        backup.take(bad, tmp_path, KEY)
    assert (good.told, bad.told) == ([backup.GOOD_RUN], [backup.FAILED_RUN])
    # A failure never touches the time of the last good backup.
    assert "last_good_at" in backup.GOOD_RUN and "last_good_at" not in backup.FAILED_RUN

    class Away(FakeDatabase):
        def sql(self, name: str, *statements: str) -> None:
            raise backup.BackupError("psql failed", "x")

    # Its own folder: a backup of the same second is never written over.
    assert backup.take(Away(b"x"), tmp_path / "away", KEY).is_file()


def test_only_the_newest_are_kept_and_never_removed_by_a_failure(tmp_path: Path) -> None:
    old = [tmp_path / f"afrikafx-202601{day:02}T000000Z.backup" for day in range(1, 21)]
    for path in [*old, tmp_path / "holiday.backup"]:
        path.write_bytes(b"old")
    with pytest.raises(backup.BackupError):
        backup.take(FakeDatabase(error=OSError()), tmp_path, KEY)
    assert backup.backups(tmp_path) == old
    new = backup.take(FakeDatabase(b"x"), tmp_path, KEY)
    assert backup.backups(tmp_path) == [*old[-(backup.KEEP - 1) :], new]
    assert (tmp_path / "holiday.backup").exists()  # not one of ours


def test_a_late_missing_or_changed_backup_is_a_problem(tmp_path: Path) -> None:
    assert backup.last_result(tmp_path / "gone")[0] is False
    assert "no backup was made" in backup.last_result(tmp_path)[1]
    path = backup.take(FakeDatabase(b"x"), tmp_path, KEY)
    later = datetime.now(UTC) + timedelta(hours=37)
    assert backup.last_result(tmp_path, later) == (
        False,
        "the last backup is 37 hours old. Run: backup",
    )
    path.write_bytes(path.read_bytes() + b"x")
    assert "missing or changed" in backup.last_result(tmp_path)[1]


def test_a_folder_in_git_or_a_relative_one_is_refused(tmp_path: Path) -> None:
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    for value in ("", "backups", str(tmp_path / "repo" / "backups")):
        with pytest.raises(backup.BackupError):
            backup.folder_of(value)
    assert backup.folder_of(str(tmp_path / "b")) == tmp_path / "b"


def test_erasures_come_from_every_newer_backup(tmp_path: Path) -> None:
    def write(day: int, *users: str) -> Path:
        path = tmp_path / f"afrikafx-2026010{day}T000000Z.backup"
        rows = [["ref", user, "key", None, "2026-01-01"] for user in users]
        path.write_bytes(sealed([json.dumps({**FACTS, "erased": rows}).encode(), b"dump"]))
        return path

    write(1, "before")
    chosen = write(2, "before")
    write(3, "before", "a")
    write(4, "before", "a", "b")
    (tmp_path / "afrikafx-20260105T000000Z.backup").write_bytes(b"damaged")
    found = backup.later_erasures(tmp_path, chosen, KEY, None)
    assert [row[1] for row in found.erased] == ["before", "a", "b"]
    assert found.unread == ("afrikafx-20260105T000000Z.backup",)


def test_a_live_database_that_cannot_be_asked_is_named(tmp_path: Path) -> None:
    gone = backup.Database("postgresql+psycopg://x:x@127.0.0.1:1/x", (), {})
    found = backup.later_erasures(tmp_path, tmp_path / "x", KEY, gone)
    assert found == backup.Later((), ("the database in use",))


# The commands -------------------------------------------------------------------------------------


@pytest.fixture
def taken(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Every folder a backup was made in; no database is asked."""
    folders: list[Path] = []

    def take(_database: object, folder: Path, key: bytes) -> Path:
        assert len(key) == 32
        folders.append(folder)
        return folder / "afrikafx-x.backup"

    monkeypatch.setattr(backup, "take", take)
    return folders


def test_the_first_backup_creates_its_key_and_remembers_the_folder(
    env_file: Path,  # noqa: F811
    tmp_path: Path,
    taken: list[Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_env(env_file, full_env())
    folder = tmp_path / "copies"
    assert tool.main(["backup", "--folder", str(folder)], tool.Stack(FakeRun(), {})) == 0
    values = tool.parse_env(env_file.read_text())
    assert values["BACKUP_DIR"] == str(folder)
    printed = capsys.readouterr().out
    assert values["BACKUP_KEY"] not in printed and "Keep a copy of it" in printed
    before = env_file.read_bytes()
    assert tool.main(["backup"], tool.Stack(FakeRun(), {})) == 0
    assert env_file.read_bytes() == before
    assert taken == [folder, folder]


def test_a_lost_key_is_never_replaced_while_backups_exist(
    env_file: Path,  # noqa: F811
    tmp_path: Path,
    taken: list[Path],
) -> None:
    write_env(env_file, full_env(BACKUP_DIR=str(tmp_path)))
    (tmp_path / "afrikafx-1.backup").write_bytes(b"x")
    assert tool.main(["backup"], tool.Stack(FakeRun(), {})) == 1
    assert "BACKUP_KEY" not in tool.parse_env(env_file.read_text())
    assert taken == []


@pytest.mark.parametrize("command", [["backup"], ["restore-check"], ["restore", "--file", "x"]])
def test_without_a_folder_or_key_nothing_happens(env_file: Path, command: list[str]) -> None:  # noqa: F811
    write_env(env_file, full_env())
    fake = FakeRun()
    assert tool.main(command, tool.Stack(fake, {})) == 1
    assert not [c for c in fake.commands() if " up " in c or " run " in c]


def test_start_backs_up_before_the_tables_change_and_a_failure_does_not_stop_it(
    env_file: Path,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake = FakeRun()
    seen: list[bool] = []

    def take(*_: object) -> Path:
        seen.append(any("alembic" in c for c in fake.commands()))
        raise backup.BackupError("the disk is full", "x")

    monkeypatch.setattr(backup, "take", take)
    monkeypatch.setattr(tool, "fetch", lambda *_: (200, "{}"))
    monkeypatch.setattr(tool, "wait_for_dashboard", lambda: None)
    key = tool.base64.b64encode(KEY).decode()
    write_env(env_file, full_env(BACKUP_DIR=str(tmp_path), BACKUP_KEY=key))
    tool.main(["start", "--no-browser"], tool.Stack(fake, {}))
    assert seen == [False]
    assert any("alembic" in c for c in fake.commands())
    printed = capsys.readouterr().out
    assert "Warning: the disk is full" in printed
    assert re.search(r"PROBLEM +Backups +no backup was made yet", printed)


def test_backups_are_a_note_until_they_are_set_up() -> None:
    line = tool.backup_line({})
    assert (line.ok, line.essential) == (False, False)


def test_the_nightly_task_runs_this_folders_own_command(
    env_file: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    write_env(env_file, full_env(BACKUP_DIR=str(tmp_path)))
    fake = FakeRun()
    assert tool.nightly_backup(tool.Stack(fake, {}), windows=True) == 0
    (command,) = fake.calls
    script = command[0][-1]
    assert command[0][0] == "powershell"
    assert f"-Execute '{tool.ROOT / 'afrikafx.cmd'}' -Argument 'backup'" in script
    assert "-StartWhenAvailable" in script
    assert tool.nightly_backup(tool.Stack(fake, {}), windows=False) == 1
    assert len(fake.calls) == 1


def test_the_drill_uses_the_stacks_own_pinned_database() -> None:
    assert re.fullmatch(r"timescale/timescaledb:\S+@sha256:[0-9a-f]{64}", tool.database_image())
