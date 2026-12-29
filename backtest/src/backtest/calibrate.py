"""Calibrate slippage (``k``, ``alpha``) and spreads from recorded public data (S3-03).

    DATABASE_URL=postgresql://... uv run python -m backtest.calibrate \\
        --since 2026-12-01T00:00:00+00:00 --until 2026-12-08T00:00:00+00:00

Reads the local recorder tables (``public_trades``, ``orderbook_snapshots``, 1-minute
``candles``; public data, S1-08 and S1-09). For each trade, the impact is its distance from the
mid of the last book snapshot at or before it; slippage is fitted as
``impact / atr = k * (size / volume) ** alpha`` by least squares on the logs (Decimal, precision
28). Half-spreads are medians of ``(ask - bid) / 2 / mid`` by UTC hour of day.

The file names the timeframe of those volumes and ATRs (``1m``); :func:`load_calibration` refuses a
file for another one, or for none, because the costs are only right on the same inputs (TD-46).

The result goes to ``backtest/.private/costs_<utc-date>.toml`` (git-ignored: public-repository
rule A32) with its data window, row counts and a version. Fewer than 1,000 usable trades for any
symbol: the script exits 1 and writes nothing. CI never connects to Binance; it runs the fit on
synthetic data only.
"""

from __future__ import annotations

import argparse
import os
import sys
import tomllib
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from pathlib import Path
from statistics import median
from typing import Any, Final

from backtest.costs import PRECISION, SlippageParams, SpreadTable
from backtest.minutes import TIMEFRAME
from tradecore.money import MoneyError

__all__ = [
    "MIN_TRADES",
    "Observation",
    "fit",
    "load_calibration",
    "main",
    "render",
]

MIN_TRADES: Final = 1_000
PRIVATE_DIR: Final = Path(__file__).resolve().parents[2] / ".private"


@dataclass(frozen=True, slots=True)
class Observation:
    """One recorded trade: its size, the minute's volume and ATR, and its distance from mid."""

    size: Decimal
    volume: Decimal
    atr: Decimal
    impact: Decimal


def fit(observations: Sequence[Observation]) -> tuple[Decimal, Decimal]:
    """Least squares of ``ln(impact/atr)`` on ``ln(size/volume)``: returns ``(k, alpha)``.

    Observations with a zero impact, volume or ATR carry no information on a log scale and are
    skipped. Fewer than two usable points, or no spread in size, cannot be fitted.
    """
    with localcontext() as context:
        context.prec = PRECISION
        points = [
            ((o.size / o.volume).ln(), (o.impact / o.atr).ln())
            for o in observations
            if o.size > 0 and o.volume > 0 and o.atr > 0 and o.impact > 0
        ]
        if len(points) < 2:
            raise MoneyError("too few usable observations to fit")
        n = Decimal(len(points))
        mean_x = sum((x for x, _ in points), Decimal(0)) / n
        mean_y = sum((y for _, y in points), Decimal(0)) / n
        if len({x for x, _ in points}) < 2:
            # Checked on the values themselves: Decimal rounding can leave a tiny, meaningless
            # variance when every size is the same.
            raise MoneyError("sizes do not vary; alpha cannot be fitted")
        var_x = sum(((x - mean_x) ** 2 for x, _ in points), Decimal(0))
        cov = sum(((x - mean_x) * (y - mean_y) for x, y in points), Decimal(0))
        alpha = cov / var_x
        k = (mean_y - alpha * mean_x).exp()
    return +k, +alpha


def _median(values: Sequence[Decimal]) -> Decimal:
    return Decimal(median(values))


def spreads_by_hour(rows: Sequence[tuple[str, datetime, Decimal]]) -> dict[str, dict[int, Decimal]]:
    """``(symbol, time, half-spread fraction)`` rows to medians per symbol and UTC hour."""
    grouped: dict[str, dict[int, list[Decimal]]] = defaultdict(lambda: defaultdict(list))
    for symbol, at, half in rows:
        grouped[symbol][at.astimezone(UTC).hour].append(half)
    return {s: {h: _median(v) for h, v in hours.items()} for s, hours in grouped.items()}


def render(  # noqa: PLR0913 - every field of the calibration file
    *,
    version: str,
    since: datetime,
    until: datetime,
    params: Mapping[str, tuple[Decimal, Decimal]],
    counts: Mapping[str, int],
    spreads: Mapping[str, Mapping[int, Decimal]],
) -> str:
    """The calibration file (TOML). Decimals are written as TOML numbers from their exact text."""
    lines = [
        "# Calibration output (S3-03). Private: never committed (A32).",
        f'version = "{version}"',
        f'since = "{since.isoformat()}"',
        f'until = "{until.isoformat()}"',
        f'timeframe = "{TIMEFRAME}"',
        "",
    ]
    for symbol in sorted(params):
        k, alpha = params[symbol]
        lines += [
            f'[slippage."{symbol}"]',
            f"k = {k}",
            f"alpha = {alpha}",
            f"trades = {counts[symbol]}",
            "",
            f'[spread."{symbol}"]',
            *(f'"{hour}" = {value}' for hour, value in sorted(spreads.get(symbol, {}).items())),
            "",
        ]
    return "\n".join(lines)


