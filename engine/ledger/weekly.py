"""The weekly ledger job for one account (S4-13 Part A, #71; ADR-002, ADR-011, FR-26, FR-27).

:func:`run_weekly`:

1. runs a normal reconciliation (S4-12) with :class:`LedgerCheck` inside it, under the same
   account lock and on the same fresh balances. The check posts what the recorded fills and the
   accepted roundings imply, then compares the ledger-implied balances with the exchange's. A
   difference beyond the ADR-011 tolerance is ``ledger_difference``, unexplained, so the
   reconciler confirms it with a second read and raises **L2 for this account** as for any other;
2. computes the sweep instruction, only if the balances were compared and agreed on the last pass
   and the run holds no unconfirmed difference (G-1). With no ratio (O1) it writes a
   ``risk_events`` warning, "O1 undecided", and instructs nothing.

It moves no money, and nothing here could: the only exchange calls are reads, and no key with
transfer permission exists (A8). Nothing runs it on a schedule yet: S4-12 Part B wires it with the
reconciler's schedule.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Final, Literal, Protocol

from sqlalchemy import Connection

from engine.execution.client import TestnetClient
from engine.ledger import store
from engine.ledger.accounting import QUOTE, LedgerBlockedError, Rate, Replay, no_rate, replay
from engine.ledger.sweep import RatioError, instruction_amount, split_ratio
from engine.reconcile import runner
from engine.reconcile.classify import (
    ASSETS,
    BASE_OF,
    IN_FLIGHT_KINDS,
    Difference,
    ExchangeView,
    OurView,
    Result,
    tolerance,
)

__all__ = ["O1_UNDECIDED", "LedgerCheck", "Weekly", "expected_balances", "run_weekly", "week_of"]

O1_UNDECIDED: Final = "O1 undecided"
RATIO_REFUSED: Final = "profit_split_ratio outside (0, 1]"
# Outcomes that need no warning: an instruction was made, already exists, or nothing was earned.
QUIET: Final = frozenset({"instructed", "already_instructed", "nothing_to_sweep"})
Status = Literal["not_run", "in_flight", "no_opening", "blocked", "ledger_differs", "agreed"]


class Exchange(runner.Exchange, Protocol):
    def free_balance(self, asset: str) -> Decimal: ...


@dataclass(frozen=True)
class Weekly:
    run: runner.Run
    amount: Decimal | None  # the instruction, or None
    reason: str  # "instructed", or why there is none
    entry_id: int | None = None


def _counts(entry: store.Entry, opening: store.Opening) -> bool:
    """Whether the row's effect is after the opening balances (a fill's row: by its fill id)."""
    fill = entry.details.get("fill_id")
    return not isinstance(fill, int) or fill > opening.fills_through


def expected_balances(
    opening: store.Opening, entries: list[store.Entry], then: Replay, now: Replay
) -> dict[str, Decimal]:
    """What the ledger says the account holds: the opening balances, plus every row since.

    USDT: the realised P&L gives back the cost of what was sold, and the cost of what is still
    held is money spent; so the change is the P&L less the change in open cost. Fees are already
    inside both (``included_in_pnl``), except that a third-asset fee left as that asset, not as
    USDT, so its USDT value is added back and the asset itself is taken off."""
    out = {asset: Decimal(opening.balances.get(asset, Decimal(0))) for asset in ASSETS}
    out[QUOTE] -= now.open_cost - then.open_cost
    for asset in BASE_OF:
        out[asset] += now.quantity(asset) - then.quantity(asset)
    for entry in entries:
        if entry.kind == "sweep_instruction" or not _counts(entry, opening):
            continue
        if entry.kind != "fee":
            out[entry.currency] = out.get(entry.currency, Decimal(0)) + entry.amount
        elif entry.currency not in (QUOTE, str(entry.details["pair"]).split("/")[0]):
            out[entry.currency] = out.get(entry.currency, Decimal(0)) + entry.amount
            out[QUOTE] += Decimal(str(entry.details["usdt_value"]))
    return out


class LedgerCheck:
    """Posts and compares inside a reconciliation pass (:data:`runner.Check`)."""

    def __init__(self, account: str, source: runner.Source, rate: Rate = no_rate) -> None:
        self._account = account
        self._source = source
        self._rate = rate
        self.status: Status = "not_run"
        self.blocked: str | None = None

    def __call__(
        self, conn: Connection, ours: OurView, seen: ExchangeView, result: Result
    ) -> tuple[Difference, ...]:
        if any(
            d.kind in IN_FLIGHT_KINDS or d.kind == "unrecorded_fill" for d in result.differences
        ):
            self.status = "in_flight"  # not comparable now; the next run is
            return ()
        opening = store.opening(conn, self._account)
        try:
            now = replay(store.fills(conn, self._account, ours.fills_through), rate=self._rate)
            self._post(conn, now, opening)
        except LedgerBlockedError as error:
            self.status, self.blocked = "blocked", error.reason
            return ()
        if opening is None:
            self.status = "no_opening"  # this run confirms the opening balances
            return ()
        then = replay(store.fills(conn, self._account, opening.fills_through), rate=self._rate)
        expected = expected_balances(opening, store.entries(conn, self._account), then, now)
        out: list[Difference] = []
        for asset in ASSETS:
            difference = seen.balances.get(asset, Decimal(0)) - expected[asset]
            if abs(difference) > tolerance(asset, seen.step_sizes):
                detail = {"difference": format(difference, "f")}
                out.append(Difference("ledger_difference", False, asset, detail))
        self.status, self.blocked = ("ledger_differs" if out else "agreed"), None
        return tuple(out)

    def _post(self, conn: Connection, now: Replay, opening: store.Opening | None) -> None:
        posted = {(e.entry_type, e.reference): e for e in store.entries(conn, self._account)}
        label = {"source": self._source}
        for p in now.postings:
            before = posted.get((p.entry_type, p.reference))
            if before is None:
                store.insert(
                    conn,
                    self._account,
                    p.entry_type,
                    p.amount,
                    p.currency,
                    p.reference,
                    {**p.details, **label},
                )
            elif (before.amount, before.currency) != (p.amount, p.currency):
                raise _ChangedPostingError(before.id)
        if opening is None:
            return
        for run_id, asset, difference in store.roundings(conn, self._account, opening.run_id):
            store.insert(
                conn,
                self._account,
                "reconciliation_adjustment",
                difference,
                asset,
                f"run:{run_id}:{asset}",
                {"run_id": run_id, **label},
            )


class _ChangedPostingError(LedgerBlockedError):
    """A posted row no longer equals what its fill gives: history or a rule changed."""

    reason = "posting_changed"


def week_of(at: datetime) -> str:
    """The ISO week in UTC (A44), for example ``2026-W52``: one instruction per account and week."""
    year, week, _ = at.astimezone(UTC).isocalendar()
    return f"{year}-W{week:02d}"


def _swept_through(entries: list[store.Entry]) -> int:
    """The last ledger row counted by the last **confirmed** instruction; 0 before the first."""
    confirmed = {e.details.get("instruction_id") for e in entries if e.kind == "sweep_confirmed"}
    through = 0
    for e in entries:
        value = e.details.get("through_id")
        if e.kind == "sweep_instruction" and e.id in confirmed and isinstance(value, int):
            through = max(through, value)
    return through


def _profit(entries: list[store.Entry], after: int) -> Decimal:
    """Realised profit since the last sweep, losses included: P&L and USDT adjustments."""
    kinds = ("realised_pnl", "reconciliation_adjustment")
    return sum(
        (e.amount for e in entries if e.id > after and e.kind in kinds and e.currency == QUOTE),
        Decimal(0),
    )


def run_weekly(  # noqa: PLR0913 - the session, the account, the exchange and the run's context
    conn: Connection,
    account: str,
    exchange: Exchange,
    *,
    source: runner.Source,
    clock: Callable[[], datetime],
    ratio: Callable[[], Decimal | None] = split_ratio,
    rate: Rate = no_rate,
    follow_client: TestnetClient | None = None,
    commit: Callable[[], None] | None = None,
    wait: Callable[[], None] | None = None,
) -> Weekly:
    """Post, reconcile with the ledger check, then instruct at most one sweep for this week."""
    commit = commit or conn.commit
    check = LedgerCheck(account, source, rate)
    run = runner.run(
        conn,
        account,
        exchange,
        trigger="timer",
        source=source,
        clock=clock,
        follow_client=follow_client,
        commit=commit,
        check=check,
        **({} if wait is None else {"wait": wait}),
    )

    if run.outcome in ("stale", "unexplained"):  # recorded by the reconciler itself
        return Weekly(run, None, f"reconciliation_{run.outcome}")
    if run.unconfirmed:  # G-1: recorded as explained, but nobody knows yet: the next run does
        return Weekly(run, None, "reconciliation_unconfirmed")
    if check.status != "agreed":
        if check.blocked is not None:
            store.event(conn, account, "ledger_blocked", {"reason": check.blocked})
            commit()
        return Weekly(run, None, check.blocked or check.status)
    amount, reason, entry = _instruct(conn, account, exchange, source, week_of(clock()), ratio)
    if reason not in QUIET:
        details = {"reason": reason, "source": source}
        store.event(conn, account, "sweep_not_instructed", details)
    commit()
    return Weekly(run, amount, reason, entry)


def _instruct(  # noqa: PLR0913, PLR0917 - the session, the account, the exchange and the week
    conn: Connection,
    account: str,
    exchange: Exchange,
    source: runner.Source,
    period: str,
    ratio: Callable[[], Decimal | None],
) -> tuple[Decimal | None, str, int | None]:
    """``(amount, "instructed", ledger row)``, or ``(None, why there is none, None)``."""
    try:
        share = ratio()
    except RatioError:
        return None, RATIO_REFUSED, None
    if share is None:
        return None, O1_UNDECIDED, None
    try:
        free = exchange.free_balance(QUOTE)
    except runner.UNREADABLE:
        return None, "free_balance_unreadable", None
    entries = store.entries(conn, account)
    profit = _profit(entries, _swept_through(entries))
    amount = instruction_amount(profit, share, free)
    if amount <= 0:
        return None, "nothing_to_sweep", None
    entry = store.insert(
        conn,
        account,
        "sweep_instruction",
        amount,
        QUOTE,
        f"week:{period}",
        {
            "period": period,
            "realised_profit": format(profit, "f"),
            "ratio": format(share, "f"),
            "free_usdt": format(free, "f"),
            "through_id": max((e.id for e in entries), default=0),
            "source": source,
        },
    )
    if entry is None:
        return None, "already_instructed", None
    return amount, "instructed", entry
