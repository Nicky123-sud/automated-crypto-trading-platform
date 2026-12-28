"""Run one Freqtrade backtest inside the pinned image, from local candles (S3-04 decision 2).

:func:`prepare` writes the period's candles (Freqtrade's JSON OHLCV format) and a backtest config
into a fresh work directory. The config is derived from ``engine/config/config.dry-run.json``
(``dry_run`` true, spot, no credentials, the approved pairs only) and is checked by the same dry-run
guard as the bot (``engine/guard/validate_config.py``) **before** Freqtrade starts.

:func:`run_in_docker` runs ``freqtrade backtesting`` in the image ``infra/compose/compose.yaml``
pins (no ``latest``), with the strategy base, ``tradecore`` and the risk ceiling mounted read-only,
exactly like the compose service. It returns the export text, or raises :class:`FreqtradeError`
(non-zero exit, timeout, no export). Freqtrade's log is kept in the work directory:
:func:`refused_entries` counts in it the entries the strategy base refused, by reason (S3-16).

**No exchange call** (S3-04 decision 2): the container runs with ``--network none``. Freqtrade's
market metadata comes from a committed snapshot of Binance's public ``exchangeInfo`` for the three
approved pairs (``backtest/markets/``), served inside the container on ``127.0.0.1`` and named in
the backtest config's ``ccxt_config``. The same snapshot gives :func:`rules_from_snapshot` the
exchange rules the re-fill uses, so Freqtrade and the realism layer see the same filters.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess  # nosec B404 - runs the pinned Docker image with a fixed argument list
import zipfile
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from backtest.fills import Candle
from tradecore.money import SymbolRules

__all__ = [
    "REPO_ROOT",
    "FreqtradeError",
    "export_text",
    "pinned_image",
    "prepare",
    "refused_entries",
    "rules_from_snapshot",
    "run_in_docker",
]

REPO_ROOT: Final = Path(__file__).resolve().parents[3]
MARKETS: Final = REPO_ROOT / "backtest" / "markets" / "binance_spot_exchange_info_2026-12-28.json"
MARKET_PORT: Final = 18080
MARKET_URL: Final = f"http://127.0.0.1:{MARKET_PORT}/api/v3"
DRY_RUN_CONFIG: Final = REPO_ROOT / "engine" / "config" / "config.dry-run.json"
COMPOSE: Final = REPO_ROOT / "infra" / "compose" / "compose.yaml"
TIMEOUT_SECONDS: Final = 1800
LOG_NAME: Final = "freqtrade.log"
_IMAGE: Final = re.compile(r"^\s*image:\s*(freqtradeorg/freqtrade:\S+@sha256:[0-9a-f]{64})\s*$")


# What engine.strategy.base logs for each refusal, with a reason or the name of an error.
_REFUSED: Final = re.compile(r"entry_refused stage=(?:size|approve) (?:reason|error)=(\S+)")
MAX_OPEN_TRADES: Final = "max_open_trades"


class FreqtradeError(RuntimeError):
    """The backtest did not produce an export; no report is written."""


def pinned_image(compose: Path = COMPOSE) -> str:
    """The Freqtrade image with its digest, from the compose file (the one pin)."""
    for line in compose.read_text(encoding="utf-8").splitlines():
        match = _IMAGE.match(line)
        if match:
            return match.group(1)
    raise FreqtradeError("no pinned freqtrade image (name@sha256) in the compose file")


def _ohlcv(candles: Sequence[Candle]) -> list[list[Any]]:
    """Freqtrade's JSON format: [ms, open, high, low, close, volume]. Freqtrade reads floats; the
    strings are written from Decimal here and never come back into this package."""
    return [
        [
            int(c.open_time.timestamp()) * 1000,
            str(c.open),
            str(c.high),
            str(c.low),
            str(c.close),
            str(c.volume if c.volume is not None else 0),
        ]
        for c in candles
    ]


def _config(pairs: Sequence[str], timeframe: str, wallet: int) -> dict[str, Any]:
    base = json.loads(DRY_RUN_CONFIG.read_text(encoding="utf-8"))
    config = {
        key: base[key]
        for key in (
            "dry_run",
            "trading_mode",
            "force_entry_enable",
            "position_adjustment_enable",
            "max_open_trades",
            "stake_currency",
            "stake_amount",
        )
    }
    config.update(
        {
            "dry_run_wallet": wallet,
            "timeframe": timeframe,
            "dataformat_ohlcv": "json",
            "entry_pricing": {"price_side": "same", "use_order_book": False},
            "exit_pricing": {"price_side": "same", "use_order_book": False},
            "exchange": {
                "name": "binance",
                "key": "",
                "secret": "",  # nosec B105 - an empty placeholder: backtests use no exchange key
                # The committed exchangeInfo snapshot, served inside the container (no network).
                "ccxt_config": {
                    "urls": {"api": {"public": MARKET_URL}},
                    "options": base["exchange"]["ccxt_config"]["options"],
                },
                "pair_whitelist": list(pairs),
                "pair_blacklist": [],
            },
            "pairlists": [{"method": "StaticPairList"}],
        }
    )
    return config


def prepare(  # noqa: PLR0913 - the work directory, the data, the strategy and the markets
    workdir: Path,
    candles: Mapping[str, Sequence[Candle]],
    timeframe: str,
    wallet: int,
    strategy_file: Path,
    *,
    markets: Path = MARKETS,
) -> dict[str, Any]:
    """Write data, config and the strategy into ``workdir``; return the config written."""
    data = workdir / "data" / "binance"
    data.mkdir(parents=True)
    for pair, series in candles.items():
        name = pair.replace("/", "_")
        (data / f"{name}-{timeframe}.json").write_text(json.dumps(_ohlcv(series)))
    config = _config(sorted(candles), timeframe, wallet)
    (workdir / "config.json").write_text(json.dumps(config, indent=2))
    market = workdir / "market" / "api" / "v3"
    market.mkdir(parents=True)
    shutil.copy2(markets, market / "exchangeInfo")
    strategies = workdir / "strategies"
    strategies.mkdir()
    shutil.copy2(strategy_file, strategies / strategy_file.name)
    (workdir / "results").mkdir()
    return config


def rules_from_snapshot(path: Path, pairs: Sequence[str]) -> dict[str, SymbolRules]:
    """Tick, step and minimums per pair from an ``exchangeInfo`` snapshot (Decimal from text)."""
    data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    by_symbol = {s["symbol"]: s for s in data.get("symbols", [])}
    rules: dict[str, SymbolRules] = {}
    for pair in pairs:
        entry = by_symbol.get(pair.replace("/", ""))
        if entry is None:
            raise FreqtradeError(f"no exchange rules for {pair} in {path.name}")
        filters = {f["filterType"]: f for f in entry["filters"]}
        notional = filters.get("NOTIONAL") or filters.get("MIN_NOTIONAL")
        if "PRICE_FILTER" not in filters or "LOT_SIZE" not in filters or notional is None:
            raise FreqtradeError(f"{pair}: the snapshot lacks a price, lot or notional filter")
        rules[pair] = SymbolRules(
            pair,
            Decimal(filters["PRICE_FILTER"]["tickSize"]).normalize(),
            Decimal(filters["LOT_SIZE"]["stepSize"]).normalize(),
            Decimal(filters["LOT_SIZE"]["minQty"]).normalize(),
            Decimal(notional["minNotional"]).normalize(),
        )
    return rules


def export_text(results: Path) -> str:
    """The backtest result JSON Freqtrade wrote (a .json, or the result inside a .zip)."""
    candidates = sorted(results.glob("backtest-result-*"), key=lambda p: p.stat().st_mtime)
    candidates = [p for p in candidates if not p.name.endswith((".meta.json", "_config.json"))]
    if not candidates:
        raise FreqtradeError("Freqtrade wrote no backtest export")
    latest = candidates[-1]
    if latest.suffix == ".zip":
        with zipfile.ZipFile(latest) as archive:
            names = [
                n
                for n in archive.namelist()
                if n.endswith(".json") and not n.endswith(("_config.json", ".meta.json"))
            ]
            if not names:
                raise FreqtradeError("the export archive holds no result")
            return archive.read(sorted(names, key=len)[0]).decode("utf-8")
    return latest.read_text(encoding="utf-8")


def refused_entries(workdir: Path, export: str, strategy: str) -> dict[str, int] | None:
    """Entries refused, by reason, or ``None`` if this run kept no log (a reused export).

    One count per refused try. A signal that lasts is tried again on every candle, so this is not
    a number of lost trades. ``max_open_trades`` is Freqtrade's own count of the signals it dropped
    because a position was already open in another pair.
    """
    log = workdir / LOG_NAME
    if not log.is_file():
        return None
    counts = Counter(_REFUSED.findall(log.read_text(encoding="utf-8")))
    dropped = json.loads(export)["strategy"][strategy].get("rejected_signals", 0)
    if dropped:
        counts[MAX_OPEN_TRADES] = int(dropped)
    return dict(sorted(counts.items()))


def _timerange(start: datetime, end: datetime) -> str:
    return f"{int(start.timestamp())}-{int(end.timestamp())}"


def run_in_docker(  # noqa: PLR0913 - the work directory, the strategy and the period
    workdir: Path,
    strategy: str,
    start: datetime,
    end: datetime,
    *,
    image: str | None = None,
    timeout: int = TIMEOUT_SECONDS,
) -> str:
    """``freqtrade backtesting`` in the pinned image, guard first; the export text."""
    mounts = {
        workdir.resolve(): "/work",
        REPO_ROOT / "engine" / "guard": "/guard",
        REPO_ROOT / "engine" / "strategy": "/opt/engine/strategy",
        REPO_ROOT / "libs" / "tradecore" / "src" / "tradecore": "/opt/tradecore/tradecore",
        REPO_ROOT / "config" / "risk.toml": "/opt/config/risk.toml",
    }
    volume_args: list[str] = []
    for source, target in mounts.items():
        mode = "rw" if target == "/work" else "ro"
        volume_args += ["-v", f"{source}:{target}:{mode}"]
    script = (
        f"(python -m http.server {MARKET_PORT} --bind 127.0.0.1 --directory /work/market"
        " >/dev/null 2>&1 &) && sleep 1 && "
        "python /guard/validate_config.py /work/config.json && "
        "exec freqtrade backtesting --config /work/config.json"
        f" --strategy {strategy} --strategy-path /work/strategies"
        " --datadir /work/data/binance --userdir /work"
        f" --timerange {_timerange(start, end)}"
        " --export trades --export-directory /work/results"
    )
    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "-e",
        "PYTHONPATH=/opt:/opt/tradecore",
        "-e",
        "TRADEPLAT_RISK_CONFIG=/opt/config/risk.toml",
        *volume_args,
        "--entrypoint",
        "sh",
        image or pinned_image(),
        "-c",
        script,
    ]
    try:
        completed = subprocess.run(  # noqa: S603  # nosec B603 - fixed arguments, no shell
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise FreqtradeError(f"Freqtrade timed out after {timeout} s") from None
    if completed.returncode != 0:
        tail = "\n".join((completed.stderr or completed.stdout).splitlines()[-15:])
        raise FreqtradeError(f"Freqtrade exited {completed.returncode}:\n{tail}")
    (workdir / LOG_NAME).write_text(completed.stdout + completed.stderr, encoding="utf-8")
    return export_text(workdir / "results")
