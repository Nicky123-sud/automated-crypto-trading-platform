"""GET /api/v1/environment (S2-16 Part A, #277), without services."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tradeapi.app import create_app
from tradecore import environment_source

from .conftest import make_settings
from .test_read_endpoints_unit import client_for

CONFIG = Path(__file__).resolve().parents[2] / "engine/config/config.dry-run.json"


def read(**settings: Any) -> dict[str, Any]:
    with client_for(uuid.uuid4(), **settings) as client:
        response = client.get("/api/v1/environment")
    assert response.status_code == 200
    # No host, URL, path or key: only fixed words, the exchange's name and the time.
    assert not re.search(r"://|\.vision|\.com|\.json|/opt", response.text)
    body: dict[str, Any] = response.json()
    return body


def declared(mode: str, config: Path = CONFIG) -> dict[str, Any]:
    return read(TRADING_MODE=mode, TRADEPLAT_ENGINE_CONFIG=str(config))


def test_paper_trading_is_verified_against_the_bots_configuration() -> None:
    body = declared("paper")
    assert body.pop("checked_at").endswith("+00:00")
    assert body == {"mode": "paper", "verified": True, "exchange": None, "reasons": []}


def test_nothing_configured_is_unverified() -> None:
    body = read()
    assert (body["mode"], body["verified"], body["reasons"]) == (
        "unverified",
        False,
        ["mode_unset"],
    )


def test_a_live_mode_does_not_exist() -> None:
    assert declared("live")["reasons"] == ["mode_unknown"]


@pytest.mark.parametrize("content", ["", "[]", "{", '{"a": 1' + " " * 1_000_001 + "}"])
def test_an_unreadable_configuration_is_unverified(tmp_path: Path, content: str) -> None:
    path = tmp_path / "c.json"
    assert declared("paper", path)["reasons"] == ["engine_config_unreadable"]
    path.write_text(content)
    assert declared("paper", path)["reasons"] == ["engine_config_unreadable"]


def test_a_change_to_the_bots_configuration_shows_at_once(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    path.write_text(CONFIG.read_text())
    settings = {"TRADING_MODE": "paper", "TRADEPLAT_ENGINE_CONFIG": str(path)}
    with client_for(uuid.uuid4(), **settings) as client:
        assert client.get("/api/v1/environment").json()["mode"] == "paper"
        path.write_text(json.dumps(json.loads(CONFIG.read_text()) | {"dry_run": False}))
        body = client.get("/api/v1/environment").json()
    assert (body["mode"], body["reasons"]) == ("unverified", ["engine_config_refused"])


def test_a_check_that_fails_answers_unverified(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_facts: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(environment_source, "verify", broken)
    assert declared("paper")["reasons"] == ["check_failed"]


def test_signed_out_callers_get_401() -> None:
    with TestClient(create_app(make_settings(), checks={})) as client:
        assert client.get("/api/v1/environment").status_code in {401, 503}
