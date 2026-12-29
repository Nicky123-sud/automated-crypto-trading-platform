"""S4-03: equity, the capital floor and the upward-only ratchet, without a database."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from risk_signing import PAPER
from riskengine import capital, pipeline
from riskengine.capital import CapitalError, CapitalState, base_floor, effective_floor, observe
from riskengine.contracts import ApprovalRequest
from riskengine.daily_loss import Daily, StartOfDay
from riskengine.equity import MARK_MAX_AGE, Balance, EquityError, Mark, compute_equity, utc
from riskengine.gate import GateConfig, GateInputs
from riskengine.gate import evaluate as evaluate_gate
from riskengine.halt import Halt
from riskengine.limits import CEILINGS
from riskengine.pipeline import Capital
from riskengine.reconciliation import Reconciliation
from riskengine.snapshots import trading_day

from tradecore.config import APPROVED_CEILINGS, load_risk_config

# S4-06 Part A: with every gate threshold unset and no input wired, the production gate refuses
# with each check's reason (riskengine.gate); the old single "permission_gate_not_implemented" is
# gone.
GATE_REFUSES = evaluate_gate(GateConfig(), GateInputs())
GATE = "<the production gate refusal>"

# S4-12: a fresh, clean reconciliation, so these tests reach the checks after it.
RECONCILED = Reconciliation(
    datetime(2026, 12, 15, tzinfo=UTC), "clean", datetime(2026, 12, 15, tzinfo=UTC)
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
D = Decimal


def mark(symbol: str, bid: str, age: timedelta = timedelta(seconds=1)) -> Mark:
    return Mark(symbol, D(bid), NOW - age)


MARKS = {
    "BTC/USDT": mark("BTC/USDT", "50000.10"),
    "ETH/USDT": mark("ETH/USDT", "3000.01"),
    "BNB/USDT": mark("BNB/USDT", "600"),
}


# Equity -------------------------------------------------------------------------------------------


def test_known_answer_equity_to_the_smallest_unit() -> None:
    balances = [
        Balance("USDT", D("1000.12345678"), D("10.00000001")),
        Balance("BTC", D("0.00100000"), D("0.00000001")),
        Balance("ETH", D("0"), D("0.5")),
    ]
    # 1010.12345679 + 0.00100001 x 50000.10 + 0.5 x 3000.01
    expected = D("1010.12345679") + D("0.00100001") * D("50000.10") + D("0.5") * D("3000.01")
    assert compute_equity(balances, MARKS, NOW) == expected
    assert expected == D("2560.1290567910")  # 1010.12345679 + 50.000600001 + 1500.005


def test_quote_only_needs_no_mark() -> None:
    assert compute_equity([Balance("USDT", D("5"), D("0"))], {}, NOW) == D("5")


def test_an_unapproved_asset_counts_as_zero() -> None:
    balances = [Balance("USDT", D("5"), D("0")), Balance("DOGE", D("1000000"), D("0"))]
    assert compute_equity(balances, {}, NOW) == D("5")


def test_a_base_asset_held_at_zero_needs_no_mark() -> None:
    assert compute_equity([Balance("BTC", D("0"), D("0"))], {}, NOW) == D("0")


@pytest.mark.parametrize(
    "marks",
    [
        {},  # missing
        {"BTC/USDT": mark("BTC/USDT", "50000", MARK_MAX_AGE + timedelta(microseconds=1))},  # stale
        {"BTC/USDT": mark("BTC/USDT", "50000", -timedelta(seconds=1))},  # from the future
        {"BTC/USDT": mark("BTC/USDT", "0")},  # not positive
        {"BTC/USDT": mark("ETH/USDT", "3000")},  # the wrong pair under the key
    ],
)
def test_a_missing_or_stale_mark_makes_equity_unknown(marks: dict[str, Mark]) -> None:
    assert compute_equity([Balance("BTC", D("1"), D("0"))], marks, NOW) is None


def test_a_mark_exactly_at_the_age_limit_is_still_fresh() -> None:
    marks = {"BTC/USDT": mark("BTC/USDT", "2", MARK_MAX_AGE)}
    assert compute_equity([Balance("BTC", D("1"), D("0"))], marks, NOW) == D("2")


@pytest.mark.parametrize(
    "make",
    [
        lambda: Balance("USDT", D("-1"), D("0")),
        lambda: Balance("USDT", D("1"), D("-0.00000001")),
        lambda: Balance("USDT", 1.5, D("0")),  # type: ignore[arg-type]  # a float
        lambda: Balance("USDT", D("NaN"), D("0")),
        lambda: Mark("BTC/USDT", D("1"), datetime(2026, 12, 10, 12, 0)),  # noqa: DTZ001 - naive
    ],
)
def test_bad_inputs_are_refused(make: Any) -> None:
    with pytest.raises(EquityError):
        make()


def test_a_duplicate_asset_and_a_naive_clock_are_refused() -> None:
    with pytest.raises(EquityError, match="twice"):
        compute_equity([Balance("USDT", D("1"), D("0"))] * 2, {}, NOW)
    with pytest.raises(EquityError, match="naive"):
        compute_equity([], {}, datetime(2026, 12, 10))  # noqa: DTZ001 - the point of the test


amounts = st.decimals(min_value=D(0), max_value=D("1e12"), places=8, allow_nan=False)


@settings(max_examples=200, deadline=None)
@given(
    usdt=st.tuples(amounts, amounts),
    btc=st.tuples(amounts, amounts),
    bid=st.decimals(min_value=D("0.01"), max_value=D("1e7"), places=2),
)
def test_equity_is_never_negative_for_non_negative_balances(
    usdt: tuple[Decimal, Decimal], btc: tuple[Decimal, Decimal], bid: Decimal
) -> None:
    balances = [Balance("USDT", *usdt), Balance("BTC", *btc)]
    equity = compute_equity(balances, {"BTC/USDT": Mark("BTC/USDT", bid, NOW)}, NOW)
    assert equity is not None and equity >= 0


# The UTC day (A44) --------------------------------------------------------------------------------


def test_the_day_turns_exactly_at_midnight_utc() -> None:
    assert trading_day(datetime(2026, 12, 10, 23, 59, 59, 999999, tzinfo=UTC)) == date(2026, 12, 10)
    assert trading_day(datetime(2026, 12, 11, 0, 0, tzinfo=UTC)) == date(2026, 12, 11)


def test_the_day_is_the_utc_day_whatever_the_offset() -> None:
    nairobi = datetime(2026, 12, 11, 2, 30, tzinfo=UTC).astimezone(
        datetime.now(UTC).astimezone().tzinfo
    )
    assert trading_day(nairobi) == date(2026, 12, 11)
    east = datetime.fromisoformat("2026-12-11T01:00:00+03:00")  # 22:00 UTC the day before
    assert trading_day(east) == date(2026, 12, 10)
    assert utc(east).tzinfo is UTC


def test_a_naive_moment_has_no_day() -> None:
    with pytest.raises(EquityError):
        trading_day(datetime(2026, 12, 11))  # noqa: DTZ001 - the point of the test


# The floor (A4) and the ratchet (A45) ------------------------------------------------------------


def state(**overrides: Any) -> CapitalState:
    values: dict[str, Any] = {
        "starting_capital": D("1000"),
        "floor": D("900"),
        "high_water_equity": D("1000"),
    }
    values.update(overrides)
    return CapitalState(**values)


def test_the_ceilings_are_the_approved_ones() -> None:
    """The service's drawdown ceiling is the library's approved one (A4), and config/risk.toml
    still holds the approved limits: 0.5% per trade, 10% drawdown, 2% daily loss."""
    assert D("0.10") == capital.MAX_DRAWDOWN == APPROVED_CEILINGS["max_drawdown"]
    assert {
        "risk_per_trade": D("0.005"),
        "max_drawdown": D("0.10"),
        "daily_loss_limit": D("0.02"),
        "max_pair_exposure": D("0.30"),  # A72
        "max_total_exposure": D("0.60"),  # A72
    } == APPROVED_CEILINGS
    from pathlib import Path  # noqa: PLC0415 - only this test reads the file

    config = load_risk_config(Path(__file__).resolve().parents[2] / "config" / "risk.toml")
    assert (config.risk_per_trade, config.max_drawdown, config.daily_loss_limit) == (
        D("0.005"),
        D("0.10"),
        D("0.02"),
    )


def test_floor_arithmetic() -> None:
    assert base_floor(D("1000")) == D("900.00")
    assert base_floor(D("1234.56789"), D("0.05")) == D("1172.8394955")  # a stricter drawdown
    with pytest.raises(CapitalError):
        base_floor(D("1000"), D("0.11"))  # above the approved ceiling
    with pytest.raises(CapitalError):
        base_floor(D("1000"), D("0"))
    assert effective_floor(state()) == D("900")


def test_the_ratchet_is_off_by_default() -> None:
    after = observe(state(), D("2000"))
    assert after.high_water_equity == D("2000") and after.floor == D("900")
    assert effective_floor(after) == D("900.00")


def test_the_ratchet_raises_the_floor_from_the_high_water_mark() -> None:
    on = state(ratchet_enabled=True, ratchet_fraction=D("0.10"))
    after = observe(on, D("2000"))
    assert after.floor == D("1800.00") and effective_floor(after) == D("1800.00")
    lower = observe(after, D("1500"))  # equity falls: nothing goes down
    assert lower.floor == D("1800.00") and lower.high_water_equity == D("2000")


def test_disabling_the_ratchet_never_lowers_a_floor_already_reached() -> None:
    raised = observe(state(ratchet_enabled=True, ratchet_fraction=D("0.05")), D("2000"))
    off = CapitalState(
        raised.starting_capital, raised.floor, raised.high_water_equity, ratchet_enabled=False
    )
    assert effective_floor(off) == D("1900.00")


@pytest.mark.parametrize("fraction", [D("0"), D("0.1000001"), D("-0.01")])
def test_a_fraction_outside_the_approved_range_is_refused(fraction: Decimal) -> None:
    with pytest.raises(CapitalError):
        state(ratchet_enabled=True, ratchet_fraction=fraction)


def test_an_enabled_ratchet_needs_a_fraction_and_c0_must_be_positive() -> None:
    with pytest.raises(CapitalError):
        state(ratchet_enabled=True)
    with pytest.raises(CapitalError):
        state(starting_capital=D("0"))
    with pytest.raises(CapitalError):
        observe(state(), D("-1"))


fractions = st.decimals(min_value=D("0.0001"), max_value=D("0.10"), places=4)
steps = st.lists(
    st.one_of(
        st.tuples(st.just("equity"), st.decimals(min_value=D(0), max_value=D(10_000), places=2)),
        st.tuples(st.just("enable"), fractions),
        st.tuples(st.just("disable"), st.just(D(0))),
    ),
    max_size=60,
)


@settings(max_examples=300, deadline=None)
@given(c0=st.decimals(min_value=D(1), max_value=D(100_000), places=2), path=steps)
def test_the_floor_never_decreases_and_never_falls_below_c0_x_090(
    c0: Decimal, path: list[tuple[str, Decimal]]
) -> None:
    """A45 property: over random equity paths and ratchet changes, the effective floor only goes
    up and is never below C0 x 0.90; the 0.5% / 2% / 10% ceilings are untouched."""
    current = CapitalState(c0, c0 * D("0.90"), c0)
    previous = effective_floor(current)
    for step, value in path:
        if step == "equity":
            current = observe(current, value)
        elif step == "enable":
            current = CapitalState(
                current.starting_capital,
                current.floor,
                current.high_water_equity,
                ratchet_enabled=True,
                ratchet_fraction=value,
            )
        else:
            current = CapitalState(
                current.starting_capital, current.floor, current.high_water_equity
            )
        # The stored floor is what a reader gets back; the effective one includes the ratchet.
        current = CapitalState(
            current.starting_capital,
            max(current.floor, effective_floor(current)),
            current.high_water_equity,
            current.ratchet_enabled,
            current.ratchet_fraction,
        )
        floor = effective_floor(current)
        assert floor >= previous
        assert floor >= c0 * D("0.90")
        previous = floor
    assert APPROVED_CEILINGS["max_drawdown"] == capital.MAX_DRAWDOWN


# The pipeline (S4-03 after the halt) --------------------------------------------------------------

NOT_HALTED = Halt(False, None, False, None)
REQUEST = ApprovalRequest.model_validate(
    {
        "request_id": "8a0e1a52-4f6c-4b7c-9d33-1d2c3b4a5f60",
        "account_id": "0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d",
        "strategy": "ema_rsi_trend",
        "config_version": "v1.0.0",
        "symbol": "BTC/USDT",
        "side": "buy",
        "entry_price": "64000.10",
        "stop_price": "63000.00",
        "signal_ts": "2026-12-09T00:00:00+00:00",
    }
)


def a_good_day(capital_view: Capital | None) -> Daily:
    """S4-05 passes: an on-time start of day equal to the current equity (no loss)."""
    known = capital_view is not None and capital_view.equity is not None
    start = capital_view.equity if known and capital_view is not None else None
    start = D("1000") if start is None else start
    taken = datetime(2026, 12, 9, 0, 0, 30, tzinfo=UTC)
    return Daily(taken.date(), StartOfDay(start, taken), paused=False)


def decide(capital_view: Capital | None, halt: Halt | None = NOT_HALTED) -> tuple[str, ...]:
    decision = pipeline.decide_safely(
        REQUEST,
        halt,
        a_good_day(capital_view),
        capital_view,
        environment=PAPER,
        reconciliation=RECONCILED,
        limits=CEILINGS,
    )
    assert decision.decision == "refuse" and decision.quantity is None
    return decision.reasons


@pytest.mark.parametrize(
    ("view", "reasons"),
    [
        (None, ("capital_unknown",)),
        (Capital(None, D("1000")), ("no_starting_capital",)),
        # S4-05: missing equity counts as a daily-loss breach (it pauses the day).
        (Capital(state(), None), ("daily_loss_limit",)),
        (Capital(state(), D("900")), ("capital_floor_breached",)),  # at the floor
        (Capital(state(), D("899.99")), ("capital_floor_breached",)),
        (Capital(state(), D("899.99"), older_than_fill=True), ("capital_floor_breached",)),
        (Capital(state(), D("5000"), older_than_fill=True), ("equity_older_than_fill",)),
        (
            Capital(state(), D("900.01")),
            GATE_REFUSES,
        ),  # the gate refuses until S4-06 (S4-04 Part A)
    ],
)
def test_capital_refusals(view: Capital | None, reasons: tuple[str, ...]) -> None:
    assert decide(view) == reasons


def test_the_halt_still_comes_first() -> None:
    assert decide(None, Halt(True, "L2", False, None)) == ("account_halt:L2",)
    assert decide(Capital(state(), D("5000")), None) == ("halt_unknown",)


def test_the_ratcheted_floor_is_the_one_checked() -> None:
    raised = state(ratchet_enabled=True, ratchet_fraction=D("0.10"), high_water_equity=D("2000"))
    assert decide(Capital(raised, D("1799.99"))) == ("capital_floor_breached",)
    assert decide(Capital(raised, D("1800.01"))) == GATE_REFUSES
