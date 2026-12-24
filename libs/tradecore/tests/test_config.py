from decimal import Decimal
from pathlib import Path

import pytest

from tradecore.config import APPROVED_CEILINGS, load_risk_config
from tradecore.money import MoneyError

REPO_ROOT = Path(__file__).resolve().parents[3]


CAPS = 'max_pair_exposure = "0.30"\nmax_total_exposure = "0.60"\n'


def write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "risk.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_repository_config_matches_approved_limits() -> None:
    config = load_risk_config(REPO_ROOT / "config" / "risk.toml")
    assert config.risk_per_trade == APPROVED_CEILINGS["risk_per_trade"] == Decimal("0.005")
    assert config.max_drawdown == Decimal("0.10")
    assert config.daily_loss_limit == Decimal("0.02")
    # A72: the caps the owner approved for practice and testnet accounts.
    assert config.max_pair_exposure == APPROVED_CEILINGS["max_pair_exposure"] == Decimal("0.30")
    assert config.max_total_exposure == APPROVED_CEILINGS["max_total_exposure"] == Decimal("0.60")


def test_lower_values_are_allowed(tmp_path: Path) -> None:
    body = 'risk_per_trade = "0.0025"\nmax_drawdown = "0.05"\ndaily_loss_limit = "0.01"\n'
    assert load_risk_config(write(tmp_path, body + CAPS)).risk_per_trade == Decimal("0.0025")


@pytest.mark.parametrize(
    "body",
    [
        'risk_per_trade = "0.01"\nmax_drawdown = "0.10"\ndaily_loss_limit = "0.02"\n',
        'risk_per_trade = "0.005"\nmax_drawdown = "0.11"\ndaily_loss_limit = "0.02"\n',
        'risk_per_trade = "0.005"\nmax_drawdown = "0.10"\ndaily_loss_limit = "0.03"\n',
        'risk_per_trade = 0.005\nmax_drawdown = "0.10"\ndaily_loss_limit = "0.02"\n',
        'risk_per_trade = "0"\nmax_drawdown = "0.10"\ndaily_loss_limit = "0.02"\n',
        'max_drawdown = "0.10"\ndaily_loss_limit = "0.02"\n',
        'risk_per_trade = "0.005"\nmax_drawdown = "0.10"\n'
        'daily_loss_limit = "0.02"\nleverage = "2"\n',
    ],
    ids=["risk-above", "drawdown-above", "daily-above", "float", "zero", "missing", "unknown-key"],
)
def test_refuses_unsafe_config(tmp_path: Path, body: str) -> None:
    with pytest.raises(MoneyError):
        load_risk_config(write(tmp_path, body + CAPS))


LIMITS = 'risk_per_trade = "0.005"\nmax_drawdown = "0.10"\ndaily_loss_limit = "0.02"\n'


def caps(pair: str, total: str) -> str:
    return f"{LIMITS}max_pair_exposure = {pair}\nmax_total_exposure = {total}\n"


def test_lower_caps_are_allowed(tmp_path: Path) -> None:
    config = load_risk_config(write(tmp_path, caps('"0.10"', '"0.10"')))
    assert (config.max_pair_exposure, config.max_total_exposure) == (Decimal("0.10"),) * 2


@pytest.mark.parametrize(
    "body",
    [
        caps('"0.3001"', '"0.60"'),
        caps('"0.30"', '"0.6001"'),
        caps("0.30", '"0.60"'),
        caps('"0"', '"0.60"'),
        caps('"0.30"', '"0.29"'),
        LIMITS,
        LIMITS + 'max_pair_exposure = "0.30"\n',
    ],
    ids=["pair-above", "total-above", "float", "zero", "pair-over-total", "no-caps", "no-total"],
)
def test_refuses_unsafe_caps(tmp_path: Path, body: str) -> None:
    with pytest.raises(MoneyError):
        load_risk_config(write(tmp_path, body))
