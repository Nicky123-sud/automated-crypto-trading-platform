"""Write the API's OpenAPI schema to ``api/openapi.json`` (S2-08), for the web client (S2-09).

    uv run python api/scripts/export_openapi.py

The schema is built from the production route set (no test-only routes) with placeholder settings:
no connection is opened and no secret is read. Output is deterministic (sorted keys, two-space
indent, trailing newline); ``api/tests/test_openapi_contract.py`` fails when the committed file
differs from what the code produces.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from tradeapi.app import create_app
from tradeapi.settings import Settings

OUTPUT = Path(__file__).resolve().parents[1] / "openapi.json"

# Placeholders only: nothing connects, and none of these is a real credential.
_PLACEHOLDERS = {
    "DATABASE_URL": "postgresql+psycopg://schema:placeholder@127.0.0.1:1/none",
    "REDIS_URL": "redis://127.0.0.1:1/0",
    "TOTP_KEK": "A" * 43 + "=",
    "AUTH_HMAC_KEY": "placeholder-hmac-key-for-the-schema-only",
    "PII_KEK": "A" * 43 + "=",  # TD-07; a placeholder, never used to encrypt anything
    "env": "production",
}


def schema() -> dict[str, Any]:
    app = create_app(Settings.model_validate(_PLACEHOLDERS), checks={})
    return app.openapi()


def render() -> str:
    return json.dumps(schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    OUTPUT.write_text(render(), encoding="utf-8", newline="\n")
    sys.stdout.write(f"wrote {OUTPUT.name}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
