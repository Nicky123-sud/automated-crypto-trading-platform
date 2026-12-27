"""S7-09 Part C (#335): ``afrikafx practice-test`` against a fake ``docker``, also on Windows.

The real run is the CI job ``practice-failures``, through the same command.
"""

from __future__ import annotations

import importlib.util
import json
import re
import signal
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path, PureWindowsPath
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    sys.path.insert(0, str(ROOT / "scripts"))  # as when the script itself is run
    spec = importlib.util.spec_from_file_location("afrikafx", ROOT / "scripts" / "afrikafx.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["afrikafx"] = module  # dataclasses resolve their module by name
    spec.loader.exec_module(module)
    return module


tool = _load()
practice = tool.practice
from practice_no_network import ways_out  # noqa: E402 - on the path since the tool is loaded

IMAGE = "timescale/x@sha256:1"
NOW = datetime(2026, 12, 27, 12, tzinfo=UTC)


class FakeDocker:
    """Keeps which containers and volumes exist, as Docker would."""

    def __init__(self, *fails: str) -> None:
        self.fails = fails
        self.probe = "no way out"
        self.names: set[str] = set()
        self.volumes: set[str] = set()
        self.calls: list[tuple[str, ...]] = []
        self.envs: list[Mapping[str, str]] = []

    def __call__(self, command: Sequence[str], env: Mapping[str, str]) -> object:
        args = tuple(command)[1:]
        self.calls.append(args)
        self.envs.append(env)
        if any(word in args for word in self.fails):
            return tool.Result(1, "it did not work")
        out = ""
        if args[0] == "run":
            name = args[args.index("--name") + 1]
            self.names.add(name)
            out = f"a line about a download\nid-of-{name}\n"
            mounts = [args[at + 1] for at, word in enumerate(args) if word == "-v"]
            self.volumes |= {m.split(":")[0] for m in mounts} & set(practice.SHARED.values())
        elif args[0] == "rm":
            self.names.discard(args[-1])
        elif args[:2] == ("volume", "rm"):
            self.volumes.discard(args[-1])
        elif args[0] == "ps":
            out = "\n".join(sorted(self.names))
        elif args[:2] == ("volume", "ls"):
            out = "\n".join(sorted(self.volumes))
        elif practice.NO_NETWORK in args:
            out = self.probe
        elif args[0] in ("version", "info"):
            out = "29.0.0"
        return tool.Result(0, out)


Lines = Callable[[Callable[[str], str | None]], int]


def make(docker: FakeDocker, program: Lines) -> Any:
    def talk(command: Sequence[str], env: Mapping[str, str], heard: object) -> int:
        docker.calls.append(tuple(command)[1:])
        return program(heard)  # type: ignore[arg-type]

    return practice.PracticeTest((docker, {}), ROOT, IMAGE, lambda _: None, talk)


def reports(*lines: str, code: int = 0) -> Lines:
    def program(heard: Callable[[str], str | None]) -> int:
        for line in lines:
            assert heard(line) is None
        return code

    return program


SETTINGS = dict.fromkeys(practice.SETTINGS, "hidden-value")
CREATE = {"do": "create", "to": "bot", "env": SETTINGS}


# What a program may ask --------------------------------------------------------------------------


def started(docker: FakeDocker, root: Path | PureWindowsPath = ROOT) -> Any:
    test = practice.PracticeTest((docker, {}), root, IMAGE, lambda _: None)
    test.start()
    return test


def test_the_bot_shares_the_inner_network_and_reads_this_repository_only() -> None:
    docker = FakeDocker()
    started(docker, PureWindowsPath(r"C:\Users\me\afrika fx")).asked(CREATE)
    bot = docker.calls[-1]
    mounts = [bot[at + 1] for at, word in enumerate(bot) if word == "-v"]
    assert r"C:\Users\me\afrika fx\engine\guard:/guard:ro" in mounts
    assert [m for m in mounts if not m.endswith(":ro")] == [f"{practice.DATA}:/freqtrade/user_data"]
    assert bot[bot.index("--network") + 1] == practice.NETWORK
    assert "hidden-value" not in " ".join(bot)
    assert docker.envs[-1] == SETTINGS


@pytest.mark.parametrize("action", sorted(practice.ACTIONS))
def test_the_two_containers_are_found_by_the_id_docker_gave(action: str) -> None:
    docker = FakeDocker()
    test = started(docker)
    test.asked(CREATE)
    for who, name in (("bot", practice.BOT), ("database", practice.DATABASE)):
        test.asked({"do": action, "to": who, "env": {}})
        assert docker.calls[-1] == (*practice.ACTIONS[action], f"id-of-{name}")


@pytest.mark.parametrize(
    "words",
    [
        None,
        [],
        ["kill", practice.BOT],
        {"do": "kill"},
        {"do": "kill", "to": "tradeplat-db-1"},
        {"do": "kill", "to": practice.BOT},
        {"do": "kill", "to": "runner"},
        {"do": "kill", "to": ["bot"]},
        {"do": "exec", "to": "bot"},
        {"do": "system prune", "to": "bot"},
        {"do": "create", "to": "database", "env": SETTINGS},
        CREATE,  # a second bot
    ],
)
def test_anything_else_is_refused_and_never_reaches_docker(words: object) -> None:
    docker = FakeDocker()
    test = started(docker)
    test.asked(CREATE)
    before = len(docker.calls)
    with pytest.raises(practice.PracticeError, match="may not have"):
        test.asked(words)
    assert len(docker.calls) == before


def test_settings_that_are_not_the_bots_are_refused() -> None:
    test = started(FakeDocker())
    with pytest.raises(practice.PracticeError, match="may not have"):
        test.asked({**CREATE, "env": {**SETTINGS, "DOCKER_HOST": "tcp://other"}})


@pytest.mark.parametrize("answer", ["", "the network interface eth0 is up"])
def test_a_runner_with_a_network_is_stopped_before_anything_runs(answer: str) -> None:
    docker = FakeDocker()
    docker.probe = answer
    with pytest.raises(practice.PracticeError, match=answer or "no answer"):
        make(docker, reports("PASS  a")).run_part("run")
    assert docker.names == set()
    assert not programs(docker)


ROUTES = "Iface\tDestination\tGateway\n"
SIX = "0" * 32 + " 00 " + "0" * 32 + " 00 " + "0" * 32 + " ffffffff 00000001 00000000 00200200 {}\n"


def computer(root: Path, devices: Mapping[str, str], routes: str = ROUTES, six: str = "lo") -> Path:
    """The files of a made-up computer: each interface with its flags, and its routes."""
    for name, flags in devices.items():
        folder = root / "sys/class/net" / name
        folder.mkdir(parents=True)
        (folder / "flags").write_text(flags + "\n")
    (root / "proc/net").mkdir(parents=True)
    (root / "proc/net/route").write_text(routes)
    if six:
        (root / "proc/net/ipv6_route").write_text(SIX.format(six))
    return root


DOWN = {"tunl0": "0x80", "sit0": "0x80", "ip6tnl0": "0x80", "gre0": "0x80", "gretap0": "0x1002"}


@pytest.mark.parametrize("devices", [{"lo": "0x9"}, {"lo": "0x9", **DOWN}])
@pytest.mark.parametrize("six", ["lo", ""])
def test_interfaces_that_are_down_are_no_way_out(
    tmp_path: Path, devices: dict[str, str], six: str
) -> None:
    assert ways_out(computer(tmp_path, devices, six=six)) == []


def test_every_way_out_is_named(tmp_path: Path) -> None:
    devices = {"lo": "0x9", **DOWN, "eth0": "0x1003", "tunl0": "0x81"}
    root = computer(tmp_path, devices, ROUTES + "eth0\t00000000\t010011AC\n", "eth1")
    assert ways_out(root) == [
        "the network interface eth0 is up",
        "the network interface tunl0 is up",
        "a route leaves by eth0",
        "a route leaves by eth1",
    ]


def test_a_check_that_cannot_read_does_not_pass(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        ways_out(tmp_path)


def test_the_network_check_does_not_pass_on_this_computer() -> None:
    """The same program, where there is a network (or no Linux at all)."""
    found = subprocess.run(  # noqa: S603 - our own program, under this Python
        [sys.executable, ROOT / practice.NO_NETWORK], capture_output=True, text=True, check=False
    )
    assert found.returncode == 1
    assert "no way out" not in found.stdout


# One part ----------------------------------------------------------------------------------------


def test_a_part_runs_without_a_network_and_leaves_nothing() -> None:
    docker = FakeDocker()
    part = make(docker, reports("PASS  it trades  [3 s]", "NOTE  x")).run_part("run")
    assert part.passed
    assert part.steps == [("it trades", "PASS")]
    assert (docker.names, docker.volumes) == (set(), set())
    runs = [call for call in docker.calls if call[0] == "run"]
    assert [call[call.index("--network") + 1] for call in runs] == ["none", practice.NETWORK]
    said = " ".join(word for call in docker.calls for word in call)
    assert "--publish" not in said
    assert "docker.sock" not in said
    password = next(env["POSTGRES_PASSWORD"] for env in docker.envs if "POSTGRES_PASSWORD" in env)
    assert password not in said


def test_what_a_program_asks_is_done_and_never_shown() -> None:
    docker = FakeDocker()
    answers: list[dict[str, object]] = []

    def program(heard: Callable[[str], str | None]) -> int:
        asked = json.dumps(CREATE)
        answers.append(json.loads(heard(practice.ASK + asked) or ""))
        heard("PASS  it trades")
        return 0

    test = make(docker, program)
    assert test.run_part("run").passed
    assert answers[0]["code"] == 0
    assert SETTINGS in docker.envs
    assert "hidden-value" not in "\n".join(test.log)
    assert docker.names == set()


@pytest.mark.parametrize(
    ("lines", "code"),
    [
        (["PASS  a", "FAIL  b  [why]"], 0),
        (["PASS  a"], 1),
        ([], 0),
        (["PASS  a", "| x | PASS |", "| y | NOT RUN |"], 0),
    ],
)
def test_a_part_passes_only_with_every_result_passed(lines: list[str], code: int) -> None:
    assert not make(FakeDocker(), reports(*lines, code=code)).run_part("run").passed


def test_a_check_switched_off_on_purpose_may_fail_when_its_case_passed() -> None:
    lines = ["PASS  a", "FAIL  switched off", "| Case | Result |", "| switched off: b | PASS |"]
    part = make(FakeDocker(), reports(*lines)).run_part("refusals")
    assert part.passed
    assert part.steps == [("switched off: b", "PASS")]


@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError])
def test_everything_is_removed_after_ctrl_c_or_a_failure(error: type[BaseException]) -> None:
    docker = FakeDocker()

    def program(heard: object) -> int:
        assert docker.names == {practice.RUNNER, practice.DATABASE}
        raise error

    with pytest.raises(error):
        make(docker, program).run_part("run")
    assert (docker.names, docker.volumes) == (set(), set())


