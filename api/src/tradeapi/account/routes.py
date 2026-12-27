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
- Freqtrade prints trade dates without a time zone (``2026-01-01 10:00:00``); they are UTC. At this
  boundary a naive date is read as UTC and an aware one is converted to UTC, because ``tradecore``
  refuses naive datetimes.
- ``metrics`` reads the bot's whole closed-trade history, page by page (the bot serves at most
  ``TRADES_PAGE`` per call). If the pages do not add up to the bot's ``total_trades``, or the
  history exceeds ``MAX_TRADES``, the answer is ``unavailable``: metrics are never computed on a
  silently truncated history.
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

__all__ = ["HaltRow", "read_halts", "router"]

Source = Literal["live", "testnet", "simulated", "unavailable"]
NOT_BOUND: Final = "no simulated account bound"
NO_TRADES: Final = "no closed trades yet"
BAD_DATA: Final = "bot answered unexpected data"
TRUNCATED: Final = "trade history incomplete"
TRADES_PAGE: Final = 500
MAX_TRADES: Final = 100_000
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


async def read_halts(request: Request) -> HaltOut:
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


@router.get("/halt", response_model=HaltOut, dependencies=ACCOUNT)
async def halt(request: Request) -> HaltOut:
    return await read_halts(request)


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


def utc(value: Any) -> datetime:
    """A Freqtrade date as an aware UTC datetime; a date without a time zone is UTC."""
    if not isinstance(value, str):
        raise TypeError("a trade date must be a string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


class TruncatedHistoryError(Exception):
    """The bot's trade pages do not cover its whole history."""


async def _all_trades(settings: Settings) -> list[Any]:
    """Every trade the bot holds, following ``offset`` until ``total_trades`` is reached."""
    collected: list[Any] = []
    total: int | None = None
    while total is None or len(collected) < total:
        page = await get_json(settings, f"trades?limit={TRADES_PAGE}&offset={len(collected)}")
        rows = page["trades"]
        reported = page["total_trades"]
        if not isinstance(rows, list) or type(reported) is not int or reported < 0:
            raise TypeError("unexpected trade page")
        if total is None:
            total = reported
            if total > MAX_TRADES:
                raise TruncatedHistoryError
        elif reported != total:
            raise TruncatedHistoryError  # the history changed while it was being read
        if not rows and len(collected) < total:
            raise TruncatedHistoryError
        collected.extend(rows)
    if len(collected) != total:
        raise TruncatedHistoryError
    return collected


def _trades(raw: list[Any]) -> list[Trade]:
    closed = [t for t in raw if not t["is_open"] and t.get("close_date")]
    trades = []
    for t in closed:
        amount = _dec(t["amount"])
        entry = amount * _dec(t["open_rate"])
        exit_ = amount * _dec(t["close_rate"])
        fees = entry * _dec(t["fee_open"]) + exit_ * _dec(t["fee_close"])
        trades.append(
            Trade(
                entry_time=utc(t["open_date"]),
                exit_time=utc(t["close_date"]),
                entry_notional=entry,
                exit_notional=exit_,
                fees=fees,
                net_pnl=_dec(t["close_profit_abs"]),
            )
        )
    trades.sort(key=lambda trade: trade.exit_time)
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
        trades = _trades(await _all_trades(settings))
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
            period_start=min(trade.entry_time for trade in trades),
            period_end=trades[-1].exit_time,
        )
    except FreqtradeUnavailable as exc:
        return MetricsOut(source="unavailable", as_of=_now(), scope=scope, reason=exc.reason)
    except TruncatedHistoryError:
        return MetricsOut(source="unavailable", as_of=_now(), scope=scope, reason=TRUNCATED)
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
