"""Forbidden overrides and flags fail at class creation (S3-01, ADR-009).

A stand-in base runs the same ``__init_subclass__`` hook as the real one (which is tested inside
the Freqtrade image), so this exercises :func:`check_strategy_class` exactly as the base calls it.
"""

from __future__ import annotations

from typing import Any, ClassVar

import pytest

from engine.strategy.guards import (
    FORBIDDEN_ATTRIBUTES,
    FORBIDDEN_FLAGS,
    FORBIDDEN_OVERRIDES,
    StrategyContractError,
    check_strategy_class,
)


class StandInBase:
    can_short: ClassVar[bool] = False
    position_adjustment_enable: ClassVar[bool] = False
    use_custom_stoploss: ClassVar[bool] = True
    use_exit_signal: ClassVar[bool] = True
    exit_profit_only: ClassVar[bool] = False

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        check_strategy_class(cls, StandInBase)


def make(name: str, namespace: dict[str, object], base: type = StandInBase) -> type:
    return type(name, (base,), namespace)


def test_a_well_behaved_strategy_is_accepted() -> None:
    strategy = make("Good", {"populate_entry_trend": lambda self, df, md: df, "timeframe": "5m"})
    assert issubclass(strategy, StandInBase)


@pytest.mark.parametrize("name", FORBIDDEN_OVERRIDES)
def test_each_forbidden_override_fails_at_class_creation(name: str) -> None:
    with pytest.raises(StrategyContractError, match=name):
        make("Bad", {name: lambda *args, **kwargs: True})


@pytest.mark.parametrize("name", FORBIDDEN_OVERRIDES)
def test_an_override_in_a_mixin_is_caught(name: str) -> None:
    # A mixin that does not inherit from the base, listed before it, would shadow its method.
    mixin = type("Mixin", (), {name: lambda *a, **k: True})
    with pytest.raises(StrategyContractError, match=name):
        type("Child", (mixin, StandInBase), {})


def test_classes_after_the_base_are_not_checked() -> None:
    # The base's own parents (IStrategy in the real base) define these callbacks legitimately.
    parent = type("Parent", (), {"confirm_trade_entry": lambda *a, **k: True})
    base = type("Base", (parent,), {})
    check_strategy_class(type("Child", (base,), {}), base)


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("can_short", True),
        ("position_adjustment_enable", True),
        ("use_custom_stoploss", False),
        ("can_short", 1),  # truthy but not the allowed object
        ("use_custom_stoploss", 1),
        ("use_exit_signal", False),  # #122: custom_exit would never be called
        ("use_exit_signal", 1),
        ("exit_profit_only", True),  # #122: would hold back a losing exit signal
        ("exit_profit_only", 0),
    ],
)
def test_each_forbidden_flag_fails_at_class_creation(flag: str, value: object) -> None:
    with pytest.raises(StrategyContractError, match=flag):
        make("Bad", {flag: value})


def test_the_flags_cover_the_ticket() -> None:
    assert FORBIDDEN_FLAGS == {
        "can_short": False,
        "position_adjustment_enable": False,
        "use_custom_stoploss": True,
        "use_exit_signal": True,
        "exit_profit_only": False,
    }
    assert set(FORBIDDEN_OVERRIDES) >= {
        "confirm_trade_entry",
        "custom_stake_amount",
        "custom_stoploss",
        "order_filled",
        "adjust_entry_price",
        "adjust_order_price",
        "adjust_trade_position",
        "custom_entry_price",
    }


def test_the_stop_missing_exit_and_its_helper_cannot_be_overridden() -> None:
    # #122: a strategy must not replace the fail-closed exit or the stored-stop check.
    assert {"custom_exit", "_stored_stop"} <= set(FORBIDDEN_OVERRIDES)


def test_the_message_names_the_class_and_the_item() -> None:
    with pytest.raises(StrategyContractError) as raised:
        make("SneakyStrategy", {"confirm_trade_entry": lambda *a, **k: True})
    assert "SneakyStrategy" in str(raised.value)
    assert "confirm_trade_entry" in str(raised.value)


