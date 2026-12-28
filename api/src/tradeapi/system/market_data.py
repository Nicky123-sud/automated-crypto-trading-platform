"""Is the stored market data current, and what was missed? (TD-66, #446). Reads only.

``GET /api/v1/system/market-data`` (any signed-in user): one line for each approved pair and series
of the two market-data services (S3-15, #324). ``candles`` keeps the six candle sizes; the
permission gate needs them to measure volatility (S4-28), so without them it refuses entries.
``recorder`` keeps order books and trades, for research only. Both write to
``market_data_status`` when a series was last complete, so a service that stopped is seen by its
silence, at the latest after :data:`LATE_AFTER`:

- ``current``: complete within that time.
- ``late``: not since then, while the same service still completes other series.
- ``not_running``: the service completed nothing in that time. It is switched off, it stopped, or it
  cannot reach the exchange: the database cannot tell which.
- ``never``: the service runs, but this series was never complete.

Only an open gap is counted: a candle gap that was filled later is not missing any more. If the
database does not answer, the route answers 503 and nothing is called current. Public market data,
no account data, no host or address.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Any, Final, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from tradeapi.errors import ApiError
from tradeapi.market.ws import PAIRS
from tradeapi.rbac import Declaration, requires
from tradeapi.rbac.deps import engine_of

__all__ = ["LATE_AFTER", "SERVICES", "read_series", "router"]

ServiceName = Literal["candles", "recorder"]
Series = Literal["1m", "5m", "15m", "1h", "4h", "1d", "book", "trades"]
SeriesState = Literal["current", "late", "not_running", "never"]

SERVICES: Final[dict[ServiceName, tuple[Series, ...]]] = {
    "candles": ("1m", "5m", "15m", "1h", "4h", "1d"),
    "recorder": ("book", "trades"),
}
EXCHANGE: Final = "binance"
LATE_AFTER: Final = timedelta(minutes=5)  # as `afrikafx status`: each service writes every minute
UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "unavailable", "The market data status is unavailable"
)

_NOW: Final = text("SELECT clock_timestamp()")
_STATUS: Final = text(
    "SELECT symbol, series, last_success_at FROM market_data_status WHERE exchange = :x"
)
_GAPS: Final = text(
    "SELECT symbol, series, count(*), sum(missing)::bigint, min(gap_start), max(gap_end)"
    " FROM market_data_gaps WHERE exchange = :x AND closed_at IS NULL GROUP BY symbol, series"
)

router = APIRouter(prefix="/api/v1", tags=["system"])


class GapsOut(BaseModel):
    count: int
    missing: int
    """Candles, order books or trades, by the series."""
    first: datetime
    last: datetime


class SeriesOut(BaseModel):
    symbol: str
    series: Series
    state: SeriesState
    last_complete_at: datetime | None
    gaps: GapsOut | None
    """The gaps that are still open; none is ``null``."""


class MarketServiceOut(BaseModel):
    name: ServiceName
    running: bool
    series: list[SeriesOut]


class MarketDataOut(BaseModel):
    checked_at: datetime
    late_after_seconds: int
    services: list[MarketServiceOut]


def read_series(
    now: datetime, status: Sequence[Any], gaps: Sequence[Any]
) -> list[MarketServiceOut]:
    """Every approved pair and series, whether or not anything is stored for it."""
    seen: dict[tuple[str, str], datetime] = {(r[0], r[1]): r[2] for r in status}
    missed = {(r[0], r[1]): GapsOut(count=r[2], missing=r[3], first=r[4], last=r[5]) for r in gaps}

    def fresh(at: datetime | None) -> bool:
        # A time in the future proves nothing: the clock was moved.
        return at is not None and timedelta(0) <= now - at <= LATE_AFTER

    out: list[MarketServiceOut] = []
    for name, series in SERVICES.items():
        keys = [(pair, one) for pair in PAIRS for one in series]
        running = any(fresh(seen.get(key)) for key in keys)

        def state(at: datetime | None, running: bool = running) -> SeriesState:
            if not running:
                return "not_running"
            if at is None:
                return "never"
            return "current" if fresh(at) else "late"

        out.append(
            MarketServiceOut(
                name=name,
                running=running,
                series=[
                    SeriesOut(
                        symbol=pair,
                        series=one,
                        state=state(seen.get((pair, one))),
                        last_complete_at=seen.get((pair, one)),
                        gaps=missed.get((pair, one)),
                    )
                    for pair, one in keys
                ],
            )
        )
    return out


@router.get(
    "/system/market-data",
    response_model=MarketDataOut,
    dependencies=[requires(Declaration.SESSION)],
)
async def market_data(request: Request) -> MarketDataOut:
    try:
        async with engine_of(request).begin() as conn:
            status = (await conn.execute(_STATUS, {"x": EXCHANGE})).all()
            gaps = (await conn.execute(_GAPS, {"x": EXCHANGE})).all()
            # Last: a series that was completed while this ran is not in the future.
            now: datetime = (await conn.execute(_NOW)).scalar_one()
    except (SQLAlchemyError, OSError):
        raise UNAVAILABLE from None
    return MarketDataOut(
        checked_at=now,
        late_after_seconds=int(LATE_AFTER.total_seconds()),
        services=read_series(now, status, gaps),
    )
