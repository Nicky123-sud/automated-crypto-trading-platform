"""S4-04 Part B (#62; A72, ADR-016): the approved caps, 30% per pair and 60% in total.

They come from ``config/risk.toml``, apply only to practice (simulated) and testnet accounts, and
come on top of 0.5% per trade, 2% daily loss and 10% drawdown: every control still refuses alone.
"""

from __future__ import annotations

import ast
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from risk_signing import PAPER, TEST_KEY, paper, signing_client
from riskengine import app as service
from riskengine import limits as limits_module
from riskengine import pipeline
from riskengine.capital import CapitalState
from riskengine.checks import Exposure, ExposureCaps, PreTrade, steps
from riskengine.contracts import ApprovalRequest
from riskengine.halt import Halt
from riskengine.limits import CEILINGS, Limits, Values, limits_from_env, load_limits, pre_trade
from riskengine.pipeline import Capital
from test_pre_trade import BOUNDS, GATE_REFUSES, NOT_HALTED, RECONCILED, RULES, body, good_day

D = Decimal
CONFIG = Path(__file__).resolve().parents[2] / "config" / "risk.toml"
EQUITY = D("10000")


def approved() -> Limits:
    found = load_limits(CONFIG)
    assert found is not None
    return found


def state(label: Any = "simulated") -> CapitalState:
    return CapitalState(EQUITY, EQUITY * D("0.9"), EQUITY, label=label)


def opened(pre: PreTrade, exposure: Exposure | None) -> PreTrade:
    """The production inputs with what no approval exists for yet (the gate) stubbed open."""
    return PreTrade(
        risk_per_trade=pre.risk_per_trade,
        caps=pre.caps,
        stop_bounds=BOUNDS,
        rules={p: RULES for p in ("BTC/USDT", "ETH/USDT", "BNB/USDT")},
        exposure=exposure,
        gate_stub_pass=True,
    )


def test_the_repository_config_carries_the_approved_values() -> None:
    assert approved() == Limits(CEILINGS, ExposureCaps(D("0.30"), D("0.60")))


@pytest.mark.parametrize("label", ["simulated", "testnet"])
def test_practice_and_testnet_accounts_get_the_same_caps(label: str) -> None:
    pre = pre_trade(approved(), state(label))
    assert pre.caps == ExposureCaps(D("0.30"), D("0.60"))
    assert pre.risk_per_trade == D("0.005") and pre.gate_stub_pass is False


@pytest.mark.parametrize("capital", [None, state("live"), state("")])
def test_any_other_account_gets_no_caps_and_is_refused(capital: CapitalState | None) -> None:
    pre = pre_trade(approved(), capital)
    assert pre.caps is None
    reason = steps.exposure("BTC/USDT", D("1"), EQUITY, pre.caps, Exposure({}))
    assert reason == "exposure_caps_not_configured"


def test_missing_or_unsafe_limits_configure_nothing(tmp_path: Path) -> None:
    raised = tmp_path / "risk.toml"
    raised.write_text(CONFIG.read_text("utf-8").replace('"0.30"', '"0.31"'), "utf-8")
    env = limits_module.RISK_CONFIG_ENV
    for found in (
        load_limits(tmp_path / "absent.toml"),
        load_limits(raised),
        limits_from_env({}),
        limits_from_env({env: str(raised)}),
    ):
        assert found is None
        assert pre_trade(found, state()) == PreTrade()
    assert limits_from_env({env: str(CONFIG)}) == approved()


@pytest.mark.parametrize(
    ("held", "reason"),
    [
        ({"BTC/USDT": "2499.99"}, None),
        ({"BTC/USDT": "2500.00"}, None),  # exactly 30% with the new 500
        ({"BTC/USDT": "2500.01"}, "exposure_cap_pair"),
        ({"ETH/USDT": "2750", "BNB/USDT": "2750"}, None),  # exactly 60%
        ({"ETH/USDT": "2750", "BNB/USDT": "2750.01"}, "exposure_cap_total"),
    ],
)
def test_the_approved_caps_at_their_boundaries(held: dict[str, str], reason: str | None) -> None:
    exposure = Exposure({pair: D(value) for pair, value in held.items()})
    caps = pre_trade(approved(), state()).caps
    assert steps.exposure("BTC/USDT", D("500"), EQUITY, caps, exposure) == reason


def decide(
    exposure: Exposure | None, *, start: str = "10000", now: str = "10000", **kw: Any
) -> Any:
    request = ApprovalRequest.model_validate(body(**kw))
    capital = Capital(state(), D(now))
    pre = opened(pre_trade(approved(), state()), exposure)
    day = good_day(D(start))
    return pipeline.decide_safely(
        request,
        NOT_HALTED,
        day,
        capital,
        pre,
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )


