"""TD-52 and TD-15: every image we build is scanned, without the Docker socket, and the signed-in
ZAP scan counts only when it really was signed in and leaked nothing."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_WORKFLOW = (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
SESSION = "/api/v1/auth/session"


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


zap_session = _load(_ROOT / ".github" / "scripts" / "zap_session.py")


def _images_job() -> str:
    found = re.search(r"^  images:\n(.*?)^  \w[\w-]*:\n", _WORKFLOW, re.M | re.S)
    assert found is not None
    return found.group(1)


def test_every_dockerfile_is_built_and_scanned() -> None:
    skipped = {"node_modules", ".venv", ".git"}
    ours = {
        path.relative_to(_ROOT).as_posix()
        for path in _ROOT.rglob("Dockerfile*")
        if not skipped & set(path.parts)
    }
    job = _images_job()
    built = dict(re.findall(r"docker build -f (\S+) .*?-t (\S+:ci) ", job))
    assert set(built) == ours
    scanned = re.search(r"for image in ([^;]+); do", job)
    assert scanned is not None
    assert sorted(scanned.group(1).split()) == sorted(built.values())


def test_no_scanner_gets_the_docker_socket() -> None:
    assert "docker.sock" not in _WORKFLOW


def _record(*visits: tuple[str, str]) -> dict[str, Any]:
    return {"visits": [{"path": p, "status": s} for p, s in visits]}


GOOD = _record((SESSION, "200"), ("/", "200"), ("/api/v1/portfolio", "200"), (SESSION, "200"))


def test_a_scan_signed_in_from_start_to_end_counts() -> None:
    assert zap_session.session_problems(GOOD) == []


@pytest.mark.parametrize(
    "record",
    [
        None,
        {},
        {"visits": []},
        _record((SESSION, "401"), ("/api/v1/portfolio", "401"), (SESSION, "401")),
        _record((SESSION, "200"), ("/api/v1/portfolio", "403"), (SESSION, "200")),
        _record((SESSION, "200"), ("/api/v1/portfolio", "200")),  # never checked at the end
        _record((SESSION, "200"), ("/api/v1/portfolio", "200"), (SESSION, "401")),
        _record((SESSION, "200"), ("/", "200"), (SESSION, "200")),  # no account read
        _record((SESSION, "none"), ("/api/v1/portfolio", "none"), (SESSION, "none")),
    ],
)
def test_any_other_scan_does_not_count(record: object) -> None:
    assert zap_session.session_problems(record)


def _files(tmp_path: Path, record: object = GOOD) -> tuple[Path, Path, Path, Path]:
    folder = tmp_path / "zap"
    folder.mkdir()
    (folder / "signed-in.json").write_text(json.dumps(record), encoding="utf-8")
    (folder / "report.html").write_text("<p>no High alert</p>", encoding="utf-8")
    output, session, users = (tmp_path / n for n in ("out.log", "session.json", "users.json"))
    output.write_text("PASS: 60\n", encoding="utf-8")
    session.write_text(json.dumps({"cookie": "c00kie-value", "account_id": "a"}), encoding="utf-8")
    user = {"email": "u@example.invalid", "password": "pw-value", "totp_secret": "TOTPVALUE"}
    users.write_text(json.dumps([user]), encoding="utf-8")
    return folder, output, session, users


def test_a_clean_signed_in_scan_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert zap_session.check(*_files(tmp_path)) == 0
    assert "4 reads, every one answered 200" in capsys.readouterr().out


def test_a_missing_record_fails(tmp_path: Path) -> None:
    files = _files(tmp_path)
    (files[0] / "signed-in.json").unlink()
    assert zap_session.check(*files) == 1


@pytest.mark.parametrize("secret", ["c00kie-value", "pw-value", "TOTPVALUE", "u@example.invalid"])
@pytest.mark.parametrize("where", ["report", "output"])
def test_a_leaked_secret_fails_is_deleted_and_is_never_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], secret: str, where: str
) -> None:
    files = _files(tmp_path)
    target = files[0] / "report.html" if where == "report" else files[1]
    target.write_text(f"evidence: {secret}", encoding="utf-8")
    assert zap_session.check(*files) == 1
    assert not target.exists()
    assert secret not in capsys.readouterr().out
