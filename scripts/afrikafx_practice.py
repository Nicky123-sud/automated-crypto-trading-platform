"""The whole practice trade test on this computer, with one command (S7-09 Part C, #335).

``afrikafx practice-test`` runs the programs of ``risk/e2e`` that CI runs too: a made-up market, the
real bot in dry-run, the real risk service, balance feed and database, all simulated.

The programs need Linux, so they run in a container of their own. It has **no network at all**: the
database and the bot share its inner one, so nothing can reach an exchange, a port of this computer
or AfrikaFX itself. That container cannot command Docker. When a program must stop or start the bot
or the database, it asks this tool in fixed words (``practice_bot``). The tool does that for the two
containers it started itself, found by the id Docker gave it, and for nothing else.

Nothing of the owner's is used: no settings file, no key, no database, no volume. Everything started
is removed at the end, also after a failure or Ctrl+C.
"""

from __future__ import annotations

import json
import platform
import re
import secrets
import signal
import subprocess  # nosec B404
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final, Protocol

sys.path.append(str(Path(__file__).resolve().parents[1] / "risk" / "e2e"))
from practice_bot import ACTIONS, ASK, BOT, SETTINGS, bot_command
from practice_bot import IMAGE as BOT_IMAGE

IMAGE: Final = "afrikafx-practice-test:local"
RUNNER: Final = "practice-e2e-runner"
DATABASE: Final = "practice-e2e-db"
CONTAINERS: Final = (BOT, DATABASE, RUNNER)  # the runner last: the others share its network
CONFIG, DATA = "practice-e2e-config", "practice-e2e-bot-data"  # volumes shared with the bot
SHARED: Final = {"/work/bot_config": CONFIG, "/work/user_data": DATA}  # where the runner has them
NETWORK: Final = f"container:{RUNNER}"
HARDENED: Final = ("--cap-drop", "ALL", "--security-opt", "no-new-privileges:true")
PART_MINUTES: Final = 12  # longer than any part: none may run across 00:00 UTC
DATABASE_SECONDS: Final = 90

PARTS: Final = {
    "run": ("practice_run.py", "Practice trades from signal to sale"),
    "recovery": ("practice_recovery.py", "Every service killed at every step of a trade"),
    "refusals": ("practice_refusals.py", "Orders filled in parts, and every refusal"),
}

#: Run in the runner: it must find no network interface but its inner one, and no way out.
NO_NETWORK: Final = """
import socket, sys
if [name for _, name in socket.if_nameindex() if name != "lo"]:
    sys.exit("it has a network")
try:
    socket.create_connection(("1.1.1.1", 443), timeout=5)
except OSError:
    print("no way out")
else:
    sys.exit("it can reach the internet")
"""

_CHECK: Final = re.compile(r"(PASS|FAIL)  (.+?)(?:  \[(.*)\])?")
_CASE: Final = re.compile(r"\| (.+) \| (PASS|FAIL|NOT RUN) \|")


class PracticeError(Exception):
    """Something the person can act on: ``what`` happened and ``fix``, both in plain words."""

    def __init__(self, what: str, fix: str) -> None:
        super().__init__(what)
        self.what = what
        self.fix = fix


class Done(Protocol):
    @property
    def code(self) -> int: ...
    @property
    def out(self) -> str: ...


Command = Callable[[Sequence[str], Mapping[str, str]], Done]
#: Runs one command, hands over each line it prints and sends back what that returns, if anything.
Talk = Callable[[Sequence[str], Mapping[str, str], Callable[[str], str | None]], int]


@dataclass
class Part:
    """What one program reported."""

    title: str
    code: int = 1
    seconds: int = 0
    checks: list[tuple[str, str]] = field(default_factory=list)
    cases: list[tuple[str, str]] = field(default_factory=list)

    def read(self, line: str) -> None:
        if found := _CHECK.fullmatch(line):
            self.checks.append((found[2], found[1]))
        elif found := _CASE.fullmatch(line):
            self.cases.append((found[1], found[2]))

    @property
    def passed(self) -> bool:
        """A program that ended without a single result has proved nothing."""
        return self.code == 0 and {result for _, result in self.steps} == {"PASS"}

    @property
    def steps(self) -> list[tuple[str, str]]:
        """Its cases, where it has them: with a check switched off on purpose, a check must FAIL."""
        return self.cases or self.checks


@contextmanager
def one_ctrl_c() -> Iterator[None]:
    """The first Ctrl+C stops the test; any other is ignored, so that the clean-up can finish.
    ``uv`` passes a second one on by itself."""

    def stop(*_: object) -> None:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        raise KeyboardInterrupt

    before = signal.signal(signal.SIGINT, stop)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, before)


