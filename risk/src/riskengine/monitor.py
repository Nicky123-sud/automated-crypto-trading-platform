"""Watching the practice bots (S6-16, #334): halt an account whose bot has gone silent, and raise
alerts that stay until the owner has seen them.

Every :data:`ROUND_SECONDS` the risk service looks at each account whose bot it has ever heard:

- ``bot_silent``: the bot's trading loop was not heard for :data:`WARN_AFTER`: a warning, which
  never halts. After :data:`SILENT_AFTER`, if the account runs an approved configuration or holds a
  coin, its account is **halted at L2** and the alert is critical. The halt is raised again in the
  next round if somebody clears it while the bot is still silent.
- ``balance_unknown``: no equity was recorded for 90 seconds, so every entry is refused.
- ``stop_missing``: a coin is held without a protective stop for :data:`SILENT_AFTER`.
- ``halted``: something other than a person halted the account or the platform.
- ``prices_stale``: the practice feed could not read a price for :data:`SILENT_AFTER`.
- ``exchange_rules_changed``: Binance publishes another price step, quantity step or minimum for a
  pair than ``config/practice_filters.toml`` holds. Entries for that pair are refused (TD-69).
- ``backup_failed``: the last backup failed, or the last good one is older than
  :data:`BACKUP_LATE`. Nothing is said before the first backup.
- ``disk_low`` and ``memory_low``: the machine that runs the containers is nearly full.
- ``email_failed``: the last email (S6-18) could not be sent; over when one is sent again.

After each round, what is due is **told**: written to the log and, if one is switched on, sent
through the outside channel (:mod:`riskengine.notify`). A critical alert is told again every
:data:`REPEAT_AFTER` until it is acknowledged or over. A message that could not be sent stays due.

**Silence is counted from the latest of three moments** (an L2 halt needs the owner's clear, so a
false one is costly): the bot's last sign of life; the start of this service, with
:data:`START_GRACE` for a bot not heard since; and the end of a gap in these rounds, such as a
laptop that slept. All times are the database's.

It can raise a halt and never clears one. A round that could not read or write for some account is
not recorded as finished, so the reader sees that nobody is watching.
"""

from __future__ import annotations

import asyncio
import contextlib
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from riskengine import configuration, exchange_rules, notify, practice
from riskengine.contracts import PracticeHeartbeat
from riskengine.halt import set_halt
from riskengine.snapshots import latest_equity
from tradecore.money import SymbolRules

__all__ = [
    "REPEAT_AFTER",
    "ROUND_SECONDS",
    "SILENT_AFTER",
    "START_GRACE",
    "WARN_AFTER",
    "Machine",
    "Monitor",
    "machine",
    "record_heartbeat",
]

ROUND_SECONDS: Final = 10
GAP: Final = timedelta(seconds=45)
WARN_AFTER: Final = timedelta(seconds=45)  # three missed reports; found within 60 s of a crash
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

# Operating settings, not risk limits.
REPEAT_AFTER: Final = timedelta(minutes=15)
RETRY_AFTER: Final = timedelta(minutes=1)
BACKUP_LATE: Final = timedelta(hours=36)  # as the backup tool's own report
GIB: Final = 1 << 30
DISK_LOW: Final = 5 * GIB
DISK_CRITICAL: Final = 1 * GIB
MEMORY_LOW: Final = Decimal("0.05")  # of the machine's memory still available
MEMINFO: Final = Path("/proc/meminfo")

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


@dataclass(frozen=True)
class Found:
    """One thing that was looked at: whether it is wrong now (``None``: too early to tell)."""

    kind: str
    true: bool | None
    detail: str | None = None
    critical: bool = False


@dataclass(frozen=True)
class Machine:
    """What is left on the machine that runs the containers; ``None`` where it cannot be read."""

    disk_free: int | None = None
    memory_free: Decimal | None = None


