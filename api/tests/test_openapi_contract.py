"""The committed ``api/openapi.json`` matches the code (S2-08). Regenerate it with
``uv run python api/scripts/export_openapi.py`` when the API changes."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "export_openapi.py"
COMMITTED = Path(__file__).resolve().parents[1] / "openapi.json"


def test_the_committed_openapi_schema_is_current() -> None:
    spec = importlib.util.spec_from_file_location("export_openapi", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    current = module.render()
    committed = COMMITTED.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert committed == current, "api/openapi.json is stale: run api/scripts/export_openapi.py"
    assert "/api/v1/owner/ping" not in current  # test-only routes stay out of the contract
    for path in (
        "/api/v1/candles",
        "/api/v1/prices",
        "/api/v1/portfolio",
        "/api/v1/halt",
        "/api/v1/halt/all",
        "/api/v1/metrics",
        "/api/v1/system/market-data",
    ):
        assert path in current
