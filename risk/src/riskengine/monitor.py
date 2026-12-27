"""Watching the practice bots (S6-16, #334): halt an account whose bot has gone silent, and raise
alerts that stay until the owner has seen them.

Every :data:`ROUND_SECONDS` the risk service looks at each account whose bot it has ever heard:

- ``bot_silent``: the bot's trading loop was not heard for :data:`SILENT_AFTER`. If the account runs
  an approved configuration or holds a coin, its account is **halted at L2** and the alert is
  critical; a bot in cash with nothing open is a warning only. The halt is raised again in the next
  round if somebody clears it while the bot is still silent.
- ``balance_unknown``: no equity was recorded for 90 seconds, so every entry is refused.
- ``stop_missing``: a coin is held without a protective stop for :data:`SILENT_AFTER`.
- ``halted``: something other than a person halted the account or the platform.

**Silence is counted from the latest of three moments** (an L2 halt needs the owner's clear, so a
false one is costly): the bot's last sign of life; the start of this service, with
:data:`START_GRACE` for a bot not heard since; and the end of a gap in these rounds, such as a
laptop that slept. All times are the database's.

It can raise a halt and never clears one. A round that could not read or write for some account is
not recorded as finished, so the reader sees that nobody is watching.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from riskengine import configuration, practice
from riskengine.contracts import PracticeHeartbeat
from riskengine.halt import set_halt
from riskengine.snapshots import latest_equity
from tradecore.money import SymbolRules

__all__ = ["ROUND_SECONDS", "SILENT_AFTER", "START_GRACE", "Monitor", "record_heartbeat"]

ROUND_SECONDS: Final = 15
GAP: Final = timedelta(seconds=3 * ROUND_SECONDS)
SILENT_AFTER: Final = timedelta(minutes=2)
START_GRACE: Final = timedelta(minutes=5)  # a cold start builds and starts the bot last
BY_A_PERSON: Final = (
    "account owner",
    "platform owner",
    "account created",
    "migration 0001",
    "restore",
)
HALT_REASON: Final = "bot_silent"

log = structlog.get_logger("riskengine.monitor")


async def record_heartbeat(conn: AsyncConnection, report: PracticeHeartbeat) -> str:
    """The bot's trading loop of this practice account is running now."""
    await _account(conn, report.account_id)
    await conn.execute(text("SELECT bot_heartbeat_record(:a)"), {"a": report.account_id})
    return "recorded"


async def _account(conn: AsyncConnection, account_id: UUID) -> None:
    await conn.execute(
        text(
            "SELECT set_config('app.account_id', :a, true),"
            " set_config('app.scope', 'platform', true)"
        ),
        {"a": str(account_id)},
    )