def load_calibration(path: Path, symbol: str) -> tuple[SlippageParams, SpreadTable]:
    """Read one symbol's slippage parameters and the spread table from a calibration file."""
    with path.open("rb") as handle:
        data = tomllib.load(handle, parse_float=Decimal)
    if data.get("timeframe") != TIMEFRAME:
        raise MoneyError(
            f"the calibration's timeframe is {data.get('timeframe')!r}, not {TIMEFRAME!r}:"
            " run backtest.calibrate again"
        )
    try:
        params = data["slippage"][symbol]
        slippage = SlippageParams(
            Decimal(params["k"]), Decimal(params["alpha"]), str(data["version"])
        )
        spreads = {
            name: {int(hour): Decimal(value) for hour, value in hours.items()}
            for name, hours in data["spread"].items()
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise MoneyError(f"calibration file is missing {exc}") from None
    return slippage, SpreadTable(spreads)


Loader = Callable[
    [datetime, datetime], tuple[dict[str, list[Observation]], list[tuple[str, datetime, Decimal]]]
]


def _load_from_database(
    since: datetime, until: datetime
) -> tuple[
    dict[str, list[Observation]], list[tuple[str, datetime, Decimal]]
]:  # pragma: no cover - needs a recorder database: test_calibrate_db.py
    import psycopg  # noqa: PLC0415

    url = os.environ.get("DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://", 1)
    if not url:
        raise SystemExit("DATABASE_URL is not set")
    observations: dict[str, list[Observation]] = defaultdict(list)
    spreads: list[tuple[str, datetime, Decimal]] = []
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT symbol, exchange_ts, (bids->0->>0)::numeric, (asks->0->>0)::numeric"
            " FROM orderbook_snapshots WHERE exchange_ts >= %s AND exchange_ts < %s"
            " ORDER BY symbol, exchange_ts, last_update_id",
            (since, until),
        )
        book_times: dict[str, list[datetime]] = defaultdict(list)  # in order, for the search below
        mids: dict[str, list[Decimal]] = defaultdict(list)
        for symbol, at, bid, ask in cur.fetchall():
            mid = (bid + ask) / 2
            book_times[symbol].append(at)
            mids[symbol].append(mid)
            spreads.append((symbol, at, (ask - bid) / 2 / mid))
        cur.execute(
            "SELECT symbol, open_time, high, low, close, volume FROM candles"
            " WHERE timeframe = '1m' AND open_time >= %s - interval '15 minutes'"
            " AND open_time < %s ORDER BY symbol, open_time",
            (since, until),
        )
        minutes: dict[tuple[str, datetime], tuple[Decimal, Decimal]] = {}
        series: dict[str, list[Any]] = defaultdict(list)
        for row in cur.fetchall():
            series[row[0]].append(row)
        for symbol, rows in series.items():
            for i in range(14, len(rows)):
                window = rows[i - 13 : i + 1]
                trs = [
                    max(
                        r[2] - r[3],
                        abs(r[2] - rows[i - 14 + j][4]),
                        abs(r[3] - rows[i - 14 + j][4]),
                    )
                    for j, r in enumerate(window)
                ]
                minutes[(symbol, rows[i][1])] = (rows[i][5], sum(trs) / 14)
        with conn.cursor(name="calibrate_trades") as trades:  # streamed: a week is many trades
            trades.itersize = 10_000
            trades.execute(
                "SELECT symbol, exchange_ts, price, amount FROM public_trades"
                " WHERE exchange_ts >= %s AND exchange_ts < %s ORDER BY symbol, exchange_ts",
                (since, until),
            )
            for symbol, at, price, amount in trades:
                minute = at.replace(second=0, microsecond=0)
                volume_atr = minutes.get((symbol, minute))
                earlier = bisect_right(book_times[symbol], at)  # books at or before the trade
                if volume_atr is None or not earlier:
                    continue
                observations[symbol].append(
                    Observation(
                        amount, volume_atr[0], volume_atr[1], abs(price - mids[symbol][earlier - 1])
                    )
                )
    return observations, spreads


def main(
    argv: Sequence[str] | None = None, loader: Loader | None = None, out_dir: Path = PRIVATE_DIR
) -> int:
    parser = argparse.ArgumentParser(prog="python -m backtest.calibrate")
    parser.add_argument("--since", required=True, type=datetime.fromisoformat)
    parser.add_argument("--until", required=True, type=datetime.fromisoformat)
    args = parser.parse_args(argv)
    if args.since.tzinfo is None or args.until.tzinfo is None or args.since >= args.until:
        sys.stderr.write("calibrate: --since must be before --until, both with a time zone\n")
        return 2
    observations, spread_rows = (loader or _load_from_database)(args.since, args.until)
    short = sorted(s for s, rows in observations.items() if len(rows) < MIN_TRADES)
    if not observations or short:
        sys.stderr.write(
            f"calibrate: fewer than {MIN_TRADES} usable trades for {short or 'every symbol'};"
            " nothing written\n"
        )
        return 1
    try:
        params = {symbol: fit(rows) for symbol, rows in observations.items()}
    except MoneyError as exc:
        sys.stderr.write(f"calibrate: {exc}; nothing written\n")
        return 1
    stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
    text = render(
        version=f"calibration_{stamp}",
        since=args.since,
        until=args.until,
        params=params,
        counts={s: len(rows) for s, rows in observations.items()},
        spreads=spreads_by_hour(spread_rows),
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"costs_{stamp}.toml"
    target.write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(f"calibrate: wrote {target.name}\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
