"""Pre-start guard for Freqtrade (S1-04, ADR-001). Standard library only.

Runs inside the Freqtrade container before the bot starts and refuses to start unless the
configuration is dry-run, spot-only, without force-entry and without exchange credentials,
and keeps exits on (#122).
Exit code 0 = safe to start; 1 = refused (reasons printed to stderr).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

__all__ = ["APPROVED_PAIRS", "main", "problems"]

# Decisions A13 and A30 (ADR-013). Kept identical to the downloader and recorder lists by a test.
APPROVED_PAIRS = frozenset({"BTC/USDT", "ETH/USDT", "BNB/USDT"})

_CREDENTIAL_FIELDS = ("key", "secret", "password", "uid", "private_key")


# TD-04: order settings belong to the strategy base; a config key would override them.
ORDER_SETTINGS = ("order_types", "order_time_in_force", "unfilledtimeout")


def _order_settings(config: dict[str, Any]) -> list[str]:
    return [
        f"{key} must not be set in the config; the strategy base owns it"
        for key in ORDER_SETTINGS
        if key in config
    ]


def problems(config: dict[str, Any]) -> list[str]:
    found: list[str] = []
    if config.get("dry_run") is not True:
        found.append("dry_run must be exactly true; live trading is not authorised")
    if config.get("force_entry_enable", False) is not False:
        found.append("force_entry_enable must be false; every entry goes through the risk engine")
    if config.get("trading_mode", "spot") != "spot":
        found.append("trading_mode must be spot; leverage and futures are prohibited in v1")
    if config.get("position_adjustment_enable") is not False:
        # ADR-009: position adjustment entries skip confirm_trade_entry (the risk callback).
        found.append(
            "position_adjustment_enable must be exactly false; it bypasses the risk callback"
        )
    # #122: the stop-missing exit (custom_exit) runs only while exit signals are used, and
    # exit_profit_only would hold back a losing exit. A config key overrides the strategy flag.
    if config.get("use_exit_signal", True) is not True:
        found.append("use_exit_signal must be true; the stop-missing exit depends on it")
    if config.get("exit_profit_only", False) is not False:
        found.append("exit_profit_only must be false; it can hold back an exit at a loss")
    found += _order_settings(config)
    if config.get("margin_mode"):
        found.append("margin_mode must not be set; spot only")
    exchange = config.get("exchange")
    if not isinstance(exchange, dict):
        found.append("exchange section is missing")
        return found
    for field in _CREDENTIAL_FIELDS:
        if exchange.get(field):
            found.append(f"exchange.{field} must be empty; no credentials in development")
    allowed = APPROVED_PAIRS
    pairs = set(exchange.get("pair_whitelist", []))
    if not pairs or not pairs <= allowed:
        found.append(f"pair_whitelist must be a subset of {sorted(allowed)}, got {sorted(pairs)}")
    return found


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        sys.stderr.write("usage: validate_config.py <config.json>\n")
        return 1
    try:
        config = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"REFUSED: cannot read config: {exc}\n")
        return 1
    if not isinstance(config, dict):
        sys.stderr.write("REFUSED: config must be a JSON object\n")
        return 1
    found = problems(config)
    for problem in found:
        sys.stderr.write(f"REFUSED: {problem}\n")
    if found:
        return 1
    sys.stdout.write("guard: configuration is dry-run, spot-only and credential-free\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