@dataclass
class Monitor:
    engine: AsyncEngine
    filters: Mapping[str, SymbolRules]
    started: datetime | None = field(default=None, init=False)
    last_round: datetime | None = field(default=None, init=False)
    awake_since: datetime | None = field(default=None, init=False)  # when the last gap ended
    without_stop: dict[tuple[UUID, str], datetime] = field(default_factory=dict, init=False)

    async def run(self) -> None:
        """Rounds until cancelled. A failed one is logged and the next one tries again."""
        while True:
            try:
                await self.round()
            except Exception as exc:
                log.error("monitor_round_failed", error_type=type(exc).__name__)
            await asyncio.sleep(ROUND_SECONDS)

    async def round(self) -> bool:
        """Check every watched account once; False if one of them could not be checked."""
        async with self.engine.begin() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT clock_timestamp() AS now, m.account_id, m.heard_at"
                        " FROM (SELECT 1) one LEFT JOIN monitor_accounts() m ON true"
                    )
                )
            ).all()
        now: datetime = rows[0].now
        if self.started is None:
            self.started = now
        if self.last_round is None or not timedelta(0) <= now - self.last_round <= GAP:
            self.awake_since = now
        self.last_round = now
        complete = True
        for row in rows:
            if row.account_id is None:
                continue
            try:
                async with self.engine.begin() as conn:
                    await self._check(conn, row.account_id, row.heard_at, now)
            except Exception as exc:
                complete = False
                log.error("monitor_account_failed", error_type=type(exc).__name__)
        if complete:
            async with self.engine.begin() as conn:
                await conn.execute(text("SELECT monitor_round_done()"))
        return complete

    def deadline(self, heard: datetime) -> datetime:
        """When a bot last heard at ``heard`` counts as silent."""
        if self.started is None or self.awake_since is None:
            raise RuntimeError("no round has begun")
        awake = self.awake_since + SILENT_AFTER
        if heard < self.started:
            return max(self.started + START_GRACE, awake)
        return max(heard + SILENT_AFTER, awake)

    async def _check(
        self, conn: AsyncConnection, account: UUID, heard: datetime, now: datetime
    ) -> None:
        await _account(conn, account)
        held = await self._held(conn, account)
        approved = await configuration.in_force(conn, account, now)
        active = bool(held or approved.configurations or approved.invalid)
        silent = now > self.deadline(heard)
        if silent and active:
            await set_halt(conn, account, "L2", HALT_REASON)
        found: list[tuple[str, bool | None, str | None, bool]] = [
            (
                "bot_silent",
                True if silent else _unless(now - heard > SILENT_AFTER, ready=False),
                "halted" if active else None,
                active,
            )
        ]
        # The balance service and the bot's stops need time after a start before they are missed.
        ready = now > self._ready()
        equity = await latest_equity(conn, account, now)
        found.append(("balance_unknown", _unless(equity is None, ready), None, bool(held)))
        bare = await self._without_stop(conn, account, held, now)
        found.append(("stop_missing", _unless(bool(bare), ready), _word(bare), True))

        await _account(conn, account)
        halts = (
            await conn.execute(
                text(
                    "SELECT account_id IS NULL AS platform, level FROM halt_state"
                    " WHERE halted AND NOT set_by = ANY (:people)"
                    " AND (account_id = :a OR account_id IS NULL) ORDER BY 1"
                ),
                {"a": account, "people": list(BY_A_PERSON)},
            )
        ).all()
        scope = "platform" if halts and halts[0].platform else "account"
        level = str(halts[0].level).lower() if halts else ""
        found.append(("halted", bool(halts), f"{scope}_{level}" if halts else None, True))
        for kind, true, detail, critical in found:
            await self._say(conn, account, kind, true, detail, critical=critical)

    def _ready(self) -> datetime:
        """Until then the balance service may still be starting."""
        if self.started is None or self.awake_since is None:
            raise RuntimeError("no round has begun")
        return max(self.started + START_GRACE, self.awake_since + SILENT_AFTER)

    async def _held(self, conn: AsyncConnection, account: UUID) -> tuple[str, ...]:
        """The pairs whose coin the books hold, dust below the smallest order step left out."""
        found = []
        for balance in await practice.read_balances(conn, account):
            pair = f"{balance.asset}/USDT"
            rules = self.filters.get(pair)
            least = rules.step_size if rules else Decimal(0)
            if balance.asset != "USDT" and balance.total > 0 and balance.total >= least:
                found.append(pair)
        return tuple(found)

    async def _without_stop(
        self, conn: AsyncConnection, account: UUID, held: tuple[str, ...], now: datetime
    ) -> list[str]:
        rows = await conn.execute(
            text(
                "SELECT DISTINCT symbol FROM practice_orders WHERE account_id = :a"
                " AND order_type = 'stop' AND state = 'submitted'"
            ),
            {"a": account},
        )
        covered = set(rows.scalars())
        for key in [k for k in self.without_stop if k[0] == account]:
            if key[1] not in held or key[1] in covered:
                del self.without_stop[key]
        for pair in held:
            if pair not in covered:
                self.without_stop.setdefault((account, pair), now)
        return [
            pair
            for pair in held
            if (since := self.without_stop.get((account, pair))) and now - since > SILENT_AFTER
        ]

    async def _say(  # noqa: PLR0913 - one alert: what, whether, and how bad
        self,
        conn: AsyncConnection,
        account: UUID,
        kind: str,
        true: bool | None,
        detail: str | None,
        *,
        critical: bool,
    ) -> None:
        """Raise the alert, end it, or leave it as it is (``None``: too early to tell)."""
        if true is None:
            return
        if not true:
            await conn.execute(
                text("SELECT alert_resolve(:a, :kind)"), {"a": account, "kind": kind}
            )
            return
        severity = "critical" if critical else "warning"
        result = await conn.execute(
            text("SELECT alert_raise(:a, :kind, :severity, :detail)"),
            {"a": account, "kind": kind, "severity": severity, "detail": detail},
        )
        if result.scalar_one() == "opened":
            log.error("alert_opened", kind=kind, severity=severity, detail=detail)


def _unless(wrong: bool, ready: bool) -> bool | None:
    """``wrong``, but not yet a reason for an alert while things may still be starting."""
    return None if wrong and not ready else wrong


def _word(pairs: list[str]) -> str | None:
    return pairs[0].replace("/", "_").lower() if pairs else None
