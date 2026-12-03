"""Exchange API key permission checker (FR-04, S1-10). Fail closed.

A key is accepted only if it can read and trade spot, and cannot withdraw, transfer internally
or universally, or trade margin, futures, options or portfolio margin. Any field that is missing
or not a boolean is treated as unsafe. Production keys must also be IP-restricted (NFR-04).

Adapters turn two Binance response shapes into ``KeyPermissions``:
- ``GET /sapi/v1/account/apiRestrictions`` (production; full permission set);
- ``GET /api/v3/account`` (spot testnet, which has no /sapi endpoints; narrower view).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields

__all__ = [
    "TESTNET_UNREPORTED",
    "KeyPermissions",
    "Verdict",
    "check_key",
    "check_testnet_key",
    "from_api_restrictions",
    "from_spot_account",
]


@dataclass(frozen=True, slots=True)
class KeyPermissions:
    can_read: bool | None
    can_trade_spot: bool | None
    can_withdraw: bool | None
    can_transfer_internal: bool | None
    can_transfer_universal: bool | None
    can_margin: bool | None
    can_futures: bool | None
    can_options: bool | None
    can_portfolio_margin: bool | None
    ip_restricted: bool | None


@dataclass(frozen=True, slots=True)
class Verdict:
    accepted: bool
    reasons: tuple[str, ...]


_MUST_BE_TRUE = ("can_read", "can_trade_spot")
_MUST_BE_FALSE = (
    "can_withdraw",
    "can_transfer_internal",
    "can_transfer_universal",
    "can_margin",
    "can_futures",
    "can_options",
    "can_portfolio_margin",
)


def check_key(
    perms: KeyPermissions,
    *,
    require_ip_restriction: bool,
    allow_unknown: frozenset[str] = frozenset(),
) -> Verdict:
    """Accept only a read + spot-trade key. Unknown fields are refused unless listed in
    ``allow_unknown``, which only the testnet path uses."""
    reasons: list[str] = []
    for f in fields(perms):
        value = getattr(perms, f.name)
        if not isinstance(value, bool):
            if f.name in allow_unknown or (
                f.name == "ip_restricted" and not require_ip_restriction
            ):
                continue
            reasons.append(f"{f.name} is unknown; refusing (fail closed)")
    for name in _MUST_BE_TRUE:
        if getattr(perms, name) is False:
            reasons.append(f"{name} must be enabled")
    for name in _MUST_BE_FALSE:
        if getattr(perms, name) is True:
            reasons.append(f"{name} must be disabled")
    if require_ip_restriction and perms.ip_restricted is False:
        reasons.append("ip_restricted must be enabled for this key")
    return Verdict(accepted=not reasons, reasons=tuple(reasons))


def _flag(raw: Mapping[str, object], key: str) -> bool | None:
    value = raw.get(key)
    return value if isinstance(value, bool) else None


def from_api_restrictions(raw: Mapping[str, object]) -> KeyPermissions:
    """Map Binance ``/sapi/v1/account/apiRestrictions``."""
    return KeyPermissions(
        can_read=_flag(raw, "enableReading"),
        can_trade_spot=_flag(raw, "enableSpotAndMarginTrading"),
        can_withdraw=_flag(raw, "enableWithdrawals"),
        can_transfer_internal=_flag(raw, "enableInternalTransfer"),
        can_transfer_universal=_flag(raw, "permitsUniversalTransfer"),
        can_margin=_flag(raw, "enableMargin"),
        can_futures=_flag(raw, "enableFutures"),
        can_options=_flag(raw, "enableVanillaOptions"),
        can_portfolio_margin=_flag(raw, "enablePortfolioMarginTrading"),
        ip_restricted=_flag(raw, "ipRestrict"),
    )


def from_spot_account(raw: Mapping[str, object]) -> KeyPermissions:
    """Map Binance ``/api/v3/account`` (works on the spot testnet).

    This endpoint does not report transfer, futures, options or IP restriction, so those fields
    stay unknown; use it only with ``require_ip_restriction=False`` and the testnet-only flag below.
    """
    permissions = raw.get("permissions")
    perms = (
        {p for p in permissions if isinstance(p, str)} if isinstance(permissions, list) else None
    )
    can_trade = _flag(raw, "canTrade")
    return KeyPermissions(
        can_read=True if raw else None,
        can_trade_spot=(can_trade and "SPOT" in perms) if can_trade is not None and perms else None,
        can_withdraw=_flag(raw, "canWithdraw"),
        can_transfer_internal=None,
        can_transfer_universal=None,
        can_margin=("MARGIN" in perms) if perms is not None else None,
        can_futures=None,
        can_options=None,
        can_portfolio_margin=None,
        ip_restricted=None,
    )


# Fields the spot testnet's /api/v3/account cannot report. Testnet keys hold no real funds.
TESTNET_UNREPORTED = frozenset(
    {
        "can_transfer_internal",
        "can_transfer_universal",
        "can_futures",
        "can_options",
        "can_portfolio_margin",
        "ip_restricted",
    }
)


def check_testnet_key(raw: Mapping[str, object]) -> Verdict:
    """Testnet only: check what /api/v3/account can show. Never use for a production key."""
    return check_key(
        from_spot_account(raw), require_ip_restriction=False, allow_unknown=TESTNET_UNREPORTED
    )
