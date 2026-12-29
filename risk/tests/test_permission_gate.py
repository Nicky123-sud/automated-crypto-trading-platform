"""S4-06 Part A: the trade-permission gate (ADR-008). Eight independent checks, no invented value.

The thresholds below are **synthetic test values**, used only to reach each check's logic. They
are not proposals; the owner approves the real ones (config/permission_gate.toml stays unset).
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from riskengine import gate, pipeline
from riskengine.contracts import ApprovalRequest
from riskengine.gate import CHECKS, THRESHOLDS, GateConfig, GateInputs, evaluate, load, parse
from riskengine.limits import CEILINGS
from test_pre_trade import NOT_HALTED, body, capital, good_day, ready

D = Decimal
REPO_CONFIG = Path(__file__).resolve().parents[2] / "config" / "permission_gate.toml"

SYNTHETIC: dict[str, Any] = {  # test values only (see the module docstring)
    "approved": True,
    "strategy_pause": {"max_loss_fraction_of_allocation": "0.02", "max_consecutive_losses": "5"},
    "regime": {"validated_regimes": ["trend", "range"]},
    "volatility": {"atr_pct_min": "0.01", "atr_pct_max": "0.05"},
    "liquidity": {
        "spread_max_fraction": "0.001",
        "depth_band_fraction": "0.005",
        "depth_min_multiple": "10",
    },
    "data_health": {"max_data_age_seconds": "30"},
    "edge": {"min_edge_to_cost": "1.5"},
}
GOOD = GateInputs(
    g2_passed=True,
    config_effective=True,
    allocation_loss_fraction=D("0.01"),
    consecutive_losses=1,
    regime="trend",
    tested_regimes=frozenset({"trend", "sideways"}),
    atr_pct=D("0.02"),
    spread_fraction=D("0.0005"),
    depth_multiple=D("20"),
    data_age_seconds=D("5"),
    exchange_healthy=True,
    expected_edge=D("0.015"),
    round_trip_cost=D("0.004"),
)


def config(**changes: Any) -> GateConfig:
    return parse({**SYNTHETIC, **changes})


def test_all_eight_passing_lets_the_request_reach_sizing() -> None:
    assert evaluate(config(), GOOD) == ()


@pytest.mark.parametrize(
    ("inputs", "reasons"),
    [
        (replace(GOOD, g2_passed=False), ("strategy_no_g2_pass",)),
        (replace(GOOD, config_effective=False), ("strategy_config_not_effective",)),
        (replace(GOOD, allocation_loss_fraction=D("0.02")), ("strategy_paused",)),  # at the limit
        (replace(GOOD, consecutive_losses=5), ("strategy_paused",)),
        # ADR-019 question 7: the approved list and the strategy's own test, each on its own.
        (replace(GOOD, regime="sideways"), ("regime_not_validated_rule_proposed",)),
        (replace(GOOD, regime="range"), ("regime_not_tested",)),
        (
            replace(GOOD, regime="unknown"),
            ("regime_not_validated_rule_proposed", "regime_not_tested"),
        ),
        (replace(GOOD, tested_regimes=frozenset()), ("regime_not_tested",)),
        (replace(GOOD, tested_regimes=None), ("regime_input_unavailable",)),
        (replace(GOOD, regime=None), ("regime_input_unavailable",)),
        (replace(GOOD, atr_pct=D("0.0099")), ("volatility_out_of_band",)),
        (replace(GOOD, atr_pct=D("0.0501")), ("volatility_out_of_band",)),
        (replace(GOOD, spread_fraction=D("0.0011")), ("spread_too_wide",)),
        (replace(GOOD, depth_multiple=D("9.99")), ("depth_too_thin",)),
        (replace(GOOD, data_age_seconds=D("30.001")), ("data_stale",)),
        (replace(GOOD, exchange_healthy=False), ("exchange_unhealthy",)),
        (replace(GOOD, expected_edge=D("0.0059")), ("edge_below_cost",)),  # 1.5 x 0.004 = 0.006
    ],
)
def test_each_condition_refuses_independently(inputs: GateInputs, reasons: tuple[str, ...]) -> None:
    assert evaluate(config(), inputs) == reasons


def test_band_edges_pass() -> None:
    edges = replace(
        GOOD,
        atr_pct=D("0.05"),
        spread_fraction=D("0.001"),
        depth_multiple=D("10"),
        data_age_seconds=D("30"),
        expected_edge=D("0.006"),
        allocation_loss_fraction=D("0.0199"),
        consecutive_losses=4,
    )
    assert evaluate(config(), edges) == ()


def test_every_failing_reason_is_reported_not_only_the_first() -> None:
    bad = replace(GOOD, g2_passed=False, atr_pct=D("1"), exchange_healthy=False)
    assert evaluate(config(), bad) == (
        "strategy_no_g2_pass",
        "volatility_out_of_band",
        "exchange_unhealthy",
    )


def test_an_unavailable_input_refuses_never_assumed() -> None:
    reasons = evaluate(config(), GateInputs())
    assert reasons == (
        "strategy_approved_input_unavailable",
        "strategy_pause_input_unavailable",
        "regime_input_unavailable",
        "volatility_input_unavailable",
        "liquidity_input_unavailable",
        "data_health_input_unavailable",
        "edge_input_unavailable",
    )


def test_ml_drift_passes_while_no_model_ships() -> None:
    assert gate.ML_MODEL_SHIPPED is False
    assert not [r for r in evaluate(config(), GOOD) if r.startswith("ml_drift")]


@pytest.mark.parametrize("check", [c for c in CHECKS if THRESHOLDS[c]])
def test_a_missing_value_refuses_with_not_configured(check: str) -> None:
    section = dict(SYNTHETIC[check])
    section.pop(THRESHOLDS[check][0])
    assert f"{check}_not_configured" in evaluate(config(**{check: section}), GOOD)


def test_unapproved_values_refuse_every_check_that_needs_one() -> None:
    reasons = evaluate(config(approved=False), GOOD)
    assert reasons == tuple(f"{c}_not_configured" for c in CHECKS if THRESHOLDS[c])


def test_an_unreadable_configuration_refuses_every_check() -> None:
    assert evaluate(None, GOOD) == (gate.CONFIG_UNREADABLE,)


@pytest.mark.parametrize("check", CHECKS)
def test_an_exception_in_any_check_refuses(check: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_: object) -> tuple[str, ...]:
        raise RuntimeError("check failed")

    monkeypatch.setitem(gate._RUN, check, boom)
    assert f"{check}_error" in evaluate(config(), GOOD)


@pytest.mark.parametrize(
    "document",
    [
        {**SYNTHETIC, "approved": "yes"},
        {**SYNTHETIC, "edge": {"min_edge_to_cost": 1.5}},  # a float: never coerced
        {**SYNTHETIC, "edge": {"min_edge_to_cost": True}},
        {**SYNTHETIC, "edge": {"min_edge_to_cost": "-1"}},
        {**SYNTHETIC, "edge": {"min_edge_to_cost": "NaN"}},
        {**SYNTHETIC, "edge": {"min_edge_to_cost": "lots"}},
        {**SYNTHETIC, "edge": {"min_edge_to_cost": "1.5", "loose": "1"}},  # unknown key
        {**SYNTHETIC, "regime": {"validated_regimes": ["bull"]}},
        {**SYNTHETIC, "regime": {"validated_regimes": []}},
        {**SYNTHETIC, "volatility": "0.01-0.05"},
    ],
)
def test_a_malformed_configuration_is_refused_at_load(document: dict[str, Any]) -> None:
    with pytest.raises(gate.ConfigError):
        parse(document)


def test_the_repository_config_sets_no_value() -> None:
    """No threshold is invented: the versioned file is unapproved and every value unset."""
    loaded = load(REPO_CONFIG)
    assert loaded.approved is False
    assert all(not values for values in loaded.values.values())
    assert set(loaded.values) == {c for c in CHECKS if THRESHOLDS[c]}  # every key is listed


def test_production_refuses_every_entry_with_each_checks_reason() -> None:
    request = ApprovalRequest.model_validate(body())
    decision = pipeline.decide(
        request, NOT_HALTED, good_day(), capital(), ready(gate_stub_pass=False), limits=CEILINGS
    )
    assert decision.decision == "refuse"
    assert decision.reasons == evaluate(GateConfig(), GateInputs())
    assert decision.quantity is None
