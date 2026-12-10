"""A Freqtrade strategy as a walk-forward intent source (S3-06; ``backtest.walkforward.Source``).

For each call (one period, one parameter variant) :class:`FreqtradeSource`:

1. writes the candles it was handed (never one at or after the period's end: the walk-forward
   guarantees that), the config and the strategy into a fresh temporary work directory
   (``freqtrade_job.prepare``);
2. writes the variant as Freqtrade's parameter file next to the strategy
   (``<strategy file>.json``, ``{"strategy_name": ..., "params": {"buy": {...}}}``), which
   Freqtrade applies when the backtest starts;
3. runs ``freqtrade backtesting`` on the period in the pinned image, ``--network none``, the guard
   first (``freqtrade_job.run_in_docker``), and reads the export (``intents.from_freqtrade``).

The parameter file and every export live only in that temporary directory, which is deleted
after the call: tuned values never reach the repository (A32). Values are written from their
Decimal or int text; no float is involved here (NEW-6).
"""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Final

from backtest.fills import Candle
from backtest.freqtrade_job import MARKETS, prepare, run_in_docker
from backtest.intents import Intent, from_freqtrade

__all__ = ["PARAMETER_SPACE", "Backtester", "FreqtradeSource", "parameter_file"]

PARAMETER_SPACE: Final = "buy"  # the space the strategies declare their tuned parameters in
_NAME: Final = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

Backtester = Callable[[Path, str, datetime, datetime], str]


def _number(value: Decimal | int) -> str:
    if isinstance(value, bool) or not isinstance(value, Decimal | int):
        raise TypeError("parameter values are Decimal or int (no float, NEW-6)")
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError("parameter values must be finite")
    return format(value, "f") if isinstance(value, Decimal) else str(value)


def parameter_file(strategy: str, params: Mapping[str, Decimal | int]) -> str:
    """Freqtrade's parameter file for one variant, with every number written from its text."""
    items = []
    for name, value in sorted(params.items()):
        if not _NAME.match(name):
            raise ValueError(f"{name!r} is not a parameter name")
        items.append(f"{json.dumps(name)}: {_number(value)}")
    body = "{" + ", ".join(items) + "}"
    return (
        "{"
        f'"strategy_name": {json.dumps(strategy)}, '
        f'"params": {{{json.dumps(PARAMETER_SPACE)}: {body}}}'
        "}\n"
    )


@dataclass(frozen=True)
class FreqtradeSource:
    """Calls Freqtrade once per period and variant; satisfies ``walkforward.Source``."""

    strategy: str  # the class name
    strategy_file: Path
    timeframe: str
    wallet: int  # Freqtrade's simulated wallet, the same as the walk-forward's start balance
    markets: Path = MARKETS
    backtest: Backtester = run_in_docker

    def __call__(
        self,
        candles: Mapping[str, Sequence[Candle]],
        params: Mapping[str, Decimal | int],
        start: datetime,
        end: datetime,
    ) -> Sequence[Intent]:
        with tempfile.TemporaryDirectory(prefix="walkforward-") as tmp:
            workdir = Path(tmp)
            prepare(
                workdir,
                candles,
                self.timeframe,
                self.wallet,
                self.strategy_file,
                markets=self.markets,
            )
            target = workdir / "strategies" / self.strategy_file.with_suffix(".json").name
            target.write_text(parameter_file(self.strategy, params), encoding="utf-8")
            export = self.backtest(workdir, self.strategy, start, end)
        return from_freqtrade(export, strategy=self.strategy)