def test_a_second_ctrl_c_does_not_stop_the_clean_up() -> None:
    before = signal.getsignal(signal.SIGINT)
    cleaned = False
    with pytest.raises(KeyboardInterrupt), practice.one_ctrl_c():
        try:
            signal.raise_signal(signal.SIGINT)
        finally:
            signal.raise_signal(signal.SIGINT)
            cleaned = True
    assert cleaned
    assert signal.getsignal(signal.SIGINT) is before


def test_what_could_not_be_removed_is_named() -> None:
    docker = FakeDocker("rm")
    with pytest.raises(practice.PracticeError, match=practice.RUNNER) as left:
        make(docker, reports("PASS  a")).run_part("run")
    assert "--clean" in left.value.fix


def test_no_run_crosses_the_change_of_day() -> None:
    clock = [NOW.replace(hour=23, minute=50)]
    said: list[str] = []

    def sleep(seconds: float) -> None:
        clock[0] += timedelta(seconds=seconds)

    practice.wait_for_a_new_day(said.append, lambda: clock[0], sleep)
    assert clock[0] == NOW.replace(day=28, hour=0, second=5)
    assert len(said) == 1
    practice.wait_for_a_new_day(said.append, lambda: clock[0], sleep)
    assert len(said) == 1


def test_the_real_pipe_answers_a_question() -> None:
    script = "import sys; print('ask', flush=True); print('got', sys.stdin.readline().strip())"
    heard: list[str] = []

    def answer(line: str) -> str | None:
        heard.append(line)
        return "é" if line == "ask" else None

    env = {**tool.os.environ, "PYTHONUTF8": "1"}
    assert practice.talk((sys.executable, "-c", script), env, answer) == 0
    assert heard == ["ask", "got é"]


