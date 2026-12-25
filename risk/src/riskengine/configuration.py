"""The owner-approved strategy configurations in force (S4-23, #328; ADR-018; FR-11, FR-32).

:func:`in_force` reads them for one account at ``now``. "In force" has one definition, the
database's ``strategy_config_in_force`` (migration 0014): approvals are taken in the order they
take effect, a cancelled or superseded one never does, and a risk increase waits 24 hours. ``now``
is passed in, so the delay is tested with a frozen clock.

A configuration is used only if its content is still exactly what the owner approved: it must
parse, and its SHA-256 must be the stored ``config_hash`` the approval is bound to. Anything else
is counted as invalid and never used (fail closed); an older version never stands in for it.

- The bot gets its configuration from here (``POST /v1/strategy-configurations``): it has no
  database connection. With none in force it stays in cash.
- Every approval request is checked against it (:func:`applied`): the strategy and version it
  names must be the ones in force, and its pair one of theirs. The allocation can only tighten the
  exposure caps.

Parameter values are private (A32): they go to the bot in the signed answer and are never logged.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.checks import ExposureCaps, PreTrade
from riskengine.contracts import PAIRS, ApprovalRequest
from riskengine.equity import utc

__all__ = ["Configuration", "InForce", "applied", "config_hash", "in_force"]

<<<<<<< HEAD
TIMEFRAMES: Final = ("5m", "15m", "1h", "4h", "1d")
UNNAMED_TIMEFRAME: Final = "5m"
_QUERY: Final = text(
    "SELECT c.strategy, c.version, c.pairs, c.allocation, c.params, c.timeframe,"
    " c.config_hash"
=======
_QUERY: Final = text(
    "SELECT c.strategy, c.version, c.pairs, c.allocation, c.params, c.config_hash"
>>>>>>> origin/main
    " FROM strategy_configs c JOIN config_approvals a ON a.config_id = c.id"
    " WHERE c.account_id = :account"
    " AND c.id = strategy_config_in_force(:account, c.strategy, :now)"
    " ORDER BY c.strategy"
)


@dataclass(frozen=True)
class Configuration:
    strategy: str
    version: int
    pairs: tuple[str, ...]
    allocation: Decimal  # the largest share of equity the strategy may use
    params: Mapping[str, Decimal]
<<<<<<< HEAD
    timeframe: str | None = None  # None only for one proposed before TD-49

    @property
    def candle_size(self) -> str:
        """What the bot runs on; one that names no size is read as 5m (migration 0028)."""
        return self.timeframe or UNNAMED_TIMEFRAME
=======
>>>>>>> origin/main


@dataclass(frozen=True)
class InForce:
    """What an account may run now; ``invalid`` counts rows that are not what was approved."""

    configurations: tuple[Configuration, ...] = ()
    invalid: int = 0


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def config_hash(found: Configuration) -> str:
    """The canonical SHA-256, as ``tradeapi.strategies.classify.config_hash`` (a parity test keeps
    them equal)."""
    canonical = {
        "strategy": found.strategy,
        "pairs": sorted(found.pairs),
        "allocation": _plain(found.allocation),
        "params": {name: _plain(value) for name, value in sorted(found.params.items())},
    }
<<<<<<< HEAD
    if found.timeframe is not None:
        canonical["timeframe"] = found.timeframe
=======
>>>>>>> origin/main
    data = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def _parse(row: Any) -> Configuration | None:
    """The configuration, or ``None`` if the row is not a valid one or not the approved one."""
    params = dict(row.params)
    if not row.pairs or not set(row.pairs) <= set(PAIRS):
        return None
<<<<<<< HEAD
    if row.timeframe is not None and row.timeframe not in TIMEFRAMES:
        return None
=======
>>>>>>> origin/main
    if not all(isinstance(value, str) for value in params.values()):
        return None
    try:
        found = Configuration(
            strategy=row.strategy,
            version=row.version,
            pairs=tuple(sorted(row.pairs)),
            allocation=Decimal(row.allocation),
            params={name: Decimal(value) for name, value in params.items()},
<<<<<<< HEAD
            timeframe=row.timeframe,
=======
>>>>>>> origin/main
        )
    except InvalidOperation:
        return None
    if not Decimal(0) < found.allocation <= 1 or not all(
        value.is_finite() for value in found.params.values()
    ):
        return None
    return found if config_hash(found) == row.config_hash else None


async def in_force(conn: AsyncConnection, account_id: UUID, now: datetime) -> InForce:
    """The account's configurations in force at ``now`` (timezone-aware), one per strategy."""
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )
    rows: Sequence[Any] = (
        await conn.execute(_QUERY, {"account": account_id, "now": utc(now)})
    ).all()
    parsed = [_parse(row) for row in rows]
    return InForce(tuple(c for c in parsed if c is not None), parsed.count(None))


def applied(pre: PreTrade, request: ApprovalRequest, found: InForce) -> PreTrade:
    """``pre`` with what the approved configuration says about ``request``.

    The permission gate learns whether the request's strategy, version and pair are in force. The
    allocation only ever lowers the caps: 30% per pair and 60% in total stay the most."""
    match = next(
        (
            c
            for c in found.configurations
            if c.strategy == request.strategy
            and str(c.version) == request.config_version
            and request.symbol in c.pairs
        ),
        None,
    )
    pre = replace(pre, gate_inputs=replace(pre.gate_inputs, config_effective=match is not None))
    if match is None or pre.caps is None:
        return pre
    share = match.allocation
    return replace(
        pre, caps=ExposureCaps(min(pre.caps.per_pair, share), min(pre.caps.total, share))
    )
