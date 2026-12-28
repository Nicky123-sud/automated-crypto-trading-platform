"""S2-11 / TD-11: the CI end-to-end seed runs only in GitHub Actions CI (owner, 15 Dec 2026).

``.github/scripts/e2e_seed.py`` writes users into the database and simulated prices into the relay's
Redis keys. It is on the TD-11 price-writer allow-list only because it refuses to run anywhere but
a GitHub Actions job. These tests prove the refusal on both paths (users and ``--prices-only``)
before any connection is attempted, that it is not shipped in any image, and that it only ever
writes prices labelled ``simulated``.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / ".github" / "scripts" / "e2e_seed.py"
PATHS: tuple[list[str], ...] = ([], ["--prices-only"])
NOT_TRUE = (None, "", "false", "True ", "TRUE", "1", "yes")


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("e2e_seed", SEED)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seed = _load()


class FakeRedis:
    def __init__(self) -> None:
        self.written: list[tuple[str, str]] = []

    def set(self, key: str, value: str) -> None:
        self.written.append((key, value))

    def publish(self, channel: str, value: str) -> None:
        self.written.append((channel, value))


def _refuse(*_args: object, **_kwargs: object) -> Any:
    raise AssertionError("a database or Redis connection was attempted")


@pytest.fixture
def stack(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Every other setting the seed needs is present, so only the CI guard can stop it."""
    users_file = tmp_path / "e2e-users.json"
    for name, value in {
        "REDIS_URL": "redis://127.0.0.1:1/0",
        "DATABASE_URL": "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none",
        "TOTP_KEK": "A" * 44,
        "PII_KEK": "A" * 44,
        "AUTH_HMAC_KEY": "throwaway",
        "E2E_USERS_FILE": str(users_file),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(seed, "create_engine", _refuse)
    monkeypatch.setattr(seed.redis.Redis, "from_url", _refuse)
    return users_file


def _set_ci(monkeypatch: pytest.MonkeyPatch, github_actions: str | None, ci: str | None) -> None:
    for name, value in (("GITHUB_ACTIONS", github_actions), ("CI", ci)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


def _cases() -> list[tuple[str | None, str | None]]:
    cases: list[tuple[str | None, str | None]] = []
    for bad in NOT_TRUE:
        cases.append((bad, "true"))
        cases.append(("true", bad))
    cases.append((None, None))
    return cases


@pytest.mark.parametrize("argv", PATHS, ids=["users", "prices-only"])
@pytest.mark.parametrize("variables", _cases())
def test_the_seed_refuses_outside_github_actions(
    monkeypatch: pytest.MonkeyPatch,
    stack: Path,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    variables: tuple[str | None, str | None],
) -> None:
    _set_ci(monkeypatch, *variables)
    monkeypatch.setattr(seed.sys, "argv", ["e2e_seed.py", *argv])
    with pytest.raises(SystemExit) as refused:
        seed.main()
    assert refused.value.code not in (0, None)  # a message code exits with status 1
    assert "refused" in str(refused.value.code)
    assert not stack.exists()  # nothing written
    assert capsys.readouterr().out == ""


def test_the_prices_path_runs_with_both_variables_exactly_true(
    monkeypatch: pytest.MonkeyPatch, stack: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_ci(monkeypatch, "true", "true")
    client = FakeRedis()
    monkeypatch.setattr(seed.redis.Redis, "from_url", lambda _url: client)
    monkeypatch.setattr(seed.sys, "argv", ["e2e_seed.py", "--prices-only"])
    seed.main()
    assert "3 simulated prices" in capsys.readouterr().out
    assert len(client.written) == 6  # one key and one channel per pair


def test_the_users_path_runs_with_both_variables_exactly_true(
    monkeypatch: pytest.MonkeyPatch, stack: Path
) -> None:
    _set_ci(monkeypatch, "true", "true")

    class Engine:
        def dispose(self) -> None:
            return None

    monkeypatch.setattr(seed, "create_engine", lambda _url: Engine())
    monkeypatch.setattr(seed, "seed_user", lambda _engine, label, _keys: {"label": label})
    sample_runs: list[object] = []
    monkeypatch.setattr(seed, "seed_sample_run", sample_runs.append)
    monkeypatch.setattr(seed.sys, "argv", ["e2e_seed.py"])
    seed.main()
    assert len(sample_runs) == 1
    assert [u["label"] for u in json.loads(stack.read_text())] == ["A", "B", "C", "O"]


def test_every_price_the_seed_writes_is_labelled_simulated() -> None:
    client = FakeRedis()
    seed.publish_prices(client)
    assert client.written
    assert {json.loads(value)["source"] for _key, value in client.written} == {"simulated"}
    # And no other label appears anywhere in the script's source.
    labels = set(re.findall(r"[\"']source[\"']\s*:\s*[\"'](\w+)[\"']", SEED.read_text("utf-8")))
    assert labels == {"simulated"}


def _dockerfiles() -> list[Path]:
    skip = {"node_modules", ".venv", ".git"}
    return [
        p for p in ROOT.rglob("Dockerfile*") if not skip.intersection(p.relative_to(ROOT).parts)
    ]


def test_the_seed_is_not_shipped_in_any_image() -> None:
    dockerfiles = _dockerfiles()
    assert {p.relative_to(ROOT).as_posix() for p in dockerfiles} >= {
        "api/Dockerfile",
        "risk/Dockerfile",
        "web/Dockerfile",
        "engine/marketfeed/Dockerfile",
    }
    for dockerfile in dockerfiles:
        for line in dockerfile.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if not words or words[0].upper() not in {"COPY", "ADD"}:
                continue
            sources = [w for w in words[1:-1] if not w.startswith("--")]
            for source in sources:
                # The whole build context would include .github/; so would any .github path.
                assert source not in {".", "./", "*"}, f"{dockerfile}: {line}"
                assert not source.lstrip("./").startswith(".github"), f"{dockerfile}: {line}"
    compose = (ROOT / "infra" / "compose" / "compose.yaml").read_text(encoding="utf-8")
    assert ".github" not in compose  # never mounted into a container either
