"""Synthetic inputs for the S3-04 runner tests: candles, a calibration file and a Freqtrade-shaped
export. Every value is generated here (Decimal, no float); nothing comes from a real run (A32)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Final

from backtest.fills import Candle
from backtest.minutes import MINUTE, Minutes

START: Final = datetime(2026, 1, 1, tzinfo=UTC)
STEP: Final = timedelta(minutes=5)
BASE: Final = {"BTC/USDT": Decimal(60000), "ETH/USDT": Decimal(3000), "BNB/USDT": Decimal(600)}

# A wave of 96 candles: rises 1% of the base per candle for 48 candles, then falls back.
_WAVE: Final = 48


def _offset(index: int) -> Decimal:
    phase = index % (2 * _WAVE)
    steps = phase if phase < _WAVE else 2 * _WAVE - phase
    return Decimal(steps) / Decimal(100)


def candles(pair: str, count: int, *, start: datetime = START) -> list[Candle]:
    """``count`` gapless candles: a deterministic triangle wave around the pair's base price."""
    base = BASE[pair]
    out: list[Candle] = []
    previous = base
    for i in range(count):
        close = (base * (1 + _offset(i + 1) / 10)).quantize(Decimal("0.01"))
        opened = previous
        high = (max(opened, close) * Decimal("1.002")).quantize(Decimal("0.01"))
        low = (min(opened, close) * Decimal("0.998")).quantize(Decimal("0.01"))
        out.append(Candle(start + i * STEP, opened, high, low, close, Decimal(50)))
        previous = close
    return out


def minutes_of(series: Mapping[str, Sequence[Candle]], step: timedelta = STEP) -> Minutes:
    """1-minute candles for every candle of ``series``: the same prices, an even volume."""
    count = step // MINUTE
    split = {
        pair: [
            replace(c, open_time=c.open_time + i * MINUTE, volume=(c.volume or Decimal(0)) / count)
            for c in candles_
            for i in range(count)
        ]
        for pair, candles_ in series.items()
    }
    return Minutes.of(split)


def calibration_toml(pairs: Sequence[str] = tuple(BASE)) -> str:
    lines = ['version = "calibration_test"', 'timeframe = "1m"', ""]
    for pair in pairs:
        lines += [
            f'[slippage."{pair}"]',
            "k = 0.1",
            "alpha = 0.5",
            "trades = 5000",
            "",
            f'[spread."{pair}"]',
            *(f'"{hour}" = 0.0001' for hour in range(24)),
            "",
        ]
    return "\n".join(lines)


def trade(  # noqa: PLR0913 - one field per export column the parser reads
    pair: str,
    opened: datetime,
    closed: datetime,
    open_rate: str,
    close_rate: str,
    *,
    amount: str = "0.01",
    stop: str | None = None,
    reason: str = "exit_signal",
) -> dict[str, Any]:
    return {
        "pair": pair,
        "open_date": opened.isoformat(),
        "close_date": closed.isoformat(),
        "open_rate": open_rate,
        "close_rate": close_rate,
        "amount": amount,
        "exit_reason": reason,
        "stop_loss_abs": stop,
        "is_short": False,
    }


def export(strategy: str, trades: Sequence[dict[str, Any]]) -> str:
    return json.dumps({"strategy": {strategy: {"trades": list(trades)}}})
