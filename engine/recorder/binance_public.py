"""Public L2 order-book and trade recorder for Binance spot (S1-09). No API key.

Streams come from ``wss://data-stream.binance.vision``, Binance's market-data-only WebSocket host:
``<symbol>@depth@100ms`` (diff depth) and ``<symbol>@aggTrade``. A local book is kept per symbol
with Binance's documented procedure: buffer diff events, take one public REST depth snapshot,
drop events already contained in it, then apply events whose ``U`` follows the previous ``u``.
Any gap in the sequence forces a resync, which is logged. The REST snapshot is the only REST call;
it is part of the WebSocket book procedure and needs no key.

This module holds the pure logic (parsing and book state). Network and database IO live in
``engine.recorder.__main__`` so the logic can be tested with recorded messages.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

__all__ = [
    "REST_BASE_URL",
    "WS_BASE_URL",
    "BookSnapshot",
    "DepthEvent",
    "LocalBook",
    "OutOfSyncError",
    "Trade",
    "parse_agg_trade",
    "parse_depth_event",
    "stream_url",
]

WS_BASE_URL = "wss://data-stream.binance.vision"
REST_BASE_URL = "https://data-api.binance.vision"


class OutOfSyncError(Exception):
    """The diff stream skipped an update; the book must be rebuilt from a new snapshot."""


def _ms_to_datetime(ms: int) -> datetime:
    return datetime.fromtimestamp(ms // 1000, tz=UTC).replace(microsecond=(ms % 1000) * 1000)


def stream_url(symbols: list[str], base: str = WS_BASE_URL) -> str:
    if not base.startswith("wss://"):
        raise ValueError("only wss:// stream URLs are allowed")
    names = [f"{s.lower()}@{kind}" for s in symbols for kind in ("depth@100ms", "aggTrade")]
    return f"{base.rstrip('/')}/stream?streams={'/'.join(names)}"


@dataclass(frozen=True, slots=True)
class DepthEvent:
    symbol: str
    event_ts: datetime
    first_id: int  # U
    final_id: int  # u
    bids: list[tuple[Decimal, Decimal]]
    asks: list[tuple[Decimal, Decimal]]


@dataclass(frozen=True, slots=True)
class Trade:
    symbol: str
    trade_id: str
    exchange_ts: datetime
    price: Decimal
    amount: Decimal
    side: str  # taker side


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    symbol: str
    exchange_ts: datetime
    last_update_id: int
    bids: list[list[str]]
    asks: list[list[str]]


def _levels(raw: list[list[Any]]) -> list[tuple[Decimal, Decimal]]:
    out = []
    for price, qty in raw:
        p, q = Decimal(str(price)), Decimal(str(qty))
        if p <= 0 or q < 0:
            raise ValueError(f"invalid book level {[price, qty]}")
        out.append((p, q))
    return out


def parse_depth_event(data: dict[str, Any]) -> DepthEvent:
    if data.get("e") != "depthUpdate":
        raise ValueError(f"not a depthUpdate event: {data.get('e')}")
    return DepthEvent(
        symbol=str(data["s"]),
        event_ts=_ms_to_datetime(int(data["E"])),
        first_id=int(data["U"]),
        final_id=int(data["u"]),
        bids=_levels(data["b"]),
        asks=_levels(data["a"]),
    )


def parse_agg_trade(data: dict[str, Any]) -> Trade:
    if data.get("e") != "aggTrade":
        raise ValueError(f"not an aggTrade event: {data.get('e')}")
    price, amount = Decimal(str(data["p"])), Decimal(str(data["q"]))
    if price <= 0 or amount <= 0:
        raise ValueError("trade price and amount must be positive")
    return Trade(
        symbol=str(data["s"]),
        trade_id=str(data["a"]),
        exchange_ts=_ms_to_datetime(int(data["T"])),
        price=price,
        amount=amount,
        side="sell" if data["m"] else "buy",  # m = buyer is maker, so the taker sold
    )


@dataclass
class LocalBook:
    """One symbol's book, synchronised from a REST snapshot plus the diff stream."""

    symbol: str
    bids: dict[Decimal, Decimal] = field(default_factory=dict)
    asks: dict[Decimal, Decimal] = field(default_factory=dict)
    last_update_id: int | None = None
    last_event_ts: datetime | None = None
    synced: bool = False
    _buffer: list[DepthEvent] = field(default_factory=list)

    def reset(self) -> None:
        self.bids.clear()
        self.asks.clear()
        self.last_update_id = None
        self.last_event_ts = None
        self.synced = False
        self._buffer.clear()

    def on_event(self, event: DepthEvent) -> None:
        """Buffer until a snapshot is loaded, then apply. Raises OutOfSyncError on a gap."""
        if self.last_update_id is None:
            self._buffer.append(event)
            return
        self._apply(event)

    def load_snapshot(self, body: dict[str, Any]) -> None:
        """Load a REST depth snapshot and replay buffered events after it."""
        snapshot_id = int(body["lastUpdateId"])
        self.bids = dict(_levels(body["bids"]))
        self.asks = dict(_levels(body["asks"]))
        self.last_update_id = snapshot_id
        self.synced = False
        buffered, self._buffer = self._buffer, []
        for event in buffered:
            self._apply(event)

    def _apply(self, event: DepthEvent) -> None:
        if self.last_update_id is None:
            raise OutOfSyncError(f"{self.symbol}: no snapshot loaded")
        if event.final_id <= self.last_update_id:
            return  # already contained in the snapshot or a duplicate
        if not self.synced:
            # First event after the snapshot must straddle it: U <= lastUpdateId + 1 <= u.
            if event.first_id > self.last_update_id + 1:
                raise OutOfSyncError(
                    f"{self.symbol}: first event U={event.first_id} is after snapshot "
                    f"{self.last_update_id}"
                )
        elif event.first_id != self.last_update_id + 1:
            raise OutOfSyncError(
                f"{self.symbol}: expected U={self.last_update_id + 1}, got U={event.first_id}"
            )
        for side, levels in ((self.bids, event.bids), (self.asks, event.asks)):
            for price, qty in levels:
                if qty == 0:
                    side.pop(price, None)
                else:
                    side[price] = qty
        self.last_update_id = event.final_id
        self.last_event_ts = event.event_ts
        self.synced = True

    def top(self, depth: int) -> BookSnapshot | None:
        """Top ``depth`` levels with the exchange event time, or None until synced."""
        if not self.synced or self.last_event_ts is None or self.last_update_id is None:
            return None
        bids = sorted(self.bids.items(), reverse=True)[:depth]
        asks = sorted(self.asks.items())[:depth]
        if bids and asks and bids[0][0] >= asks[0][0]:
            raise OutOfSyncError(f"{self.symbol}: crossed book {bids[0][0]} >= {asks[0][0]}")
        return BookSnapshot(
            symbol=self.symbol,
            exchange_ts=self.last_event_ts,
            last_update_id=self.last_update_id,
            bids=[[str(p), str(q)] for p, q in bids],
            asks=[[str(p), str(q)] for p, q in asks],
        )