def machine(meminfo: Path = MEMINFO) -> Machine:
    disk, memory = None, None
    with contextlib.suppress(OSError):
        disk = shutil.disk_usage("/").free
    with contextlib.suppress(OSError, ValueError, KeyError, ArithmeticError):
        lines = meminfo.read_text(encoding="ascii").splitlines()
        sizes = {name: Decimal(rest.split()[0]) for name, rest in (x.split(":") for x in lines)}
        memory = sizes["MemAvailable"] / sizes["MemTotal"]
    return Machine(disk, memory)


@dataclass
class Monitor:
    engine: AsyncEngine
    filters: Mapping[str, SymbolRules]
    channel: notify.Channel | None = None
    look: Callable[[], Machine] = machine
    telling: asyncio.Task[None] | None = field(default=None, init=False)
    retry_at: datetime | None = field(default=None, init=False)
    memory_low_since: datetime | None = field(default=None, init=False)
    started: datetime | None = field(default=None, init=False)
    last_round: datetime | None = field(default=None, init=False)
    awake_since: datetime | None = field(default=None, init=False)  # when the last gap ended
    rules_differ: str | None = field(default=None, init=False)
    without_stop: dict[tuple[UUID, str], datetime] = field(default_factory=dict, init=False)

    async def run(self) -> None:
        """Rounds until cancelled. A failed one is logged and the next one tries again. A slow
        outside channel never delays a round."""
        try:
            while True:
                try:
                    await self.round()
                except Exception as exc:
                    log.error("monitor_round_failed", error_type=type(exc).__name__)
                if self.telling is None or self.telling.done():
                    self.telling = asyncio.create_task(self._tell())
                await asyncio.sleep(ROUND_SECONDS)
        finally:
            if self.telling is not None:
                self.telling.cancel()

    async def _tell(self) -> None:
        try:
            await self.tell()
        except Exception as exc:
            log.error("alerts_not_told", error_type=type(exc).__name__)

    async def tell(self) -> int:
        """Tell every alert that is due; the number told. One that could not be sent stays due and
        is tried again after :data:`RETRY_AFTER`."""
        async with self.engine.begin() as conn:
            now: datetime = (await conn.execute(text("SELECT clock_timestamp()"))).scalar_one()
            if self.retry_at is not None and timedelta(0) < self.retry_at - now <= RETRY_AFTER:
                return 0
            due = await conn.execute(text("SELECT * FROM alerts_due(:r)"), {"r": REPEAT_AFTER})
            rows = due.all()
        self.retry_at = None
        told = 0
        for row in rows:
            log.error("alert", kind=row.kind, severity=row.severity, notices=row.notices + 1)
            if self.channel is not None:
                words = notify.message(row.kind, row.severity, row.notices)
                if not await asyncio.to_thread(self.channel.send, words):
                    log.error("alert_not_sent", kind=row.kind)
                    self.retry_at = now + RETRY_AFTER
                    break  # the others would wait for the same broken channel
            async with self.engine.begin() as conn:
                await _account(conn, row.account_id)
                await conn.execute(
                    text("SELECT alert_notified(:a, :id)"),
                    {"a": row.account_id, "id": row.alert_id},
                )
            told += 1
        return told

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
        shared = await self._shared(now)
        complete = True
        for row in rows:
            if row.account_id is None:
                continue
            try:
                async with self.engine.begin() as conn:
                    await self._check(conn, row.account_id, row.heard_at, now, shared)
            except Exception as exc:
                complete = False
                log.error("monitor_account_failed", error_type=type(exc).__name__)
        if complete:
            async with self.engine.begin() as conn:
                await conn.execute(text("SELECT monitor_round_done()"))
        return complete

    async def _shared(self, now: datetime) -> list[Found]:
        """What is wrong for every account alike: the prices, the order rules, the backups, the
        machine."""
        ready = now > self._ready()
        async with self.engine.begin() as conn:
            marked = (
                await conn.execute(text("SELECT max(marked_at) FROM practice_marks"))
            ).scalar_one()
            published = await exchange_rules.read_rules(conn)
            backup = (await conn.execute(text("SELECT * FROM monitor_backup()"))).first()
            mailed = (await conn.execute(text("SELECT monitor_mail()"))).scalar_one()
        stale = marked is not None and now - marked > SILENT_AFTER
        late = backup is not None and (
            not backup.ok or backup.last_good_at is None or now - backup.last_good_at > BACKUP_LATE
        )
        left = self.look()
        disk = left.disk_free
        scarce = left.memory_free is not None and left.memory_free < MEMORY_LOW
        if not scarce:
            self.memory_low_since = None
        elif self.memory_low_since is None:
            self.memory_low_since = now
        low = self.memory_low_since is not None and now - self.memory_low_since > SILENT_AFTER
        return [
            Found("prices_stale", _unless(stale, ready)),
            self._rules(published),
            Found("backup_failed", late),
            Found(
                "disk_low",
                disk is not None and disk < DISK_LOW,
                critical=disk is not None and disk < DISK_CRITICAL,
            ),
            Found("memory_low", low),
            Found("email_failed", mailed is False),
        ]

    def _rules(self, published: Mapping[str, exchange_rules.Published]) -> Found:
        """The first difference names the alert; the log names them all, once."""
        known = [pair for pair in sorted(self.filters) if pair in published]
        found = [
            f"{pair.replace('/', '_').lower()}_{name}"
            for pair in known
            for name in exchange_rules.differences(self.filters[pair], published[pair])
        ]
        words = ",".join(found) or None
        if words != self.rules_differ:
            log.warning("exchange_rules", differ=words)
            self.rules_differ = words
        kind = "exchange_rules_changed"
        return Found(kind, bool(found) if known else None, found[0] if found else None)

    def deadline(self, heard: datetime, after: timedelta = SILENT_AFTER) -> datetime:
        """When a bot last heard at ``heard`` has been silent for ``after``."""
        if self.started is None or self.awake_since is None:
            raise RuntimeError("no round has begun")
        awake = self.awake_since + SILENT_AFTER
        if heard < self.started:
            return max(self.started + START_GRACE, awake)
        if self.awake_since == self.started:  # no gap yet: the start itself delays nothing here
            return heard + after
        return max(heard + after, awake)

    async def _check(
        self,
        conn: AsyncConnection,
        account: UUID,
        heard: datetime,
        now: datetime,
        shared: list[Found],
    ) -> None:
        await _account(conn, account)
        held = await self._held(conn, account)
        approved = await configuration.in_force(conn, account, now)
        active = bool(held or approved.configurations or approved.invalid)
        silent = now > self.deadline(heard)
        if silent and active:
            await set_halt(conn, account, "L2", HALT_REASON)
        halted = silent and active
        late = now > self.deadline(heard, WARN_AFTER)
        found = [
            Found(
                "bot_silent",
                True if late else _unless(now - heard > WARN_AFTER, ready=False),
                "halted" if halted else None,
                critical=halted,
            ),
            *shared,
        ]
        # The balance service and the bot's stops need time after a start before they are missed.
        ready = now > self._ready()
        equity = await latest_equity(conn, account, now)
        found.append(Found("balance_unknown", _unless(equity is None, ready), critical=bool(held)))
        bare = await self._without_stop(conn, account, held, now)
        found.append(Found("stop_missing", _unless(bool(bare), ready), _word(bare), critical=True))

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
        why = f"{scope}_{level}" if halts else None
        found.append(Found("halted", bool(halts), why, critical=True))
        for one in found:
            await self._say(conn, account, one)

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

    async def _say(self, conn: AsyncConnection, account: UUID, one: Found) -> None:
        """Raise the alert, end it, or leave it as it is (``None``: too early to tell)."""
        if one.true is None:
            return
        if not one.true:
            await conn.execute(
                text("SELECT alert_resolve(:a, :kind)"), {"a": account, "kind": one.kind}
            )
            return
        severity = "critical" if one.critical else "warning"
        await conn.execute(
            text("SELECT alert_raise(:a, :kind, :severity, :detail)"),
            {"a": account, "kind": one.kind, "severity": severity, "detail": one.detail},
        )


def _unless(wrong: bool, ready: bool) -> bool | None:
    """``wrong``, but not yet a reason for an alert while things may still be starting."""
    return None if wrong and not ready else wrong


def _word(pairs: list[str]) -> str | None:
    return pairs[0].replace("/", "_").lower() if pairs else None
