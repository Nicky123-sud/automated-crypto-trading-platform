"""Risk client contract (S3-01): sizing stays within the approved risk; approval never loosens."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from riskengine.checks import Exposure, ExposureCaps, steps

from engine.guard.validate_config import APPROVED_PAIRS as GUARD_PAIRS
from engine.strategy.risk_client import (
    APPROVED_PAIRS,
    EXPOSURE_CAP_PAIR,
    GENERIC_RULES,
    BacktestRiskClient,
    EntryRequest,
    RefuseAllRiskClient,
    RiskDecision,
    is_approved,
)
from tradecore.config import APPROVED_CEILINGS, RiskConfig
from tradecore.money import MoneyError
from tradecore.sizing import size_long_position

REPO_ROOT = Path(__file__).resolve().parents[2]
RISK_TOML = REPO_ROOT / "config" / "risk.toml"
CEILING = APPROVED_CEILINGS["risk_per_trade"]

client = BacktestRiskClient.from_file(RISK_TOML)


def request(**overrides: object) -> EntryRequest:
    values: dict[str, object] = {
        "pair": "BTC/USDT",
        "entry_price": Decimal("60000"),
        "stop_price": Decimal("58800"),
        "quantity": Decimal(0),
        "fee_rate": Decimal("0.001"),
        "equity": Decimal("1000"),
    }
    values.update(overrides)
    return EntryRequest(**values)  # type: ignore[arg-type]


def test_pairs_match_the_guard() -> None:
    assert APPROVED_PAIRS == GUARD_PAIRS


def test_the_repository_ceiling_is_the_approved_one() -> None:
    assert client._risk.risk_per_trade == CEILING


def test_a_known_answer() -> None:
    # Loss per unit: 1200 + 0.001 x (60000 + 58800) = 1318.8; budget 5 USDT.
    decision = client.size(request())
    assert decision == RiskDecision(True, Decimal("0.00379132"), "sized")


money = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1000000"), places=2)
fees = st.decimals(min_value=Decimal(0), max_value=Decimal("0.01"), places=5)


@given(equity=money, entry=money, stop_fraction=st.integers(1, 9999), fee=fees)
def test_size_never_exceeds_the_risk_ceiling_or_equity(
    equity: Decimal, entry: Decimal, stop_fraction: int, fee: Decimal
) -> None:
    stop = (entry * Decimal(stop_fraction) / Decimal(10000)).quantize(Decimal("0.00000001"))
    assume(Decimal(0) < stop < entry)
    decision = client.size(request(equity=equity, entry_price=entry, stop_price=stop, fee_rate=fee))
    if not decision.approved:
        assert decision.quantity == 0
        return
    loss_per_unit = (entry - stop) + fee * (entry + stop)
    assert decision.quantity * loss_per_unit <= equity * CEILING
    assert decision.quantity * entry * (1 + fee) <= equity
    assert decision.quantity > 0


@given(extra=st.integers(min_value=1, max_value=10**8))
def test_approval_refuses_any_quantity_above_the_sized_one(extra: int) -> None:
    sized = client.size(request()).quantity
    above = sized + Decimal(extra) * GENERIC_RULES.step_size
    refused = client.approve(request(quantity=above))
    assert refused == RiskDecision(False, Decimal(0), "above_sized_quantity")


@pytest.mark.parametrize("fraction", ["1", "0.5", "step"])
def test_approval_accepts_the_sized_quantity_or_less(fraction: str) -> None:
    sized = client.size(request()).quantity
    if fraction == "step":  # the smallest orderable quantity
        quantity = GENERIC_RULES.step_size
    else:
        quantity = (sized * Decimal(fraction)).quantize(GENERIC_RULES.step_size)
    decision = client.approve(request(quantity=quantity))
    assert decision == RiskDecision(True, quantity, "approved")


def test_approval_refuses_a_zero_quantity() -> None:
    assert client.approve(request()).reason == "zero_quantity"


def test_a_position_too_small_to_size_is_refused() -> None:
    tiny = client.size(request(equity=Decimal("0.000001")))
    assert (tiny.approved, tiny.quantity, tiny.reason) == (False, Decimal(0), "zero_after_rounding")
    assert client.approve(request(equity=Decimal("0.000001"), quantity=Decimal(1))) == tiny


def test_refuse_all_refuses_everything() -> None:
    refuse = RefuseAllRiskClient()
    for decision in (refuse.size(request()), refuse.approve(request(quantity=Decimal(1)))):
        assert decision == RiskDecision(False, Decimal(0), "no_risk_service")


# S3-16: the backtest applies the exposure cap per pair, as the risk service does (ADR-016). -------


def with_pair_cap(cap: str) -> BacktestRiskClient:
    return BacktestRiskClient(
        RiskConfig(CEILING, Decimal("0.10"), Decimal("0.02"), Decimal(cap), Decimal("0.60"))
    )


def test_a_tight_stop_is_refused_at_the_pair_cap_and_not_shrunk() -> None:
    # A stop 0.3% away needs about all of equity to risk 0.5% of it: refused, as in practice.
    tight = request(stop_price=Decimal("59820"), quantity=Decimal("0.001"))
    refused = RiskDecision(False, Decimal(0), "exposure_cap_pair")
    assert client.size(tight) == refused
    assert client.approve(tight) == refused


@pytest.mark.parametrize(
    ("cap", "approved"), [("0.25", True), ("0.2499999999", False), ("0.2500000001", True)]
)
def test_the_pair_cap_is_inclusive(cap: str, approved: bool) -> None:
    # No fee, a stop 2% away and 0.5% at risk: exactly 25% of equity.
    exact = request(fee_rate=Decimal(0), entry_price=Decimal(100), stop_price=Decimal(98))
    decision = with_pair_cap(cap).size(exact)
    assert (decision.approved, decision.reason) == (
        approved,
        "sized" if approved else "exposure_cap_pair",
    )


def test_the_refusal_has_the_risk_service_s_word_and_its_answer() -> None:
    caps = ExposureCaps(per_pair=Decimal("0.30"), total=Decimal("0.60"))
    assert EXPOSURE_CAP_PAIR == steps.EXPOSURE_CAP_PAIR
    for stop in range(97_000, 99_990, 10):  # 3% down to 0.01% away
        entry = request(entry_price=Decimal(100), stop_price=Decimal(stop) / 1000)
        sized = size_long_position(
            equity=entry.equity,
            risk_per_trade=CEILING,
            entry_price=entry.entry_price,
            stop_price=entry.stop_price,
            fee_rate=entry.fee_rate,
            rules=GENERIC_RULES,
        )
        service = steps.exposure("BTCUSDT", sized.notional, entry.equity, caps, Exposure({}))
        ours = client.size(entry)
        assert (None if ours.approved else ours.reason) == service


def test_the_backtest_s_open_trades_cannot_pass_the_total_cap() -> None:
    config = json.loads((REPO_ROOT / "engine/config/config.dry-run.json").read_text("utf-8"))
    risk = client._risk
    assert config["max_open_trades"] * risk.max_pair_exposure <= risk.max_total_exposure


def test_a_config_above_the_ceiling_is_refused(tmp_path: Path) -> None:
    looser = tmp_path / "risk.toml"
    looser.write_text(
        'risk_per_trade = "0.01"\nmax_drawdown = "0.10"\ndaily_loss_limit = "0.02"\n',
        encoding="utf-8",
    )
    with pytest.raises(MoneyError, match="exceeds the approved ceiling"):
        BacktestRiskClient.from_file(looser)


def test_a_stricter_config_sizes_smaller() -> None:
    strict = BacktestRiskClient(
        RiskConfig(
            Decimal("0.001"), Decimal("0.10"), Decimal("0.02"), Decimal("0.30"), Decimal("0.60")
        )
    )
    assert strict.size(request()).quantity < client.size(request()).quantity


@pytest.mark.parametrize(
    "change",
    [
        {"pair": "DOGE/USDT"},
        {"pair": "BTC/USD"},
        {"stop_price": Decimal("60000")},
        {"stop_price": Decimal("61000")},
        {"stop_price": Decimal(0)},
        {"stop_price": Decimal(-1)},
        {"stop_price": Decimal("NaN")},
        {"entry_price": Decimal("Infinity")},
        {"stop_price": 58800.0},
        {"quantity": Decimal(-1)},
        {"fee_rate": Decimal(1)},
        {"fee_rate": Decimal("-0.001")},
        {"equity": Decimal(0)},
        {"equity": True},
    ],
)
def test_malformed_requests_are_refused_at_construction(change: dict[str, object]) -> None:
    with pytest.raises(MoneyError):
        request(**change)


@pytest.mark.parametrize(
    "decision",
    [
        None,
        True,
        1,
        {"approved": True, "quantity": Decimal(1), "reason": "x"},
        RiskDecision(False, Decimal(1), "refused"),
        RiskDecision(1, Decimal(1), "truthy int"),  # type: ignore[arg-type]
        RiskDecision("yes", Decimal(1), "truthy str"),  # type: ignore[arg-type]
    ],
)
def test_only_an_exact_approved_decision_counts(decision: object) -> None:
    assert is_approved(decision) is False


def test_a_subclass_of_risk_decision_does_not_count() -> None:
    class Lookalike(RiskDecision):
        __slots__ = ()

    assert is_approved(Lookalike(True, Decimal(1), "x")) is False
    assert is_approved(RiskDecision(True, Decimal(1), "approved")) is True
