"""Order intents read from a Freqtrade backtest export (S3-02).

Freqtrade's own fills are optimistic (a limit fills at the touched price, at once). The realism
layer keeps only what the strategy *intended*: when it wanted in, at what price and type, its
stop, and when and why it wanted out. ``backtest.fills.simulate`` then decides what would really
have filled.

The export is read with ``parse_float=Decimal``: every number becomes a Decimal from the text, never
a float (NEW-6). A field that is missing or of an unexpected shape raises ``IntentFormatError``
naming it; nothing partial is returned. Short trades are refused (spot only).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Final, Literal

from tradecore.money import MoneyError, to_decimal

__all__ = [
    "REQUIRED_FIELDS",
    "STOP_REASONS",
    "ExitType",
    "Intent",
    "IntentFormatError",
    "OrderType",
    "from_freqtrade",
]

OrderType = Literal["limit", "market"]
ExitType = Literal["stop", "limit", "market"]

# Exit reasons Freqtrade gives when the stop closed the trade.
STOP_REASONS: Final = frozenset(
    {"stop_loss", "stoploss_on_exchange", "trailing_stop_loss", "liquidation"}
)
REQUIRED_FIELDS: Final = (
    "pair",
    "open_date",
    "close_date",
    "open_rate",
    "close_rate",
    "amount",
    "exit_reason",
    "stop_loss_abs",
    "is_short",
)


class IntentFormatError(ValueError):
    """The export does not have the shape this parser was verified against."""


@dataclass(frozen=True, slots=True)
class Intent:
    id: int
    pair: str
    entry_time: datetime  # the candle Freqtrade entered on (its signal candle's successor)
    entry_type: OrderType
    entry_price: Decimal  # the requested price
    quantity: Decimal  # the requested quantity, before step rounding
    stop: Decimal | None
    exit_time: datetime  # the candle on which Freqtrade decided to exit
    exit_type: ExitType
    exit_price: Decimal  # the requested exit price (target or signal exit)
    exit_reason: str


def _field(trade: dict[str, Any], name: str, index: int) -> Any:
    if name not in trade:
        raise IntentFormatError(f"trade {index}: missing field {name!r}")
    return trade[name]


def _decimal(trade: dict[str, Any], name: str, index: int) -> Decimal:
    value = _field(trade, name, index)
    if isinstance(value, bool) or not isinstance(value, Decimal | int | str):
        raise IntentFormatError(f"trade {index}: field {name!r} is not a number")
    try:
        result = to_decimal(value, name=name)
    except MoneyError as exc:
        raise IntentFormatError(f"trade {index}: field {name!r}: {exc}") from None
    if result <= 0:
        raise IntentFormatError(f"trade {index}: field {name!r} must be above zero")
    return result


def _time(trade: dict[str, Any], name: str, index: int) -> datetime:
    value = _field(trade, name, index)
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        raise IntentFormatError(f"trade {index}: field {name!r} is not a timestamp") from None
    if parsed.tzinfo is None:
        raise IntentFormatError(f"trade {index}: field {name!r} has no time zone")
    return parsed


def _trades(data: Any, strategy: str | None) -> list[Any]:
    try:
        strategies = data["strategy"]
        if strategy is None:
            if len(strategies) != 1:
                raise IntentFormatError("the export holds several strategies; name one")
            (strategy,) = strategies
        trades = strategies[strategy]["trades"]
    except (KeyError, TypeError) as exc:
        raise IntentFormatError(f"missing field {exc}: expected strategy.<name>.trades") from None
    if not isinstance(trades, list):
        raise IntentFormatError("field 'trades' is not a list")
    return trades


def from_freqtrade(
    raw: str | bytes,
    *,
    strategy: str | None = None,
    entry_type: OrderType = "limit",
    exit_type: Literal["limit", "market"] = "limit",
) -> list[Intent]:
    """Intents from a Freqtrade backtest result (JSON text). ``entry_type`` and ``exit_type``
    are the strategy's configured order types (the strategy base uses limit for both); a stop
    exit is always a stop."""
    try:
        data = json.loads(raw, parse_float=Decimal)
    except ValueError:
        raise IntentFormatError("the export is not JSON") from None
    intents: list[Intent] = []
    for index, trade in enumerate(_trades(data, strategy)):
        if not isinstance(trade, dict):
            raise IntentFormatError(f"trade {index}: not an object")
        if _field(trade, "is_short", index) is not False:
            raise IntentFormatError(f"trade {index}: field 'is_short': short trades are refused")
        reason = _field(trade, "exit_reason", index)
        if not isinstance(reason, str) or not reason:
            raise IntentFormatError(f"trade {index}: field 'exit_reason' is not a string")
        pair = _field(trade, "pair", index)
        if not isinstance(pair, str) or "/" not in pair:
            raise IntentFormatError(f"trade {index}: field 'pair' is not a pair")
        stop_raw = _field(trade, "stop_loss_abs", index)
        intents.append(
            Intent(
                id=index,
                pair=pair,
                entry_time=_time(trade, "open_date", index),
                entry_type=entry_type,
                entry_price=_decimal(trade, "open_rate", index),
                quantity=_decimal(trade, "amount", index),
                stop=None if stop_raw is None else _decimal(trade, "stop_loss_abs", index),
                exit_time=_time(trade, "close_date", index),
                exit_type="stop" if reason in STOP_REASONS else exit_type,
                exit_price=_decimal(trade, "close_rate", index),
                exit_reason=reason,
            )
        )
    return intents
