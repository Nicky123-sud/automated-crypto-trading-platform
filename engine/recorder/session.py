"""Routes combined-stream messages to local books and pending trades (S1-09). No IO here."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from engine.recorder.binance_public import (
    BookSnapshot,
    LocalBook,
    OutOfSyncError,
    Trade,
    parse_agg_trade,
    parse_depth_event,
)

__all__ = ["APPROVED_PAIRS", "RecorderSession", "pair_for"]

APPROVED_PAIRS = ("BTC/USDT", "ETH/USDT", "BNB/USDT")  # A13, A30 (ADR-013)
_PAIR_BY_SYMBOL = {p.replace("/", ""): p for p in APPROVED_PAIRS}
log = logging.getLogger("recorder")


def pair_for(symbol: str) -> str:
    try:
        return _PAIR_BY_SYMBOL[symbol]
    except KeyError:
        raise ValueError(f"{symbol} is not an approved pair") from None


@dataclass
class RecorderSession:
    """State for one WebSocket connection. ``handle`` returns symbols that need a new snapshot."""

    books: dict[str, LocalBook] = field(
        default_factory=lambda: {s: LocalBook(s) for s in _PAIR_BY_SYMBOL}
    )
    pending_trades: list[Trade] = field(default_factory=list)
    resyncs: int = 0
    ignored: int = 0

    def handle(self, raw: str | bytes) -> list[str]:
        message = json.loads(raw)
        data = message.get("data", message) if isinstance(message, dict) else None
        if not isinstance(data, dict):
            self.ignored += 1
            return []
        kind = data.get("e")
        if kind == "aggTrade":
            trade = parse_agg_trade(data)
            pair_for(trade.symbol)
            self.pending_trades.append(trade)
            return []
        if kind == "depthUpdate":
            event = parse_depth_event(data)
            pair_for(event.symbol)
            book = self.books[event.symbol]
            try:
                book.on_event(event)
            except OutOfSyncError as exc:
                return [self.resync(book, exc)]
            return []
        self.ignored += 1
        return []

    def load_snapshot(self, symbol: str, body: dict[str, object]) -> list[str]:
        book = self.books[symbol]
        try:
            book.load_snapshot(body)
        except OutOfSyncError as exc:
            return [self.resync(book, exc)]
        return []

    def resync(self, book: LocalBook, reason: OutOfSyncError) -> str:
        self.resyncs += 1
        log.warning("resync %d for %s: %s", self.resyncs, book.symbol, reason)
        book.reset()
        return book.symbol

    def take_snapshots(self, depth: int) -> tuple[list[BookSnapshot], list[str]]:
        """Current top-of-book per synced symbol, plus symbols that had to be resynced."""
        snapshots: list[BookSnapshot] = []
        resync: list[str] = []
        for book in self.books.values():
            try:
                top = book.top(depth)
            except OutOfSyncError as exc:
                resync.append(self.resync(book, exc))
                continue
            if top is not None:
                snapshots.append(top)
        return snapshots, resync

    def take_trades(self) -> list[Trade]:
        trades, self.pending_trades = self.pending_trades, []
        return trades
