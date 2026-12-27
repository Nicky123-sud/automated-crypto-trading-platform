"""TD-38 (#318) K-3: the compose stack renders in both caller-key modes.

``docker compose config`` renders the files without starting anything (no daemon is needed).
Every value is a throwaway generated per test run, compose is given an empty ``--env-file`` so a
real ``infra/compose/.env`` is never read, and no rendered value is ever printed.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "infra" / "compose" / "compose.yaml"
KEYS = ROOT / "infra" / "compose" / "compose.caller-keys.yaml"
REQUIRED = (
    "API_DB_PASSWORD",
    "AUTH_HMAC_KEY",
    "FREQTRADE_API_PASSWORD",
    "FREQTRADE_API_USERNAME",
    "FREQTRADE_JWT_SECRET",
    "PII_KEK",
    "POSTGRES_PASSWORD",
    "RISK_DB_PASSWORD",
    "RISK_SERVICE_KEY",
    "TOTP_KEK",
)
# Names the caller's own shell may set that would change what compose renders.
OURS = (*REQUIRED, "RISK_SERVICE_KEYS_FILE", "RISK_BOT_KEY", "RISK_BOT_KEY_ID")

DOCKER = shutil.which("docker.exe") or shutil.which("docker")  # Windows ships both
pytestmark = pytest.mark.skipif(DOCKER is None, reason="needs the docker CLI (CI has it)")


def render(
    tmp_path: Path, *files: Path, extra: dict[str, str] | None = None
) -> tuple[int, dict[str, Any], dict[str, str]]:
    assert DOCKER is not None
    values = {name: secrets.token_urlsafe(24) for name in REQUIRED} | (extra or {})
    env = {k: v for k, v in os.environ.items() if k not in OURS} | values
    env["MSYS2_ENV_CONV_EXCL"] = "*"  # Git Bash on Windows must not rewrite values
    empty = tmp_path / "empty.env"
    empty.write_text("", encoding="utf-8")
    command = [DOCKER, "compose", "--env-file", str(empty)]
    for file in files:
        command += ["-f", str(file)]
    done = subprocess.run(  # noqa: S603 - a fixed docker command, no shell
        [*command, "config", "--format", "json"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    return done.returncode, json.loads(done.stdout) if done.returncode == 0 else {}, values


def environment(config: dict[str, Any], service: str) -> dict[str, str]:
    return {k: str(v) for k, v in (config["services"][service].get("environment") or {}).items()}


def holders(config: dict[str, Any], value: str) -> list[str]:
    return sorted(s for s in config["services"] if value in environment(config, s).values())


def test_single_key_mode_renders_as_before(tmp_path: Path) -> None:
    code, config, values = render(tmp_path, MAIN)
    assert code == 0
    shared = values["RISK_SERVICE_KEY"]
    assert holders(config, shared) == ["freqtrade", "risk"]
    assert "RISK_SERVICE_KEYS_FILE" not in environment(config, "risk")
    assert environment(config, "freqtrade").get("RISK_SERVICE_KEY_ID", "") == ""
    assert "secrets" not in config["services"]["risk"]


def test_every_application_container_has_the_same_hardening(tmp_path: Path) -> None:
    """TD-53: all but the two stores, whose official images start as root and then step down."""
    code, config, _ = render(tmp_path, MAIN, extra={"COMPOSE_PROFILES": "*"})
    assert code == 0
    services = {name: s for name, s in config["services"].items() if name not in ("db", "redis")}
    ours = {"api", "risk", "marketfeed", "practicefeed", "web"}
    assert set(services) >= ours | {"freqtrade"}  # the optional profiles too
    for name, service in services.items():
        assert service.get("cap_drop") == ["ALL"], name
        assert not service.get("cap_add"), name
        assert not service.get("privileged"), name
        assert service.get("security_opt") == ["no-new-privileges:true"], name


def test_a_keys_file_in_the_environment_alone_does_not_switch_the_mode(tmp_path: Path) -> None:
    """Without the override file nothing passes the map on: one mode at a time, never half."""
    code, config, _ = render(tmp_path, MAIN, extra={"RISK_SERVICE_KEYS_FILE": str(tmp_path)})
    assert code == 0
    assert "RISK_SERVICE_KEYS_FILE" not in environment(config, "risk")


def test_per_account_mode_mounts_the_map_for_the_risk_service_only(tmp_path: Path) -> None:
    key_map = tmp_path / "caller-keys.json"
    key_map.write_text("{}", encoding="utf-8")  # contents are not read by compose
    bot_key = secrets.token_urlsafe(32)
    extra = {
        "RISK_SERVICE_KEYS_FILE": str(key_map),
        "RISK_BOT_KEY": bot_key,
        "RISK_BOT_KEY_ID": "bot-one",
    }
    code, config, values = render(tmp_path, MAIN, KEYS, extra=extra)
    assert code == 0
    risk, bot = environment(config, "risk"), environment(config, "freqtrade")
    assert risk["RISK_SERVICE_KEYS_FILE"] == "/run/secrets/risk_service_keys"
    assert [s["source"] for s in config["services"]["risk"]["secrets"]] == ["risk_service_keys"]
    others = [s for s in config["services"] if s != "risk"]
    assert all("secrets" not in config["services"][s] for s in others)  # the map: risk only
    assert (bot["RISK_SERVICE_KEY"], bot["RISK_SERVICE_KEY_ID"]) == (bot_key, "bot-one")
    shared = values["RISK_SERVICE_KEY"]
    assert holders(config, shared) == ["risk"]  # the bot never receives the shared key
    assert holders(config, bot_key) == ["freqtrade"]


@pytest.mark.parametrize("missing", ["RISK_SERVICE_KEYS_FILE", "RISK_BOT_KEY", "RISK_BOT_KEY_ID"])
def test_per_account_mode_without_one_name_does_not_render(tmp_path: Path, missing: str) -> None:
    key_map = tmp_path / "caller-keys.json"
    key_map.write_text("{}", encoding="utf-8")
    extra = {
        "RISK_SERVICE_KEYS_FILE": str(key_map),
        "RISK_BOT_KEY": secrets.token_urlsafe(32),
        "RISK_BOT_KEY_ID": "bot-one",
    }
    del extra[missing]
    code, _, _ = render(tmp_path, MAIN, KEYS, extra=extra)
    assert code != 0  # compose stops before anything starts, never a half-configured stack
