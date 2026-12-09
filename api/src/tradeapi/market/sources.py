"""The source label of a price, at the API edge (TD-13, A40).

The relay (``engine/marketfeed``) writes ``source: "public"`` for real Binance public market data;
fixtures and later feeds write ``testnet`` or ``simulated``. Every value shown on the dashboard
carries exactly one of ``live``, ``testnet``, ``simulated`` or ``unavailable`` (A40). This one
table, used by ``GET /api/v1/prices`` and ``WS /api/v1/ws/prices`` alike, turns the stored word into
the label: the label of a price is the label of the message it came from, and nothing invents one.
Anything not in the table, or no value at all, is ``unavailable`` (fail closed), never ``live``.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal

__all__ = ["SOURCE_LABELS", "UNKNOWN_SOURCE_REASON", "Source", "source_label"]

Source = Literal["live", "testnet", "simulated", "unavailable"]

SOURCE_LABELS: Final[Mapping[str, Source]] = MappingProxyType(
    {
        "public": "live",  # the relay: real Binance public market data
        "live": "live",
        "testnet": "testnet",
        "simulated": "simulated",
    }
)
UNKNOWN_SOURCE_REASON: Final = "price source not recognised"


def source_label(raw: object) -> Source:
    """The label for a stored ``source`` value; ``unavailable`` for anything unknown or missing."""
    if not isinstance(raw, str):
        return "unavailable"
    return SOURCE_LABELS.get(raw, "unavailable")
