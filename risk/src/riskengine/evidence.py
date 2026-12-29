"""Whether the strategy that asks passed its test, and what the test earned (S4-28, #426; ADR-019).

The permission gate's ``g2_passed`` and ``expected_edge``. A test counts for one configuration and
one pair, and only if all of this holds at the moment of the decision:

- the account's owner named its record in the approval of the configuration in force;
- the record still stands: no later test of the same strategy, candle size, pair and code failed;
- the code deployed **now** is the code that was tested. This service hashes it itself, from the
  same read-only folders the bot runs (:class:`Deployed`), once for every request.

**False** (``strategy_no_g2_pass``) when any of these is known not to hold. **Unknown** (``None``,
which refuses too) when this service cannot read the code, and when the bot does not name the hash
of what it loaded or names another one: it still runs files that were replaced since it started.
The bot's word can only refuse. What it says never makes a test count.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from riskengine.checks import PreTrade
from riskengine.configuration import Configuration
from riskengine.contracts import ApprovalRequest
from tradecore.strategycode import StrategyCodeError, strategy_code_hash

__all__ = ["CODE_ENV", "IMAGE_ENV", "Deployed", "deployed_from_env", "measured"]

CODE_ENV: Final = "TRADEPLAT_STRATEGY_CODE"
IMAGE_ENV: Final = "TRADEPLAT_BOT_IMAGE"

log = structlog.get_logger("riskengine")

_BOUND: Final = text(
    "SELECT g.code_sha256, g.expected_edge, g2_record_stands(g.id) AS stands"
    " FROM strategy_configs c"
    " JOIN config_g2_records b ON b.config_id = c.id AND b.account_id = c.account_id"
    " JOIN g2_records g ON g.id = b.record_id AND g.pair = b.pair AND g.strategy = c.strategy"
    " WHERE c.account_id = :a AND c.strategy = :strategy AND c.version = :version"
    " AND b.pair = :pair"
)


@dataclass(frozen=True)
class Deployed:
    """The files the bot runs, as this service sees them, and the bot's pinned image."""

    strategies: Path  # one ``<strategy>.py`` each
    folders: tuple[Path, ...]  # engine/strategy, then tradecore: the order of the research command
    image: str

    def code_hash(self, strategy: str) -> str | None:
        """The hash of the code that decides ``strategy``'s trades, or ``None`` if unreadable."""
        started = time.perf_counter_ns()
        try:
            found = strategy_code_hash(self.strategies / f"{strategy}.py", self.folders, self.image)
        except (StrategyCodeError, OSError) as error:
            log.error("strategy_code_unreadable", error_type=type(error).__name__)
            return None
        log.info("strategy_code_hashed", took_ms=(time.perf_counter_ns() - started) // 1_000_000)
        return found

    def for_one_request(self) -> Deployed:
        """The same, reading the files once. A request is decided a second time under the account's
        lock, and the folders of a Windows computer are slow to read inside a container."""
        return _Once(self.strategies, self.folders, self.image)


@dataclass(frozen=True)
class _Once(Deployed):
    _found: dict[str, str | None] = field(default_factory=dict, compare=False)

    def code_hash(self, strategy: str) -> str | None:
        if strategy not in self._found:
            self._found[strategy] = super().code_hash(strategy)
        return self._found[strategy]


def deployed_from_env(env: Mapping[str, str]) -> Deployed | None:
    """The folders under ``TRADEPLAT_STRATEGY_CODE``, or ``None`` (no test counts) if not set."""
    root, image = env.get(CODE_ENV, ""), env.get(IMAGE_ENV, "")
    if not (root and image):
        return None
    code = Path(root)
    return Deployed(code / "strategies", (code / "strategy", code / "tradecore"), image)


async def measured(
    conn: AsyncConnection,
    pre: PreTrade,
    request: ApprovalRequest,
    approved: Configuration | None,
    deployed: Deployed | None,
) -> PreTrade:
    """``pre`` with what the test of ``approved`` says for the request's pair. ``conn`` is already
    scoped to the account. Without a configuration in force both stay unknown."""
    if approved is None:
        return pre
    found = (
        await conn.execute(
            _BOUND,
            {
                "a": request.account_id,
                "strategy": approved.strategy,
                "version": approved.version,
                "pair": request.symbol,
            },
        )
    ).one_or_none()
    if found is None or not found.stands:
        return replace(pre, gate_inputs=replace(pre.gate_inputs, g2_passed=False))
    running = (
        None if deployed is None else await asyncio.to_thread(deployed.code_hash, approved.strategy)
    )
    if running is None:
        return pre
    if running != found.code_sha256:
        return replace(pre, gate_inputs=replace(pre.gate_inputs, g2_passed=False))
    if request.code_sha256 != running:
        log.warning("bot_runs_other_code", named=request.code_sha256 is not None)
        return pre
    return replace(
        pre,
        gate_inputs=replace(pre.gate_inputs, g2_passed=True, expected_edge=found.expected_edge),
    )