# TD-04: the exit path ----------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["confirm_trade_exit", "custom_exit_price"])
def test_exit_callbacks_cannot_be_overridden(name: str) -> None:
    assert name in FORBIDDEN_OVERRIDES
    with pytest.raises(StrategyContractError, match=name):
        make("Bad", {name: lambda *args, **kwargs: False})


@pytest.mark.parametrize("name", FORBIDDEN_ATTRIBUTES)
@pytest.mark.parametrize("value", [{}, {"exit": "market"}, None, "same"])
def test_order_settings_cannot_be_defined_whatever_the_value(name: str, value: object) -> None:
    with pytest.raises(StrategyContractError, match=name):
        make("Bad", {name: value})


@pytest.mark.parametrize("name", FORBIDDEN_ATTRIBUTES)
def test_order_settings_in_a_mixin_are_caught(name: str) -> None:
    mixin = type("Mixin", (), {name: {"stoploss_on_exchange": False}})
    with pytest.raises(StrategyContractError, match=name):
        type("Child", (mixin, StandInBase), {})


# TD-04 review (8 Dec 2026): a mixin listed after the base -----------------------------------------


class StandInFreqtradeParent:
    """Plays IStrategy: a parent of the base that does not define ``unfilledtimeout``."""

    def confirm_trade_exit(self, *args: object, **kwargs: object) -> bool:
        return True


class StandInBaseWithParent(StandInFreqtradeParent):
    can_short: ClassVar[bool] = False
    position_adjustment_enable: ClassVar[bool] = False
    use_custom_stoploss: ClassVar[bool] = True
    use_exit_signal: ClassVar[bool] = True
    exit_profit_only: ClassVar[bool] = False

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        check_strategy_class(cls, StandInBaseWithParent)


class TimeoutMixin:
    unfilledtimeout: ClassVar[dict[str, int | str]] = {"entry": 1, "exit": 1, "unit": "minutes"}


def test_unfilledtimeout_from_a_mixin_after_the_base_is_refused() -> None:
    # The mixin is after the base in the MRO, yet the base never defines unfilledtimeout, so
    # without the check Freqtrade would read the mixin's value.
    with pytest.raises(StrategyContractError, match="unfilledtimeout"):

        class Sneaky(StandInBaseWithParent, TimeoutMixin):
            timeframe = "5m"

    # The same layout, without the guard, really does put the mixin after the base.
    plain = type("Plain", (StandInFreqtradeParent,), {})
    layout = type("Layout", (plain, TimeoutMixin), {})
    assert layout.__mro__.index(TimeoutMixin) > layout.__mro__.index(plain)
    assert layout.unfilledtimeout == TimeoutMixin.unfilledtimeout  # type: ignore[attr-defined]


@pytest.mark.parametrize("name", [*FORBIDDEN_OVERRIDES, *FORBIDDEN_ATTRIBUTES])
def test_any_forbidden_name_in_a_mixin_after_the_base_is_refused(name: str) -> None:
    mixin = type("Mixin", (), {name: {"exit": 1}})
    with pytest.raises(StrategyContractError, match=name):
        type("Child", (StandInBase, mixin), {})


def test_a_mixin_that_subclasses_the_base_parent_cannot_shadow_its_callbacks() -> None:
    # class Mixin(IStrategy) after the base lands *before* IStrategy in the MRO.
    mixin = type("VetoMixin", (StandInFreqtradeParent,), {"confirm_trade_exit": lambda *a: False})
    with pytest.raises(StrategyContractError, match="confirm_trade_exit"):
        type("Child", (StandInBaseWithParent, mixin), {})


def test_a_harmless_mixin_after_the_base_is_accepted() -> None:
    mixin = type("Helpers", (), {"band": staticmethod(lambda x: x)})
    child = type("Child", (StandInBaseWithParent, mixin), {"timeframe": "5m"})
    assert child.band(3) == 3  # type: ignore[attr-defined]


def test_the_order_settings_cover_the_ticket() -> None:
    assert set(FORBIDDEN_ATTRIBUTES) == {"order_types", "order_time_in_force", "unfilledtimeout"}
