"""Account-scoped read endpoints (S2-08): halt state, portfolio and metrics.

Every route is declared ``account_viewer``: the account comes only from the session's active
account (ADR-012), never from a request parameter. Source labels are exactly ``live``,
``testnet``, ``simulated`` or ``unavailable`` (A40):

- ``halt``: the account's row (through ``account_tx`` and row-level security) and the platform row
  (through ``platform_read_tx``), both ``live``.
- ``portfolio`` and ``metrics``: the one local dry-run bot is bound to at most one account
  (``FREQTRADE_DRYRUN_ACCOUNT_ID``). For that account they are ``simulated``. For every other
  account, or when the bot cannot answer, they are ``unavailable`` with a ``reason`` and **every
  number null**: never zero, never a cached value. Sources are never summed together.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any, Final, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from sqlalchemy import text

from tradeapi.db import account_tx, platform_read_tx
from tradeapi.freqtrade_client import FreqtradeUnavailable, get_json
from tradeapi.rbac import Authz, Declaration, requires
from tradeapi.rbac.deps import engine_of
from tradeapi.settings import Settings
from tradecore.metrics import Trade, compute_metrics
from tradecore.money import MoneyError, to_decimal

__all__ = ["router"]

Source = Literal["live", "testnet", "simulated", "unavailable"]
NOT_BOUND: Final = "no simulated account bound"
NO_TRADES: Final = "no closed trades yet"
BAD_DATA: Final = "bot answered unexpected data"
ACCOUNT = [requires(Declaration.ACCOUNT_VIEWER)]

router = APIRouter(prefix="/api/v1", tags=["account"])


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


def _authz(request: Request) -> Authz:
    authz = request.state.authz
    if not isinstance(authz, Authz) or authz.active_account_id is None:
        raise RuntimeError("account routes need the account_viewer declaration")
    return authz


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


# Halt ---------------------------------------------------------------------------------------------


class HaltRow(BaseModel):
    source: Source
    halted: bool | None = None
    level: str | None = None
    reason: str | None = None
    set_at: datetime | None = None


class HaltOut(BaseModel):
    as_of: str
    account: HaltRow
    platform: HaltRow


def _halt(row: Any) -> HaltRow:
    if row is None:
        return HaltRow(source="unavailable", reason="no halt row")
    return HaltRow(source="live", halted=bool(row[0]), level=row[1], reason=row[2], set_at=row[3])


@router.get("/halt", response_model=HaltOut, dependencies=ACCOUNT)
async def halt(request: Request) -> HaltOut:
    authz = _authz(request)
    async with account_tx(engine_of(request), authz) as conn:
        account = (
            await conn.execute(
                text(
                    "SELECT halted, level, reason, set_at FROM halt_state"
                    " WHERE account_id = :a LIMIT 1"
                ),
                {"a": authz.active_account_id},
            )
        ).first()
    async with platform_read_tx(engine_of(request)) as conn:
        platform = (
            await conn.execute(
                text(
                    "SELECT halted, level, reason, set_at FROM halt_state"
                    " WHERE account_id IS NULL LIMIT 1"
                )
            )
        ).first()
    return HaltOut(as_of=_now(), account=_halt(account), platform=_halt(platform))


# Portfolio ----------------------------------------------------------------------------------------


class Balance(BaseModel):
    asset: str
    free: str | None
    used: str | None
    total: str | None


class PortfolioOut(BaseModel):
    source: Source
    as_of: str
    reason: str | None = None
    stake_currency: str | None = None
    total_in_stake: str | None = None
    balances: list[Balance]


def _dec(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, Decimal | int | str):
        raise MoneyError("not a number")
    return to_decimal(value)


def _bound(request: Request, authz: Authz) -> bool:
    bound = _settings(request).freqtrade_dryrun_account_id
    return bound is not None and bound == authz.active_account_id


@router.get("/portfolio", response_model=PortfolioOut, dependencies=ACCOUNT)
async def portfolio(request: Request) -> PortfolioOut:
    authz = _authz(request)
    if not _bound(request, authz):
        return PortfolioOut(source="unavailable", as_of=_now(), reason=NOT_BOUND, balances=[])
    try:
        data = await get_json(_settings(request), "balance")
        balances = [
            Balance(
                asset=str(item["currency"]),
                free=str(_dec(item["free"])),
                used=str(_dec(item["used"])),
                total=str(_dec(item["balance"])),
            )
            for item in data["currencies"]
        ]
        total = str(_dec(data["total"]))
        stake = str(data["stake"])
    except FreqtradeUnavailable as exc:
        return PortfolioOut(source="unavailable", as_of=_now(), reason=exc.reason, balances=[])
    except (KeyError, TypeError, MoneyError):
        return PortfolioOut(source="unavailable", as_of=_now(), reason=BAD_DATA, balances=[])
    return PortfolioOut(
        source="simulated",
        as_of=_now(),
        stake_currency=stake,
        total_in_stake=total,
        balances=balances,
    )


# Metrics ------------------------------------------------------------------------------------------


class MetricsOut(BaseModel):
    source: Source
    as_of: str
    scope: Literal["simulated"]
    reason: str | None = None
    basis: str | None = None
    trade_count: int | None = None
    net_pnl: str | None = None
    total_fees: str | None = None
    win_rate: str | None = None
    profit_factor: str | None = None
    max_drawdown: str | None = None
    sharpe: str | None = None


def _optional(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _trades(raw: list[Any]) -> list[Trade]:
    closed = [t for t in raw if not t["is_open"] and t.get("close_date")]
    closed.sort(key=lambda t: str(t["close_date"]))
    trades = []
    for t in closed:
        amount = _dec(t["amount"])
        entry = amount * _dec(t["open_rate"])
        exit_ = amount * _dec(t["close_rate"])
        fees = entry * _dec(t["fee_open"]) + exit_ * _dec(t["fee_close"])
        trades.append(
            Trade(
                entry_time=datetime.fromisoformat(str(t["open_date"]).replace("Z", "+00:00")),
                exit_time=datetime.fromisoformat(str(t["close_date"]).replace("Z", "+00:00")),
                entry_notional=entry,
                exit_notional=exit_,
                fees=fees,
                net_pnl=_dec(t["close_profit_abs"]),
            )
        )
    return trades


@router.get("/metrics", response_model=MetricsOut, dependencies=ACCOUNT)
async def metrics(
    request: Request, scope: Annotated[Literal["simulated"], Query()] = "simulated"
) -> MetricsOut:
    authz = _authz(request)
    if not _bound(request, authz):
        return MetricsOut(source="unavailable", as_of=_now(), scope=scope, reason=NOT_BOUND)
    try:
        settings = _settings(request)
        balance = await get_json(settings, "balance")
        listing = await get_json(settings, "trades?limit=500")
        trades = _trades(listing["trades"])
        start = _dec(balance["starting_capital"])
        if not trades:
            return MetricsOut(source="unavailable", as_of=_now(), scope=scope, reason=NO_TRADES)
        equity = [start]
        for trade in trades:
            equity.append(equity[-1] + trade.net_pnl)
        result = compute_metrics(
            equity=equity,
            trades=trades,
            periods_per_year=365,
            period_start=trades[0].entry_time,
            period_end=trades[-1].exit_time,
        )
    except FreqtradeUnavailable as exc:
        return MetricsOut(source="unavailable", as_of=_now(), scope=scope, reason=exc.reason)
    except (KeyError, TypeError, ValueError, MoneyError):
        return MetricsOut(source="unavailable", as_of=_now(), scope=scope, reason=BAD_DATA)
    return MetricsOut(
        source="simulated",
        as_of=_now(),
        scope=scope,
        basis="equity sampled at each closed trade of the local dry-run bot",
        trade_count=result.trade_count,
        net_pnl=str(result.net_pnl),
        total_fees=str(result.total_fees),
        win_rate=_optional(result.win_rate),
        profit_factor=_optional(result.profit_factor),
        max_drawdown=str(result.max_drawdown),
        sharpe=_optional(result.sharpe),
    )