def talk(command: Sequence[str], env: Mapping[str, str], heard: Callable[[str], str | None]) -> int:
    with subprocess.Popen(  # nosec B603
        command,
        env=dict(env),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as child:
        for raw in child.stdout or ():
            answer = heard(raw.decode("utf-8", "replace").rstrip("\r\n"))
            if answer is not None and child.stdin is not None:
                child.stdin.write(answer.encode() + b"\n")
                child.stdin.flush()
        return child.wait()


class PracticeTest:
    def __init__(
        self,
        docker: tuple[Command, Mapping[str, str]],
        root: Path,
        database_image: str,
        say: Callable[[str], None],
        talk: Talk = talk,
    ) -> None:
        self._run, self._env = docker
        self._root = root
        self._database_image = database_image
        self._say = say
        self._talk = talk
        self._ids: dict[str, str] = {}
        self.log: list[str] = []

    def docker(self, *args: str, env: Mapping[str, str] | None = None) -> Done:
        return self._run(("docker", *args), {**self._env, **(env or {})})

    def must(self, what: str, *args: str, env: Mapping[str, str] | None = None) -> str:
        done = self.docker(*args, env=env)
        if done.code != 0:
            tail = "\n".join(f"    {line}" for line in done.out.strip().splitlines()[-8:])
            raise PracticeError(
                f"{what} failed.\n{tail}",
                "Check the internet connection and Docker Desktop, then run it again.",
            )
        return done.out

    # Before and after -----------------------------------------------------------------------------

    def leftovers(self) -> list[str]:
        """Our containers that exist now, from a run in another window or one that was cut off."""
        listed = self.docker("ps", "--all", "--format", "{{.Names}}").out.split()
        return [name for name in CONTAINERS if name in listed]

    def prepare(self) -> None:
        if self.leftovers():
            raise PracticeError(
                "A practice test is running in another window, or the last one was cut off.",
                "If no other window is running it, remove what it left with"
                "   .\\afrikafx.cmd practice-test --clean   and start again.",
            )
        self._say("Getting the programs ready. The first time this takes several minutes.")
        for image in (self._database_image, BOT_IMAGE):
            if self.docker("image", "inspect", image).code != 0:
                self.must("Downloading a program", "pull", "--quiet", image)
        dockerfile = str(self._root / "risk" / "e2e" / "Dockerfile")
        self.must("Building the test", "build", "-f", dockerfile, "-t", IMAGE, str(self._root))

    def remove(self) -> list[str]:
        """Remove the containers and volumes, and say what is still there. On Windows a second
        Ctrl+C reaches the ``docker`` command itself, so it tries again."""
        self._ids.clear()
        for _ in range(3):
            left = self._remove_once()
            if not left:
                break
        return left

    def _remove_once(self) -> list[str]:
        for name in CONTAINERS:
            self.docker("rm", "--force", "--volumes", name)
        for volume in SHARED.values():
            self.docker("volume", "rm", "--force", volume)
        kept = self.docker("volume", "ls", "--format", "{{.Name}}").out.split()
        return [*self.leftovers(), *(v for v in SHARED.values() if v in kept)]

    def remove_image(self) -> None:
        self.docker("image", "rm", IMAGE)

    # One part -------------------------------------------------------------------------------------

    def start(self) -> dict[str, str]:
        """The runner and an empty database on its network; the settings of the programs."""
        password = secrets.token_urlsafe(24)
        volumes = [part for path, v in SHARED.items() for part in ("-v", f"{v}:{path}")]
        self.must(
            "Starting the test",
            *("run", "-d", "--init", "--name", RUNNER, "--network", "none"),
            *(*HARDENED, "--read-only", "--tmpfs", "/tmp"),  # noqa: S108  # nosec B108
            *("--tmpfs", "/work:uid=10006,gid=10006,mode=0755", *volumes, IMAGE),
        )
        shut = self.docker("exec", RUNNER, "python", "-c", NO_NETWORK)
        if shut.code != 0 or shut.out.strip() != "no way out":
            raise PracticeError(
                "The test could reach a network, which it must never do. It was stopped.",
                "Nothing of yours was touched. Send this message to Claude.",
            )
        self._say("Checked: the test has no network, so it cannot reach an exchange.")
        started = self.must(
            "Starting the throwaway database",
            *("run", "-d", "--name", DATABASE, "--network", NETWORK, *HARDENED[2:]),
            *("-e", "POSTGRES_DB=practice", "-e", "POSTGRES_USER=practice"),
            *("-e", "POSTGRES_PASSWORD", self._database_image),
            env={"POSTGRES_PASSWORD": password},
        )
        self._ids["database"] = started.split()[-1]
        self.wait_for_database()
        return {
            "DATABASE_URL": f"postgresql+psycopg://practice:{password}@127.0.0.1:5432/practice",
            "PRACTICE_ASK": "1",
            "PRACTICE_WORK": "/work",
        }

    def wait_for_database(self, sleep: Callable[[float], None] = time.sleep) -> None:
        # Over TCP: while it sets itself up, the image answers on its socket only.
        ready = ("exec", DATABASE, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "practice")
        for _ in range(DATABASE_SECONDS):
            if self.docker(*ready).code == 0:
                return
            sleep(1)
        raise PracticeError(
            "The throwaway database did not start.",
            "Close other programs to free memory, then run it again.",
        )

    def heard(self, line: str, part: Part) -> str | None:
        if not line.startswith(ASK):
            self.log.append(line)
            part.read(line)
            self._say(line)
            return None
        done = self.asked(json.loads(line.removeprefix(ASK)))
        return json.dumps({"code": done.code, "out": done.out})

    def asked(self, words: object) -> Done:
        """What a program asked for. It chooses one of ``ACTIONS`` and one of our containers, never
        a Docker argument, a name or an id."""
        match words:
            case {"do": "create", "to": "bot", "env": {**env}} if "bot" not in self._ids and set(
                env
            ) == set(SETTINGS):
                run = bot_command(self._root, CONFIG, DATA, NETWORK)
                done = self.docker(*run, env={name: str(env[name]) for name in SETTINGS})
                if done.code == 0:
                    self._ids["bot"] = done.out.split()[-1]
                return done
            case {"do": str(action), "to": str(who)} if action in ACTIONS and who in self._ids:
                return self.docker(*ACTIONS[action], self._ids[who])
        raise PracticeError(
            "The practice test asked Docker for something it may not have.",
            "Nothing of yours was touched. Send this message to Claude.",
        )

    def run_part(self, name: str) -> Part:
        program, title = PARTS[name]
        part = Part(title)
        self.log.append(f"\n===== {title}")
        try:
            settings = self.start()
            began = time.monotonic()
            names = [word for key in settings for word in ("-e", key)]  # the values stay unseen
            part.code = self._talk(
                ("docker", "exec", "-i", *names, RUNNER, "python", f"risk/e2e/{program}"),
                {**self._env, **settings},
                lambda line: self.heard(line, part),
            )
            part.seconds = int(time.monotonic() - began)
            if not part.passed:
                logs = self.docker("exec", RUNNER, "sh", "-c", "tail -n 80 /work/*.log").out
                self.log.append(logs)
        finally:
            self._say("Removing everything this test started. Please wait.")
            left = self.remove()
        if left:
            raise PracticeError(
                f"Not everything could be removed: {', '.join(left)}.",
                "Run   .\\afrikafx.cmd practice-test --clean",
            )
        return part


def wait_for_a_new_day(
    say: Callable[[str], None],
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """The daily loss limit starts again at 00:00 UTC, which would confuse a run that crosses it."""
    midnight = (now() + timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0)
    if midnight - now() > timedelta(minutes=PART_MINUTES):
        return
    say(f"Waiting until {midnight.astimezone():%H:%M}: the trading day (UTC) changes then.")
    while (left := (midnight - now()).total_seconds()) > 0:
        sleep(min(left, 30))


def summary(parts: Sequence[Part], started: datetime, commit: str, docker: str) -> str:
    """The result to hand back. It names no person, folder, address or balance."""
    passed = all(part.passed for part in parts)
    lines = [
        "# Practice trade test (S7-09, #335)",
        "",
        f"Result: **{'PASSED' if passed else 'NOT PASSED'}**",
        "",
        "Simulated money and a made-up market, without any network. No exchange was reached.",
        "",
        f"- Started {started:%Y-%m-%d %H:%M} UTC",
        f"- Computer: {platform.system()} {platform.release()}, Docker {docker}",
        f"- Version of AfrikaFX: {commit}",
    ]
    for part in parts:
        minutes, seconds = divmod(part.seconds, 60)
        result = "PASSED" if part.passed else "NOT PASSED"
        lines += [
            "",
            f"## {part.title}: {result}, {minutes} min {seconds} s",
            "",
            "| Step | Result |",
            "|---|---|",
            *(f"| {name} | {result} |" for name, result in part.steps),
        ]
    return "\n".join([*lines, ""])
