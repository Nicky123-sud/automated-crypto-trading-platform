"""The daily loss rule, one formula for the risk engine and the backtest (S4-05, TD-71; A5, A44).

``loss = (equity at the start of the UTC day - equity now) / equity at the start of the day``. At
or above the limit no new position is opened until the next 00:00 UTC. The risk service decides
with this code and the backtest repeats it with this code, so neither can drift from the other.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from decimal import Decimal

__all__ = ["daily_loss", "limit_reached", "midnight", "trading_day"]


def trading_day(moment: datetime) -> date:
    """The UTC day ``moment`` belongs to; 00:00:00 starts a new one (A44)."""
    if moment.tzinfo is None:
        raise ValueError("a moment needs a time zone (A44)")
    return moment.astimezone(UTC).date()


def midnight(day: date) -> datetime:
    """00:00:00 UTC of ``day``."""
    return datetime.combine(day, time(0, 0), tzinfo=UTC)


def daily_loss(start_equity: Decimal, equity: Decimal) -> Decimal:
    """The fraction of the start-of-day equity lost since; negative after a gain."""
    if start_equity <= 0:
        raise ValueError("the start-of-day equity must be positive")
    return (start_equity - equity) / start_equity


def limit_reached(loss: Decimal, limit: Decimal) -> bool:
    """Exactly the limit counts as reached."""
    return loss >= limit
