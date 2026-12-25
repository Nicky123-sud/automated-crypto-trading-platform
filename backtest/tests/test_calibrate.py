"""Calibration on synthetic data only (S3-03): CI never connects to Binance."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
from pathlib import Path

import pytest
from backtest.calibrate import (
    MIN_TRADES,
    Observation,
    fit,
    load_calibration,
    main,
    spreads_by_hour,
)

from tradecore.money import MoneyError

D = Decimal
SINCE = datetime(2026, 12, 1, tzinfo=UTC)
UNTIL = SINCE + timedelta(days=7)


def synthetic(
    k: Decimal, alpha: Decimal, n: int, noise_permille: int, seed: int
) -> list[Observation]:
    """Trades whose impact follows k * atr * (size/volume)**alpha, with bounded noise."""
    rng = random.Random(seed)  # noqa: S311 - synthetic test data, not security
    out = []
    with localcontext() as context:
        context.prec = 28
        for _ in range(n):
            size = D(rng.randint(1, 5_000)) / 1000
            volume = D(rng.randint(500, 50_000)) / 10
            atr = D(rng.randint(10, 400)) / 10
            noise = D(1000 + rng.randint(-noise_permille, noise_permille)) / 1000
            out.append(Observation(size, volume, atr, k * atr * (size / volume) ** alpha * noise))
    return out


@pytest.mark.parametrize(
    ("k", "alpha"), [(D("0.8"), D("0.5")), (D("2.5"), D("0.7")), (D("0.1"), D("1.2"))]
)
def test_fit_recovers_known_parameters_within_five_percent(k: Decimal, alpha: Decimal) -> None:
    fitted_k, fitted_alpha = fit(synthetic(k, alpha, 2_000, 50, seed=7))
    assert abs(fitted_k - k) / k < D("0.05")
    assert abs(fitted_alpha - alpha) / alpha < D("0.05")
    assert isinstance(fitted_k, Decimal) and isinstance(fitted_alpha, Decimal)


def test_fit_needs_two_usable_points_and_varying_sizes() -> None:
    with pytest.raises(MoneyError, match="too few"):
        fit([Observation(D(1), D(10), D(1), D(0))])  # zero impact carries no information
    same = [Observation(D(1), D(10), D(1), D(i + 1)) for i in range(5)]
    with pytest.raises(MoneyError, match="do not vary"):
        fit(same)


def test_spreads_are_medians_by_utc_hour() -> None:
    rows = [("BTC/USDT", SINCE.replace(hour=3), D(v)) for v in ("0.1", "0.3", "0.2")]
    rows.append(("BTC/USDT", SINCE.replace(hour=4), D("0.5")))
    assert spreads_by_hour(rows) == {"BTC/USDT": {3: D("0.2"), 4: D("0.5")}}


def loader_with(counts: dict[str, int]):  # type: ignore[no-untyped-def]
    def load(since: datetime, until: datetime):  # type: ignore[no-untyped-def]
        observations = {s: synthetic(D("0.8"), D("0.5"), n, 20, seed=1) for s, n in counts.items()}
        spreads = [
            (s, SINCE.replace(hour=h), D("0.0001") * (h + 1)) for s in counts for h in range(24)
        ]
        return observations, spreads

    return load


def test_the_cli_writes_a_private_versioned_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / ".private"
    code = main(
        ["--since", SINCE.isoformat(), "--until", UNTIL.isoformat()],
        loader=loader_with({"BTC/USDT": MIN_TRADES, "ETH/USDT": MIN_TRADES + 5}),
        out_dir=out,
    )
    assert code == 0
    (written,) = list(out.glob("costs_*.toml"))
    text = written.read_text(encoding="utf-8")
    assert 'version = "calibration_' in text and f'since = "{SINCE.isoformat()}"' in text
    assert f"trades = {MIN_TRADES + 5}" in text and 'timeframe = "1m"' in text
    slippage, spreads = load_calibration(written, "BTC/USDT")
    assert abs(slippage.k - D("0.8")) / D("0.8") < D("0.05")
    assert spreads.fraction("ETH/USDT", SINCE.replace(hour=5)) == D("0.0006")
    assert "wrote costs_" in capsys.readouterr().out


@pytest.mark.parametrize("counts", [{"BTC/USDT": MIN_TRADES - 1, "ETH/USDT": MIN_TRADES}, {}])
def test_too_little_data_writes_nothing(tmp_path: Path, counts: dict[str, int]) -> None:
    out = tmp_path / ".private"
    code = main(
        ["--since", SINCE.isoformat(), "--until", UNTIL.isoformat()],
        loader=loader_with(counts),
        out_dir=out,
    )
    assert code == 1
    assert not out.exists() or not list(out.iterdir())


def test_a_bad_window_is_refused(tmp_path: Path) -> None:
    assert (
        main(
            ["--since", UNTIL.isoformat(), "--until", SINCE.isoformat()],
            loader=loader_with({}),
            out_dir=tmp_path,
        )
        == 2
    )
    assert (
        main(
            ["--since", "2026-12-01T00:00:00", "--until", "2026-12-02T00:00:00"],
            loader=loader_with({}),
            out_dir=tmp_path,
        )
        == 2
    )


def test_an_unfittable_symbol_writes_nothing(tmp_path: Path) -> None:
    def load(since: datetime, until: datetime):  # type: ignore[no-untyped-def]
        flat = [Observation(D(1), D(10), D(1), D(i % 7 + 1)) for i in range(MIN_TRADES)]
        return {"BTC/USDT": flat}, []

    assert (
        main(
            ["--since", SINCE.isoformat(), "--until", UNTIL.isoformat()],
            loader=load,
            out_dir=tmp_path / "p",
        )
        == 1
    )
    assert not (tmp_path / "p").exists()


def test_a_broken_calibration_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text('version = "x"\ntimeframe = "1m"\n', encoding="utf-8")
    with pytest.raises(MoneyError, match="missing"):
        load_calibration(path, "BTC/USDT")


def test_the_private_directory_is_git_ignored() -> None:
    ignore = (Path(__file__).resolve().parents[2] / ".gitignore").read_text(encoding="utf-8")
    assert "backtest/.private/" in ignore


@pytest.mark.parametrize("line", ["", 'timeframe = "5m"\n', "timeframe = 1\n"])
def test_a_calibration_of_another_timeframe_is_refused(tmp_path: Path, line: str) -> None:
    """TD-46: ``k`` and ``alpha`` are only right for the volume and ATR they were fitted on."""
    path = tmp_path / "other.toml"
    path.write_text(f'version = "x"\n{line}', encoding="utf-8")
    with pytest.raises(MoneyError, match=r"run backtest\.calibrate again"):
        load_calibration(path, "BTC/USDT")
