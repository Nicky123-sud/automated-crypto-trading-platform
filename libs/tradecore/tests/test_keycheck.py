from dataclasses import fields, replace
from itertools import product

import pytest

from tradecore.keycheck import (
    KeyPermissions,
    check_key,
    check_testnet_key,
    from_api_restrictions,
    from_spot_account,
)

SAFE = KeyPermissions(
    can_read=True,
    can_trade_spot=True,
    can_withdraw=False,
    can_transfer_internal=False,
    can_transfer_universal=False,
    can_margin=False,
    can_futures=False,
    can_options=False,
    can_portfolio_margin=False,
    ip_restricted=True,
)
FIELDS = [f.name for f in fields(KeyPermissions)]
MUST_BE_TRUE = {"can_read", "can_trade_spot", "ip_restricted"}


def test_safe_key_is_accepted() -> None:
    verdict = check_key(SAFE, require_ip_restriction=True)
    assert verdict.accepted
    assert verdict.reasons == ()


@pytest.mark.parametrize("combo", list(product([True, False], repeat=len(FIELDS))))
def test_every_boolean_combination(combo: tuple[bool, ...]) -> None:
    perms = KeyPermissions(**dict(zip(FIELDS, combo, strict=True)))
    expected = all(
        value is (name in MUST_BE_TRUE) for name, value in zip(FIELDS, combo, strict=True)
    )
    assert check_key(perms, require_ip_restriction=True).accepted is expected


@pytest.mark.parametrize("name", FIELDS)
def test_unknown_field_is_refused(name: str) -> None:
    verdict = check_key(replace(SAFE, **{name: None}), require_ip_restriction=True)
    assert not verdict.accepted
    assert any("unknown" in r for r in verdict.reasons)


def test_ip_restriction_optional_only_when_not_required() -> None:
    no_ip = replace(SAFE, ip_restricted=False)
    assert not check_key(no_ip, require_ip_restriction=True).accepted
    assert check_key(no_ip, require_ip_restriction=False).accepted
    assert check_key(replace(SAFE, ip_restricted=None), require_ip_restriction=False).accepted


BINANCE_SAFE = {
    "ipRestrict": True,
    "createTime": 1700000000000,
    "enableReading": True,
    "enableSpotAndMarginTrading": True,
    "enableWithdrawals": False,
    "enableInternalTransfer": False,
    "permitsUniversalTransfer": False,
    "enableMargin": False,
    "enableFutures": False,
    "enableVanillaOptions": False,
    "enablePortfolioMarginTrading": False,
    "enableFixApiTrade": False,
    "enableFixReadOnly": False,
}


def test_binance_restrictions_safe() -> None:
    assert check_key(from_api_restrictions(BINANCE_SAFE), require_ip_restriction=True).accepted


@pytest.mark.parametrize(
    "key",
    [
        "enableWithdrawals",
        "enableInternalTransfer",
        "permitsUniversalTransfer",
        "enableMargin",
        "enableFutures",
        "enableVanillaOptions",
        "enablePortfolioMarginTrading",
    ],
)
def test_binance_restrictions_unsafe_flag(key: str) -> None:
    raw = {**BINANCE_SAFE, key: True}
    assert not check_key(from_api_restrictions(raw), require_ip_restriction=True).accepted


@pytest.mark.parametrize("value", ["true", 1, None])
def test_binance_non_boolean_is_unknown(value: object) -> None:
    raw = {**BINANCE_SAFE, "enableWithdrawals": value}
    assert not check_key(from_api_restrictions(raw), require_ip_restriction=True).accepted


def test_binance_missing_field_refused() -> None:
    raw = {k: v for k, v in BINANCE_SAFE.items() if k != "enableMargin"}
    assert not check_key(from_api_restrictions(raw), require_ip_restriction=True).accepted


TESTNET_SAFE = {"canTrade": True, "canWithdraw": False, "canDeposit": True, "permissions": ["SPOT"]}


def test_testnet_safe() -> None:
    assert check_testnet_key(TESTNET_SAFE).accepted


@pytest.mark.parametrize(
    "raw",
    [
        {**TESTNET_SAFE, "canWithdraw": True},
        {**TESTNET_SAFE, "canTrade": False},
        {**TESTNET_SAFE, "permissions": ["SPOT", "MARGIN"]},
        {**TESTNET_SAFE, "permissions": []},
        {**TESTNET_SAFE, "permissions": "SPOT"},
        {k: v for k, v in TESTNET_SAFE.items() if k != "canWithdraw"},
        {},
    ],
)
def test_testnet_unsafe(raw: dict[str, object]) -> None:
    assert not check_testnet_key(raw).accepted


def test_testnet_view_alone_is_not_enough_for_production() -> None:
    perms = from_spot_account(TESTNET_SAFE)
    assert not check_key(perms, require_ip_restriction=True).accepted
    assert not check_key(perms, require_ip_restriction=False).accepted
