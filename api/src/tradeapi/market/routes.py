"""Shared market data (S2-08): candles from TimescaleDB and the latest public prices (S2-07).

Both are public market data, declared ``session`` (any signed-in context), the same for every
account. Every response carries ``source`` and ``as_of``; nothing is invented: an empty range or a
missing price is ``unavailable`` with ``null`` numbers.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from redis.exceptions import RedisError
from sqlalchemy import text

from tradeapi.errors import ApiError
from tradeapi.market.sources import Source
from tradeapi.market.ws import PAIRS, annotate
from tradeapi.rbac import Declaration, requires
from tradeapi.rbac.deps import engine_of

__all__ = ["MAX_ROWS", "router"]

MAX_ROWS: Final = 5_000
EXCHANGE: Final = "binance"
Pair = Literal["BTC/USDT", "ETH/USDT", "BNB/USDT"]
Timeframe = Literal["1m", "5m", "15m", "1h", "4h", "1d"]
BAD_RANGE: Final = ApiError(422, "invalid_range", "from must be before to, both with a time zone")

router = APIRouter(prefix="/api/v1", tags=["market"])


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


class CandleOut(BaseModel):
    open_time: datetime
    open: str
    high: str
    low: str
    close: str
    volume: str


class CandlesOut(BaseModel):
    source: Source
    as_of: str
    symbol: str
    timeframe: str
    rows: list[CandleOut]
    next_from: datetime | None


class PriceOut(BaseModel):
    symbol: str
    source: Source
    bid: str | None = None
    ask: str | None = None
    last: str | None = None
    exchange_ts: str | None = None
    stale: bool | None = None
    reason: str | None = None


class PricesOut(BaseModel):
    as_of: str
    prices: list[PriceOut]


@router.get("/candles", response_model=CandlesOut, dependencies=[requires(Declaration.SESSION)])
async def candles(
    request: Request,
    symbol: Pair,
    timeframe: Timeframe,
    start: Annotated[datetime, Query(alias="from")],
    end: Annotated[datetime, Query(alias="to")],
) -> CandlesOut:
    if start.tzinfo is None or end.tzinfo is None or start >= end:
        raise BAD_RANGE
    async with engine_of(request).begin() as conn:
        result = await conn.execute(
            text(
                "SELECT open_time, open, high, low, close, volume FROM candles"
                " WHERE exchange = :x AND symbol = :s AND timeframe = :tf"
                " AND open_time >= :a AND open_time < :b ORDER BY open_time LIMIT :n"
            ),
            {"x": EXCHANGE, "s": symbol, "tf": timeframe, "a": start, "b": end, "n": MAX_ROWS + 1},
        )
        rows = result.all()
    next_from = rows[MAX_ROWS][0] if len(rows) > MAX_ROWS else None
    out = [
        CandleOut(
            open_time=r[0],
            open=str(r[1]),
            high=str(r[2]),
            low=str(r[3]),
            close=str(r[4]),
            volume=str(r[5]),
        )
        for r in rows[:MAX_ROWS]
    ]
    return CandlesOut(
        source="live" if out else "unavailable",
        as_of=_now(),
        symbol=symbol,
        timeframe=timeframe,
        rows=out,
        next_from=next_from,
    )


@router.get("/prices", response_model=PricesOut, dependencies=[requires(Declaration.SESSION)])
async def prices(request: Request) -> PricesOut:
    redis = getattr(getattr(request.app.state, "auth", None), "redis", None)
    now_ms = int(request.app.state.clock() * 1000)
    out: list[PriceOut] = []
    for pair in PAIRS:
        try:
            raw = None if redis is None else await redis.get(f"prices:last:{pair.replace('/', '')}")
        except (RedisError, OSError, TimeoutError):
            raw, reason = None, "price feed unavailable"
        else:
            reason = "no price received yet" if redis is not None else "price feed unavailable"
        message = annotate(raw, now_ms) if raw is not None else None
        if message is not None and message["type"] == "status":
            reason = message["reason"]  # TD-13: a source the table does not know
            message = None
        if message is None:
            out.append(PriceOut(symbol=pair, source="unavailable", reason=reason))
            continue
        out.append(
            PriceOut(
                symbol=pair,
                source=message["source"],  # TD-13: the stored message's label, never invented
                bid=message["bid"],
                ask=message["ask"],
                last=message["last"],
                exchange_ts=message["exchange_ts"],
                stale=message["stale"],
            )
        )
    return PricesOut(as_of=_now(), prices=out)