def test_each_limit_refuses_on_its_own_with_every_other_one_satisfied() -> None:
    # A 3% stop: about 15% of equity, inside every limit.
    sound = {"stop_price": "62080.00"}
    assert decide(Exposure({}), **sound).decision == "approve"
    # The cap per pair and in total.
    assert decide(Exposure({"BTC/USDT": D("1600")}), **sound).reasons == ("exposure_cap_pair",)
    two = Exposure({"ETH/USDT": D("2500"), "BNB/USDT": D("2500")})
    assert decide(two, **sound).reasons == ("exposure_cap_total",)
    # The 2% daily loss, with no exposure at all.
    assert decide(Exposure({}), now="9800", **sound).reasons == ("daily_loss_limit",)
    # The 10% drawdown, on a day that has itself lost nothing.
    assert decide(Exposure({}), start="9000", now="9000", **sound).reasons == (
        "capital_floor_breached",
    )
    assert decide(None, **sound).reasons == ("exposure_unknown",)


def test_a_stop_closer_than_about_1_67_percent_is_refused_not_shrunk() -> None:
    """0.5% at risk with a tight stop needs more than 30% of equity: the entry is refused."""
    assert decide(Exposure({}), stop_price="63200.00").reasons == ("exposure_cap_pair",)


@settings(max_examples=10_000, deadline=None)
@given(
    equity=st.decimals("100", "1000000", places=2),
    stop_bps=st.integers(min_value=100, max_value=500),
    held=st.tuples(*[st.decimals("0", "0.7", places=4)] * 3),
)
def test_no_approval_ever_exceeds_a_cap_or_the_risk_per_trade(
    equity: Decimal, stop_bps: int, held: tuple[Decimal, Decimal, Decimal]
) -> None:
    entry = D("64000")
    stop = (entry * (1 - D(stop_bps) / 10000)).quantize(D("0.01"))
    pairs = ("BTC/USDT", "ETH/USDT", "BNB/USDT")
    exposure = Exposure({p: equity * h for p, h in zip(pairs, held, strict=True)})
    capital = Capital(CapitalState(equity, equity * D("0.9"), equity, label="simulated"), equity)
    request = ApprovalRequest.model_validate(body(stop_price=str(stop)))
    decision = pipeline.decide_safely(
        request,
        NOT_HALTED,
        good_day(equity),
        capital,
        opened(pre_trade(approved(), capital.state), exposure),
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )
    if decision.decision == "approve":
        assert decision.quantity is not None and decision.risk_amount is not None
        notional = decision.quantity * entry
        assert exposure.pair("BTC/USDT") + notional <= D("0.30") * equity
        assert exposure.total() + notional <= D("0.60") * equity
        assert decision.risk_amount <= D("0.005") * equity


def test_the_service_passes_the_limits_and_still_refuses_at_the_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[PreTrade] = []

    def note(pre: PreTrade) -> PreTrade:
        seen.append(pre)
        return pre

    async def halt(*_: object) -> Halt:
        return NOT_HALTED

    async def reconciled(*_: object) -> Any:
        return RECONCILED

    async def day(*_: object) -> Any:
        return good_day()

    async def money(*_: object) -> Capital:
        return Capital(state(), EQUITY)

    async def own(*_: object) -> Values:
        return CEILINGS

    async def active(*_: object) -> bool:
        return True

    for name, fake in {
        "_halt_of": halt,
        "_reconciliation_of": reconciled,
        "_daily_of": day,
        "_capital_of": money,
        "_own_values_of": own,
        "_account_active": active,  # TD-38 K-4: read in single-key mode too
    }.items():
        monkeypatch.setattr(service, name, fake)
    moment = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    app = service.create_app(
        None, TEST_KEY, environment=paper, limits=approved(), adjust=note, now=lambda: moment
    )
    answer = signing_client(app).post("/v1/approvals", json=body(account_id=str(uuid.uuid4())))
    assert seen[0].caps == ExposureCaps(D("0.30"), D("0.60"))
    assert answer.json()["decision"] == "refuse"
    assert answer.json()["reasons"][: len(GATE_REFUSES)] == list(GATE_REFUSES)


def test_the_environment_factory_never_adjusts_the_inputs() -> None:
    """``adjust`` and the clocks are for tests: the factory uvicorn starts passes none of them."""
    tree = ast.parse(Path(service.__file__).read_text(encoding="utf-8"))
    factory = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "create_app_from_env"
    )
    calls = [n for n in ast.walk(factory) if isinstance(n, ast.Call)]
    passed = {k.arg for c in calls if getattr(c.func, "id", "") == "create_app" for k in c.keywords}
    assert passed == {
        "previous_key",
        "key_map",
        "limits",
        "practice_filters",
        "environment",
        "since",
        "watch",
        "channel",
        "deployed",
    }
