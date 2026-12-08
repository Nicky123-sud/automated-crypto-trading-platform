"""Public best bid/ask and last price for the approved pairs (S2-07, FR-05). No API key.

Streams come from ``wss://data-stream.binance.vision`` (market data only):

- ``<symbol>@bookTicker``: best bid ``b`` and ask ``a``. Binance spot sends **no event time** here
  (fields ``u, s, b, B, a, A``).
- ``<symbol>@miniTicker``: last price ``c`` and the event time ``E`` (milliseconds).

So a message's ``exchange_ts`` is the latest miniTicker ``E``. Prices stay the exact strings the
exchange sent: they are checked with ``Decimal`` (finite, above zero) and never become floats.
Unknown symbols and malformed frames are dropped and counted, never forwarded. This module holds
the pure logic; the network and Redis IO live in ``engine.marketfeed.__main__``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from engine.recorder.binance_public import WS_BASE_URL
from engine.recorder.session import APPROVED_PAIRS

__all__ = [
    "APPROVED_PAIRS",
    "SOURCE",
    "SYMBOLS",
    "PriceBook",
    "channel_for",
    "last_key_for",
    "stream_url",
]

SOURCE: Final = "public"
SYMBOLS: Final[dict[str, str]] = {pair.replace("/", ""): pair for pair in APPROVED_PAIRS}


def channel_for(pair: str) -> str:
    """Redis pub/sub channel for a pair: ``prices.BTCUSDT``."""
    return f"prices.{_key(pair)}"


def last_key_for(pair: str) -> str:
    """Redis key holding the latest message for a pair: ``prices:last:BTCUSDT``."""
    return f"prices:last:{_key(pair)}"


def _key(pair: str) -> str:
    if pair not in APPROVED_PAIRS:
        raise ValueError(f"pair {pair!r} is not approved (A13, A30)")
    return pair.replace("/", "")


def stream_url(base: str = WS_BASE_URL) -> str:
    if not base.startswith("wss://"):
        raise ValueError("only wss:// stream URLs are allowed")
    names = [f"{s.lower()}@{kind}" for s in SYMBOLS for kind in ("bookTicker", "miniTicker")]
    return f"{base.rstrip('/')}/stream?streams={'/'.join(names)}"


def _price(value: object) -> str:
    """The exchange's price string, checked: a finite Decimal above zero. Never a float."""
    if not isinstance(value, str):
        raise ValueError("price must be a string")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("price is not a decimal") from exc
    if not parsed.is_finite() or parsed <= 0:
        raise ValueError("price must be finite and above zero")
    return value


def _iso(ms: int) -> str:
    return (
        datetime.fromtimestamp(ms // 1000, tz=UTC)
        .replace(microsecond=(ms % 1000) * 1000)
        .isoformat()
    )


@dataclass
class _Quote:
    bid: str | None = None
    ask: str | None = None
    last: str | None = None
    event_ms: int | None = None


@dataclass
class PriceBook:
    """The latest bid, ask and last per symbol, built from the two public streams."""

    quotes: dict[str, _Quote] = field(default_factory=dict)
    dropped: int = 0

    def handle(self, raw: str | bytes, received_ms: int) -> dict[str, Any] | None:
        """Apply one combined-stream frame. Returns the message to publish, or None."""
        try:
            data = json.loads(raw)["data"]
            symbol = data["s"]
            pair = SYMBOLS[symbol]
            quote = self.quotes.setdefault(symbol, _Quote())
            if data.get("e") == "24hrMiniTicker":
                event_ms = data["E"]
                if not isinstance(event_ms, int) or isinstance(event_ms, bool) or event_ms <= 0:
                    raise ValueError("bad event time")
                quote.last, quote.event_ms = _price(data["c"]), event_ms
            elif "e" not in data and {"b", "a", "u"} <= data.keys():  # bookTicker: no event time
                quote.bid, quote.ask = _price(data["b"]), _price(data["a"])
            else:
                raise ValueError("not a bookTicker or miniTicker frame")
        except (ValueError, KeyError, TypeError, AttributeError):
            self.dropped += 1
            return None
        if quote.bid is None or quote.ask is None or quote.last is None or quote.event_ms is None:
            return None  # not complete yet: never publish a partial quote
        return {
            "symbol": pair,
            "bid": quote.bid,
            "ask": quote.ask,
            "last": quote.last,
            "exchange_ts": _iso(quote.event_ms),
            "received_ts": _iso(received_ms),
            "source": SOURCE,
        }