# The command -------------------------------------------------------------------------------------


@pytest.fixture
def ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Enough disk space, no settings file anywhere, and its own folder for the results."""
    monkeypatch.setattr(tool, "PRACTICE_REPORTS", tmp_path / "results")
    monkeypatch.setattr(tool, "ENV_FILE", tmp_path / "no-such-folder" / ".env")
    monkeypatch.setattr(tool.shutil, "disk_usage", lambda _: SimpleNamespace(free=50 * 10**9))
    monkeypatch.setattr(practice, "wait_for_a_new_day", lambda _: None)
    return tmp_path / "results"


def run(monkeypatch: pytest.MonkeyPatch, docker: FakeDocker, program: Lines, *options: str) -> int:
    real = practice.PracticeTest

    def made(connection: object, root: Path, image: str, say: object) -> object:
        def talk(command: Sequence[str], env: object, heard: object) -> int:
            docker.calls.append(tuple(command)[1:])
            return program(heard)  # type: ignore[arg-type]

        return real(connection, root, image, say, talk)

    monkeypatch.setattr(practice, "PracticeTest", made)
    code: int = tool.main(["practice-test", *options], tool.Stack(docker, {}))
    return code


def programs(docker: FakeDocker) -> list[str]:
    run = [call[-1] for call in docker.calls if call[-1].startswith("risk/e2e/practice_")]
    return [program for program in run if program != practice.NO_NETWORK]


@pytest.mark.parametrize(
    ("options", "names"),
    [
        ([], ["run"]),
        (["--all"], ["run", "recovery", "refusals"]),
        (["--only", "refusals"], ["refusals"]),
    ],
)
def test_the_parts_that_run(
    ready: Path, monkeypatch: pytest.MonkeyPatch, options: list[str], names: list[str]
) -> None:
    docker = FakeDocker()
    assert run(monkeypatch, docker, reports("PASS  a"), *options) == 0
    assert programs(docker) == [f"risk/e2e/practice_{name}.py" for name in names]
    assert docker.names == set()
    assert ("image", "rm", practice.IMAGE) in docker.calls


def test_the_result_file_says_what_passed_and_nothing_personal(
    ready: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = ["PASS  it trades  [9944.88]", "FAIL  it sells  [no fill]"]
    assert run(monkeypatch, FakeDocker(), reports(*lines)) == 1
    (result,) = ready.glob("*.md")
    text = result.read_text(encoding="utf-8")
    assert "**NOT PASSED**" in text
    assert "| it trades | PASS |" in text
    assert "| it sells | FAIL |" in text
    assert "9944.88" not in text
    assert str(ROOT) not in text
    assert str(Path.home()) not in text
    assert not re.search(r"\d+\.\d+\.\d+\.\d+", text.replace("29.0.0", "").split("## ")[1])
    assert "[no fill]" in result.with_suffix(".log").read_text(encoding="utf-8")


def test_a_run_that_was_stopped_says_why_in_the_file(
    ready: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    docker = FakeDocker()
    docker.probe = "the network interface eth0 is up"
    assert run(monkeypatch, docker, reports("PASS  a"), "--all") == 1
    (result,) = ready.glob("*.md")
    text = result.read_text(encoding="utf-8")
    assert "**NOT PASSED**" in text
    assert "the network interface eth0 is up" in text
    assert "PROBLEM: " in capsys.readouterr().out


def test_a_path_in_dockers_own_words_stays_out_of_the_file(
    ready: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch, FakeDocker("run"), reports("PASS  a")) == 1
    (result,) = ready.glob("*.md")
    assert "it did not work" not in result.read_text(encoding="utf-8")
    assert "it did not work" in capsys.readouterr().out


def test_too_little_disk_space_is_refused_before_anything_starts(
    ready: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tool.shutil, "disk_usage", lambda _: SimpleNamespace(free=9 * 10**9))
    docker = FakeDocker()
    assert run(monkeypatch, docker, reports("PASS  a")) == 1
    assert "PROBLEM: Only 9 GB" in capsys.readouterr().out
    assert not [call for call in docker.calls if call[0] in ("run", "build", "pull")]


def test_docker_off_is_refused(
    ready: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch, FakeDocker("info", "version"), reports("PASS  a")) == 1
    assert "WHAT TO DO" in capsys.readouterr().out
    assert not ready.exists()


def test_a_second_run_leaves_the_first_alone(
    ready: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    docker = FakeDocker()
    docker.names = {practice.RUNNER, practice.DATABASE}
    assert run(monkeypatch, docker, reports("PASS  a")) == 1
    assert "another window" in capsys.readouterr().out
    assert docker.names == {practice.RUNNER, practice.DATABASE}


def test_clean_removes_only_what_the_test_made(
    ready: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docker = FakeDocker()
    docker.names = {practice.RUNNER, practice.BOT, "tradeplat-db-1"}
    docker.volumes = {*practice.SHARED.values(), "tradeplat_db-data"}
    assert run(monkeypatch, docker, reports(), "--clean") == 0
    assert docker.names == {"tradeplat-db-1"}
    assert docker.volumes == {"tradeplat_db-data"}


def test_the_bot_is_the_one_afrikafx_runs_and_every_program_exists() -> None:
    assert f"image: {practice.BOT_IMAGE}\n" in tool.COMPOSE_FILE.read_text(encoding="utf-8")
    for name, _ in practice.PARTS.values():
        assert (ROOT / "risk" / "e2e" / name).is_file()
