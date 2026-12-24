"""Classify one account's differences between the exchange and our rows (S4-12 Part A; ADR-011).

Pure: no database, no exchange, no clock. The runner (:mod:`engine.reconcile.runner`) gathers
both views for **one account** (R1) and records what this module returns.

Rules (ADR-011 R5; every comparison in ``Decimal`` built from the exchange's strings):

- **Orders.** An open exchange order whose client order id we never issued is **unexplained**
  (``unknown_order``). One of our live orders that the exchange does not show is **in flight**
  (explained) while younger than 10 seconds and **unexplained** (``missing_order``) from 10
  seconds on.
- **Fills.** An exchange trade of an order we do not know is **unexplained**
  (``fill_without_order``). A trade of one of our orders that is not in our rows is **in flight**
  while younger than 10 seconds and **unexplained** (``unrecorded_fill``) from 10 seconds on.
- **Balances** (BTC, ETH, BNB and USDT only: the assets of the three A30 pairs). The expected
  balance is the previous confirmed balance plus every recorded fill since then (base, quote and
  fee). A difference no larger than the tolerance is **rounding** (explained): one
  ``LOT_SIZE.stepSize`` of the asset's pair for a base asset, ``10^-8`` for the quote (fees). A
  larger difference is explained only while a trade touching that asset is in flight; otherwise it
  is **unexplained** (``balance_difference``). The first run has no previous balance: it confirms
  the balances and compares none.

Outcome: ``clean`` (no difference), ``explained`` (only explained ones) or ``unexplained``. A run
that could not read the exchange is ``stale`` (R5c); the runner records it without calling
:func:`classify`, because missing data is never "no difference".

Tolerances are ADR-011 platform values (changing one is a change to the ADR, owner approval).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal

__all__ = [
    "ASSETS",
    "BASE_OF",
    "FEE_TOLERANCE",
    "IN_FLIGHT",
    "IN_FLIGHT_KINDS",
    "Baseline",
    "Difference",
    "ExchangeView",
    "Fill",
    "LiveOrder",
    "OurView",
    "Result",
    "SeenTrade",
    "classify",
    "expected_balances",
    "outcome_of",
    "tolerance",
]

IN_FLIGHT: Final = timedelta(seconds=10)  # ADR-011 R5a
FEE_TOLERANCE: Final = Decimal("1E-8")  # ADR-011 R5a: 10^-8 of the quote asset
QUOTE: Final = "USDT"
BASE_OF: Final = {"BTC": "BTC/USDT", "ETH": "ETH/USDT", "BNB": "BNB/USDT"}  # A30
ASSETS: Final = (*BASE_OF, QUOTE)

Outcome = Literal["clean", "explained", "unexplained"]


@dataclass(frozen=True)
class LiveOrder:
    """One of our orders that may still be open (``new``, ``submitted``, partially filled)."""

    client_order_id: str
    pair: str
    created_at: datetime
    exchange_order_id: str | None = None


@dataclass(frozen=True)
class Fill:
    """A fill we recorded, for the expected balances."""

    pair: str
    side: Literal["buy", "sell"]
    quantity: Decimal
    price: Decimal
    fee: Decimal
    fee_asset: str
    filled_at: datetime


@dataclass(frozen=True)
class Baseline:
    """The balances the exchange confirmed in the latest run with no in-flight difference, when
    they were read, and the highest fill id that run counted (R-1: fills after it are counted by
    id, never by time)."""

    balances: Mapping[str, Decimal]
    read_at: datetime
    fills_through: int = 0


@dataclass(frozen=True)
class OurView:
    live_orders: Sequence[LiveOrder]
    issued_client_ids: frozenset[str]  # every client order id of this account, any state
    order_ids: Mapping[str, str]  # exchange order id -> our client order id
    recorded_trades: frozenset[tuple[str, str]]  # (exchange order id, trade id)
    fills_since_baseline: Sequence[Fill]
    baseline: Baseline | None
    fills_through: int = 0  # the highest fill id counted in this view


@dataclass(frozen=True)
class SeenTrade:
    pair: str
    trade_id: str
    exchange_order_id: str
    at: datetime


@dataclass(frozen=True)
class ExchangeView:
    open_client_ids: Mapping[str, str]  # open order client id -> pair
    trades: Sequence[SeenTrade]
    balances: Mapping[str, Decimal]
    step_sizes: Mapping[str, Decimal]  # pair -> LOT_SIZE.stepSize
    read_at: datetime


@dataclass(frozen=True)
class Difference:
    kind: str
    explained: bool
    subject: str  # a pair or an asset; never an identifier or a key
    detail: Mapping[str, str] = field(default_factory=dict)

    def as_record(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "explained": self.explained,
            "subject": self.subject,
            **dict(self.detail),
        }


@dataclass(frozen=True)
class Result:
    outcome: Outcome
    differences: tuple[Difference, ...]
    balances: Mapping[str, Decimal]  # the confirmed balances of the assets compared


def _young(at: datetime, now: datetime) -> bool:
    return now - at < IN_FLIGHT


def _orders(ours: OurView, seen: ExchangeView, now: datetime) -> list[Difference]:
    out: list[Difference] = []
    for client_id, pair in sorted(seen.open_client_ids.items()):
        if client_id not in ours.issued_client_ids:
            out.append(Difference("unknown_order", False, pair))
    traded = {t.exchange_order_id for t in seen.trades}
    for order in ours.live_orders:
        if order.client_order_id in seen.open_client_ids:
            continue
        # R-1 race 3: an order that just filled (after our rows were synced) is not open any
        # more, and its trade is in this run's list: in flight, not missing.
        if _young(order.created_at, now) or order.exchange_order_id in traded:
            out.append(Difference("in_flight_order", True, order.pair))
        else:
            out.append(Difference("missing_order", False, order.pair))
    return out


def _trades(ours: OurView, seen: ExchangeView, now: datetime) -> list[Difference]:
    out: list[Difference] = []
    for trade in seen.trades:
        if trade.exchange_order_id not in ours.order_ids:
            out.append(Difference("fill_without_order", False, trade.pair))
        elif (trade.exchange_order_id, trade.trade_id) in ours.recorded_trades:
            continue
        elif _young(trade.at, now):
            out.append(Difference("in_flight_fill", True, trade.pair))
        else:
            out.append(Difference("unrecorded_fill", False, trade.pair))
    return out


def expected_balances(baseline: Baseline, fills: Sequence[Fill]) -> dict[str, Decimal]:
    """The previous confirmed balances plus every recorded fill since (base, quote, fee)."""
    out = {asset: Decimal(baseline.balances.get(asset, Decimal(0))) for asset in ASSETS}
    for fill in fills:
        base, quote = fill.pair.split("/")
        notional = fill.quantity * fill.price
        sign = 1 if fill.side == "buy" else -1
        out[base] = out.get(base, Decimal(0)) + sign * fill.quantity
        out[quote] = out.get(quote, Decimal(0)) - sign * notional
        out[fill.fee_asset] = out.get(fill.fee_asset, Decimal(0)) - fill.fee
    return out


def tolerance(asset: str, step_sizes: Mapping[str, Decimal]) -> Decimal:
    """The ADR-011 R5a tolerance of one asset's balance (also the ledger check's, S4-13)."""
    if asset == QUOTE:
        return FEE_TOLERANCE
    return step_sizes[BASE_OF[asset]]


def _assets_in_flight(seen: ExchangeView, ours: OurView, now: datetime) -> set[str]:
    """Assets touched by a trade that is still in flight (recorded or not), or by a young order."""
    pairs = {t.pair for t in seen.trades if _young(t.at, now)}
    pairs |= {f.pair for f in ours.fills_since_baseline if _young(f.filled_at, now)}
    pairs |= {o.pair for o in ours.live_orders if _young(o.created_at, now)}
    assets: set[str] = set()
    for pair in pairs:
        assets.update(pair.split("/"))
    assets.add("BNB")  # a fee may be taken in BNB on any pair
    return assets if pairs else set()


def _balances(ours: OurView, seen: ExchangeView, now: datetime) -> list[Difference]:
    if ours.baseline is None:
        return []  # the first run confirms the balances; there is nothing to compare yet
    expected = expected_balances(ours.baseline, ours.fills_since_baseline)
    in_flight = _assets_in_flight(seen, ours, now)
    out: list[Difference] = []
    for asset in ASSETS:
        actual = seen.balances.get(asset, Decimal(0))
        difference = actual - expected.get(asset, Decimal(0))
        if difference == 0:
            continue
        detail = {"difference": format(difference, "f")}
        if abs(difference) <= tolerance(asset, seen.step_sizes):
            out.append(Difference("balance_rounding", True, asset, detail))
        elif asset in in_flight:
            out.append(Difference("balance_in_flight", True, asset, detail))
        else:
            out.append(Difference("balance_difference", False, asset, detail))
    return out


IN_FLIGHT_KINDS: Final = frozenset({"in_flight_order", "in_flight_fill", "balance_in_flight"})


def outcome_of(differences: Sequence[Difference]) -> Outcome:
    if not differences:
        return "clean"
    return "explained" if all(d.explained for d in differences) else "unexplained"


def classify(ours: OurView, seen: ExchangeView, now: datetime) -> Result:
    """Every difference between one account's rows and its exchange view, and the outcome."""
    differences = (
        *_orders(ours, seen, now),
        *_trades(ours, seen, now),
        *_balances(ours, seen, now),
    )
    outcome = outcome_of(differences)
    confirmed = {asset: seen.balances.get(asset, Decimal(0)) for asset in ASSETS}
    return Result(outcome, differences, confirmed)
