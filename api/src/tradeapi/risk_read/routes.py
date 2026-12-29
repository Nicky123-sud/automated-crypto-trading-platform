"""The account's risk state and its open positions, read only (S4-17 Part A, #297; S4-18, #298).

- ``GET /api/v1/accounts/{account_id}/risk``: the limits, equity, the use of the daily loss limit,
  the capital floor, exposure against its caps, the halt and the newest risk events.
- ``GET /api/v1/accounts/{account_id}/positions``: each open position with its average cost, value,
  unrealised result and the state of its protective stop.

Both are ``account_viewer`` for the session's own account; any other id is 404. They decide nothing:
the risk service does, from the same data. Money and quantities are Decimal strings. A ``_fraction``
is a share (``0.02`` is 2%), rounded to six places to the side that looks worse.

**What is not known is said, never guessed.** Each part has a ``status`` or a ``source``; when it is
not known its numbers are null and ``reason`` is a fixed word. Data is as old as the risk service
accepts it, by the database clock: equity 90 seconds, prices 30, the comparison of the books 120.

- ``source``: ``simulated`` (a practice account's own books, ADR-017), ``testnet``, or
  ``unavailable``. Never ``live``. Freqtrade's database is never read (ADR-011).
- **Limits.** ``platform_maximum`` is what the owner approved. ``account_value`` is this account's
  own stricter value (TD-67), null if it has none. ``in_force`` is what the risk service uses: the
  lower of that value and the one in its file. ``waiting`` is a change that has not taken effect.
  A limit is where the service refuses or halts, not a promise that a loss stays below it.
- **The floor** is the one in use: the highest of the stored floor, the one that the drawdown limit
  in force gives, and the ratchet's (A45). ``floor_updated_at`` is null unless it is the stored one.
- **A stop** is ``confirmed`` only if the bot was heard and listed its open orders, both within two
  minutes, and the listed stops cover the whole position; ``missing`` if they do not; ``unknown``
  otherwise.
- **Average cost** includes the buy fees (A71). The unrealised result is the value at the best bid
  less that cost, before the fee of selling.
- Exposure and positions exist for practice accounts only: no testnet account has reconciled
  positions yet (S4-24).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Decimal
from http import HTTPStatus
from typing import Final, Literal
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.account.routes import HaltRow, read_halts
from tradeapi.auth.routes import NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.errors import ApiError
from tradeapi.orders.routes import READ, session_account
from tradeapi.orders.store import database_now
from tradeapi.owner.stepup import authz_of
from tradeapi.risk_read import store
from tradeapi.risk_read.positions import Position, PositionError, open_positions
from tradeapi.settings import Settings
from tradecore.config import APPROVED_CEILINGS, RiskConfig, load_risk_config

__all__ = [
    "MONEY",
    "NOT_BUILT",
    "NO_CAPITAL",
    "PRACTICE",
    "UNAVAILABLE",
    "CapitalOut",
    "EquityOut",
    "ExposureOut",
    "Known",
    "Source",
    "State",
    "read_state",
    "router",
    "source_of",
]

EVENTS: Final = 20
ZERO: Final = Decimal(0)
SHARE: Final = Decimal("0.000001")
MONEY: Final = Decimal("0.00000001")
NO_CAPITAL: Final = "no_starting_capital"
NOT_BUILT: Final = "testnet_positions_not_built"
PRACTICE: Final = "simulated"

log = structlog.get_logger("tradeapi")
router = APIRouter(prefix="/api/v1/accounts", tags=["risk"], dependencies=[Depends(rate_limit)])

UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "unavailable", "The risk state is unavailable"
)

Source = Literal["testnet", "simulated", "unavailable"]
Known = Literal["known", "unknown"]


# What is served ----------------------------------------------------------------------------------


class Limit(BaseModel):
    platform_maximum: str
    account_value: str | None
    in_force: str | None


class WaitingOut(BaseModel):
    id: UUID
    risk_per_trade: str
    daily_loss: str
    max_drawdown: str
    set_at: datetime
    effective_at: datetime


class LimitsOut(BaseModel):
    status: Known
    reason: str | None
    risk_per_trade: Limit
    daily_loss: Limit
    max_drawdown: Limit
    pair_exposure: Limit
    total_exposure: Limit
    waiting: WaitingOut | None  # a change of this account's own limits (TD-67)


class EquityOut(BaseModel):
    status: Known
    reason: str | None
    value: str | None
    taken_at: datetime | None  # of the last snapshot, also when it is too old to be shown


class DailyLossOut(BaseModel):
    status: Known
    reason: str | None
    trading_day: date
    resets_at: datetime
    start_equity: str | None
    start_taken_at: datetime | None
    loss_fraction: str | None  # negative after a gain
    limit_used_fraction: str | None  # 1 is the whole limit; 0 after a gain
    paused: bool
    pause_reason: str | None
    paused_at: datetime | None


class CapitalOut(BaseModel):
    status: Known
    reason: str | None
    starting: str | None
    floor: str | None
    floor_updated_at: datetime | None
    above_floor: str | None  # equity less the floor; negative below it
    drawdown_fraction: str | None  # below the starting capital; negative above it


class PairExposure(BaseModel):
    pair: str
    held: str  # notional at the bid
    pending: str  # approved entries that may still fill
    total: str
    equity_fraction: str
    price: str | None
    price_at: datetime | None


class ExposureOut(BaseModel):
    status: Known
    reason: str | None
    total: str | None
    equity_fraction: str | None
    pairs: list[PairExposure]


class RiskEvent(BaseModel):
    at: datetime
    type: str
    severity: Literal["info", "warning", "critical"]
    pair: str | None
    reasons: list[str]


class RiskOut(BaseModel):
    source: Source
    reason: str | None
    as_of: datetime
    limits: LimitsOut
    equity: EquityOut
    daily_loss: DailyLossOut
    capital: CapitalOut
    exposure: ExposureOut
    account_halt: HaltRow
    platform_halt: HaltRow
    events: list[RiskEvent]


class StopOut(BaseModel):
    status: Literal["confirmed", "missing", "unknown"]
    reason: str | None
    price: str | None  # the lowest, if there are several
    quantity: str | None
    checked_at: datetime | None  # when the bot last listed its open orders


class PositionOut(BaseModel):
    pair: str
    quantity: str
    average_cost: str
    cost: str
    opened_at: datetime
    price_status: Known
    price: str | None
    price_at: datetime | None
    value: str | None
    unrealised_pnl: str | None
    unrealised_pnl_fraction: str | None
    stop: StopOut


class PositionsOut(BaseModel):
    source: Source
    reason: str | None
    as_of: datetime
    compared_at: datetime | None  # when the books were last compared without an open difference
    positions: list[PositionOut]


# How it is worked out ----------------------------------------------------------------------------


def _plain(value: Decimal) -> str:
    return format(value, "f")


def _money(value: Decimal, rounding: str = ROUND_HALF_EVEN) -> str:
    return _plain(value.quantize(MONEY, rounding=rounding))


def _share(part: Decimal, whole: Decimal, rounding: str = ROUND_CEILING) -> str:
    share = (part / whole).quantize(SHARE, rounding=rounding)
    return _plain(share if share else ZERO.quantize(SHARE))  # never "-0.000000"


def _config(settings: Settings) -> RiskConfig | None:
    try:
        return None if settings.risk_config is None else load_risk_config(settings.risk_config)
    except Exception as exc:  # shown as unknown; the risk service refuses every entry by itself
        log.error("risk_config_unreadable", error_type=type(exc).__name__)
        return None


def _in_force(config: RiskConfig | None, own: store.OwnLimits | None) -> store.LimitValues | None:
    """As ``riskengine.limits.strictest``: the lower of the file's value and the account's."""
    if config is None or own is None:
        return None
    mine = own.in_force
    return store.LimitValues(
        min(config.risk_per_trade, mine.risk_per_trade),
        min(config.daily_loss_limit, mine.daily_loss_limit),
        min(config.max_drawdown, mine.max_drawdown),
    )


def _limits_reason(config: RiskConfig | None, own: store.OwnLimits | None) -> str | None:
    if config is None:
        return "limits_unreadable"
    return "account_limits_unknown" if own is None else None


def _limits(config: RiskConfig | None, own: store.OwnLimits | None) -> LimitsOut:
    used = _in_force(config, own)

    def limit(name: str, *, choice: bool = True) -> Limit:
        maximum = APPROVED_CEILINGS[name]
        mine = getattr(own.in_force, name) if choice and own is not None else maximum
        source = used if choice else config if used is not None else None
        return Limit(
            platform_maximum=_plain(maximum),
            account_value=_plain(mine) if mine < maximum else None,
            in_force=None if source is None else _plain(getattr(source, name)),
        )

    waiting = None if own is None else own.waiting
    return LimitsOut(
        status="unknown" if used is None else "known",
        reason=_limits_reason(config, own),
        risk_per_trade=limit("risk_per_trade"),
        daily_loss=limit("daily_loss_limit"),
        max_drawdown=limit("max_drawdown"),
        pair_exposure=limit("max_pair_exposure", choice=False),
        total_exposure=limit("max_total_exposure", choice=False),
        waiting=None
        if waiting is None
        else WaitingOut(
            id=waiting.id,
            risk_per_trade=_plain(waiting.values.risk_per_trade),
            daily_loss=_plain(waiting.values.daily_loss_limit),
            max_drawdown=_plain(waiting.values.max_drawdown),
            set_at=waiting.set_at,
            effective_at=waiting.effective_at,
        ),
    )


def _fresh(found: store.Snapshot | None, now: datetime) -> Decimal | None:
    if found is None or not timedelta(0) <= now - found.taken_at <= store.EQUITY_MAX_AGE:
        return None
    return found.equity


def _equity(found: store.Snapshot | None, now: datetime) -> EquityOut:
    value = _fresh(found, now)
    reason = None if value is not None else "no_equity" if found is None else "equity_stale"
    return EquityOut(
        status="unknown" if value is None else "known",
        reason=reason,
        value=None if value is None else _plain(value),
        taken_at=None if found is None else found.taken_at,
    )


def _daily(
    now: datetime,
    start: store.Snapshot | None,
    equity: Decimal | None,
    pause: store.Pause | None,
    limit: Decimal | None,
) -> DailyLossOut:
    midnight = datetime.combine(now.date(), time(0, 0), tzinfo=UTC)
    on_time = (
        start is not None
        and start.equity > 0
        and start.taken_at - midnight <= store.START_OF_DAY_TOLERANCE
    )
    reason = "start_of_day_unknown" if not on_time else "equity_unknown" if equity is None else None
    loss = used = None
    if start is not None and equity is not None and reason is None:
        loss = _share(start.equity - equity, start.equity)
        if limit is not None:
            used = _share(max(start.equity - equity, ZERO), start.equity * limit)
    return DailyLossOut(
        status="unknown" if reason else "known",
        reason=reason,
        trading_day=now.date(),
        resets_at=midnight + timedelta(days=1),
        start_equity=None if start is None else _plain(start.equity),
        start_taken_at=None if start is None else start.taken_at,
        loss_fraction=loss,
        limit_used_fraction=used,
        paused=pause is not None,
        pause_reason=None if pause is None else pause.reason,
        paused_at=None if pause is None else pause.paused_at,
    )


def _capital(
    found: store.Capital | None,
    equity: Decimal | None,
    drawdown: Decimal | None,
    unread: str | None,
) -> CapitalOut:
    """``drawdown``: the limit in force; ``None`` if it cannot be read, for the reason ``unread``.
    The floor in use is then not known either, so none is shown."""
    if found is None:
        return CapitalOut(
            status="unknown",
            reason=NO_CAPITAL,
            starting=None,
            floor=None,
            floor_updated_at=None,
            above_floor=None,
            drawdown_fraction=None,
        )
    floor = None if drawdown is None else found.floor_in_use(drawdown)
    known = equity is not None and floor is not None
    return CapitalOut(
        status="known",
        reason=unread if floor is None else None if known else "equity_unknown",
        starting=_plain(found.starting),
        floor=None if floor is None else _plain(floor),
        floor_updated_at=found.updated_at if floor == found.floor else None,
        above_floor=None
        if equity is None or floor is None
        else _money(equity - floor, ROUND_FLOOR),
        drawdown_fraction=None
        if equity is None
        else _share(found.starting - equity, found.starting),
    )


def _no_exposure(reason: str) -> ExposureOut:
    return ExposureOut(status="unknown", reason=reason, total=None, equity_fraction=None, pairs=[])


def _exposure(pairs: list[store.Valued], equity: Decimal | None, now: datetime) -> ExposureOut:
    """As the exposure caps count it (``riskengine.practice.exposure``): one stale price of a held
    pair makes the whole unknown."""
    if equity is None or equity <= 0:
        return _no_exposure("equity_unknown")
    items: list[PairExposure] = []
    total = ZERO
    for one in pairs:
        bid = one.fresh_bid(now)
        if one.held != 0 and bid is None:
            return _no_exposure("price_stale")
        held = one.held * bid if bid is not None else ZERO
        both = held + one.pending
        total += both
        items.append(
            PairExposure(
                pair=one.pair,
                held=_money(held),
                pending=_money(one.pending),
                total=_money(both),
                equity_fraction=_share(both, equity),
                price=None if bid is None else _plain(bid),
                price_at=one.marked_at,
            )
        )
    return ExposureOut(
        status="known",
        reason=None,
        total=_money(total),
        equity_fraction=_share(total, equity),
        pairs=items,
    )


def _stop(
    position: Position, stops: list[store.Stop], watch: store.Watch, now: datetime
) -> StopOut:
    if (why := watch.stops_distrust(now)) is not None:
        return StopOut(
            status="unknown",
            reason=why,
            price=None,
            quantity=None,
            checked_at=watch.orders_at,
        )
    mine = [s for s in stops if s.pair == position.pair]
    covered = sum((s.quantity for s in mine), ZERO)
    reason = "no_stop" if not mine else "part_uncovered" if covered < position.quantity else None
    return StopOut(
        status="confirmed" if reason is None else "missing",
        reason=reason,
        price=_plain(min(s.price for s in mine)) if mine else None,
        quantity=_plain(covered) if mine else None,
        checked_at=watch.orders_at,
    )


def _position(
    position: Position, valued: store.Valued | None, stop: StopOut, now: datetime
) -> PositionOut:
    bid = None if valued is None else valued.fresh_bid(now)
    value = None if bid is None else position.quantity * bid
    pnl = None if value is None else value - position.cost
    return PositionOut(
        pair=position.pair,
        quantity=_plain(position.quantity),
        average_cost=_money(position.cost / position.quantity),
        cost=_money(position.cost),
        opened_at=position.opened_at,
        price_status="unknown" if bid is None else "known",
        price=None if bid is None else _plain(bid),
        price_at=None if valued is None else valued.marked_at,
        value=None if value is None else _money(value),
        unrealised_pnl=None if pnl is None else _money(pnl, ROUND_FLOOR),
        unrealised_pnl_fraction=None if pnl is None else _share(pnl, position.cost, ROUND_FLOOR),
        stop=stop,
    )


@dataclass(frozen=True)
class State:
    """What the risk page and the capital page (S4-13 Part C) both show, read and judged once."""

    now: datetime
    capital: store.Capital | None
    fresh: Decimal | None  # the equity, if it is young enough to be shown
    equity: EquityOut
    part: CapitalOut
    limits: LimitsOut
    in_force: store.LimitValues | None
    exposure: ExposureOut
    distrust: str | None  # why the practice books are not to be shown as known
    pairs: list[store.Valued]
    cash: Decimal | None


async def read_state(conn: AsyncConnection, account_id: UUID, settings: Settings) -> State:
    config = _config(settings)
    own = await store.own_limits(conn, account_id)
    used = _in_force(config, own)
    now = (await database_now(conn)).astimezone(UTC)
    capital = await store.capital(conn, account_id)
    found = None if capital is None else await store.equity(conn, account_id, capital.label)
    fresh = _fresh(found, now)
    why: str | None = NO_CAPITAL if capital is None else NOT_BUILT
    pairs: list[store.Valued] = []
    cash = None
    if capital is not None and capital.label == PRACTICE:
        why = (await store.watch(conn, account_id)).distrust(now)
        pairs, cash = await store.exposure_and_cash(conn, account_id)
    return State(
        now=now,
        capital=capital,
        fresh=fresh,
        equity=_equity(found, now),
        part=_capital(
            capital,
            fresh,
            None if used is None else used.max_drawdown,
            _limits_reason(config, own),
        ),
        limits=_limits(config, own),
        in_force=used,
        exposure=_no_exposure(why) if why is not None else _exposure(pairs, fresh, now),
        distrust=why,
        pairs=pairs,
        cash=cash,
    )


# Routes ------------------------------------------------------------------------------------------


@router.get("/{account_id}/risk", response_model=RiskOut, dependencies=READ)
async def risk(account_id: UUID, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    settings: Settings = request.app.state.settings
    try:
        halts = await read_halts(request)
        async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
            state = await read_state(conn, account_id, settings)
            now, capital = state.now, state.capital
            start = None
            if capital is not None:
                start = await store.start_of_day(conn, account_id, capital.label, now.date())
            pause = await store.pause(conn, account_id, now.date())
            events = await store.events(conn, account_id, EVENTS)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    out = RiskOut(
        source=source_of(state.capital),
        reason=NO_CAPITAL if capital is None else None,
        as_of=now,
        limits=state.limits,
        equity=state.equity,
        daily_loss=_daily(
            now,
            start,
            state.fresh,
            pause,
            None if state.in_force is None else state.in_force.daily_loss_limit,
        ),
        capital=state.part,
        exposure=state.exposure,
        account_halt=halts.account,
        platform_halt=halts.platform,
        events=[
            RiskEvent(
                at=e.occurred_at,
                type=e.event_type,
                severity=e.severity,  # type: ignore[arg-type]  # the table's CHECK
                pair=e.pair,
                reasons=e.reasons,
            )
            for e in events
        ],
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


def source_of(capital: store.Capital | None) -> Source:
    if capital is None:
        return "unavailable"
    return "simulated" if capital.label == PRACTICE else "testnet"


@router.get("/{account_id}/positions", response_model=PositionsOut, dependencies=READ)
async def positions(account_id: UUID, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    try:
        async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
            now = await database_now(conn)
            capital = await store.capital(conn, account_id)
            if capital is None or capital.label != PRACTICE:
                reason = NO_CAPITAL if capital is None else NOT_BUILT
                return _answer(_none(reason, now, None))
            watch = await store.watch(conn, account_id)
            if (why := watch.distrust(now)) is not None:
                return _answer(_none(why, now, watch.compared_at))
            fills = await store.open_fills(conn, account_id)
            pairs = {p.pair: p for p in await store.exposure(conn, account_id)}
            stops = await store.stops(conn, account_id)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    try:
        held = open_positions(fills)
    except PositionError:
        return _answer(_none("position_unknown", now, watch.compared_at))
    out = PositionsOut(
        source=PRACTICE,
        reason=None,
        as_of=now,
        compared_at=watch.compared_at,
        positions=[_position(p, pairs.get(p.pair), _stop(p, stops, watch, now), now) for p in held],
    )
    return _answer(out)


def _none(reason: str, now: datetime, compared_at: datetime | None) -> PositionsOut:
    return PositionsOut(
        source="unavailable", reason=reason, as_of=now, compared_at=compared_at, positions=[]
    )


def _answer(out: PositionsOut) -> JSONResponse:
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
