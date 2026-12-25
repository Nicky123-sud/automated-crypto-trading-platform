"""The base every strategy inherits: strategies only emit signals (S3-01, ADR-003, ADR-009).

A subclass implements ``populate_indicators``, ``populate_entry_trend`` and
``populate_exit_trend``, and writes a ``stop_price`` on every row where ``enter_long == 1``.
Everything that turns a signal into an order belongs to this class:

- ``custom_stake_amount`` sizes the entry through the risk client; any error means a stake of 0,
  which Freqtrade treats as "no trade" (never its proposed stake).
- ``confirm_trade_entry`` asks the risk client to approve the exact amount and rate; any error
  or anything but an approved ``RiskDecision`` means False. Freqtrade's own wrapper fails open
  (ADR-009), so this method never lets an exception reach it.
- S4-09: in dry-run, with the risk service configured (``TRADEPLAT_RISK_URL``,
  ``RISK_SERVICE_KEY``, ``TRADEPLAT_ACCOUNT_ID``, ``TRADEPLAT_CONFIG_VERSION``), the client is
  :class:`engine.strategy.risk_http.HttpRiskClient`: the stake comes from a fresh signed approval,
  and ``confirm_trade_entry`` uses it once and re-checks the halt as its last step (TD-21).
  Anything missing or invalid keeps :class:`RefuseAllRiskClient`. Exits never call the service.
- ``order_filled`` stores the approved stop on the trade (and, S4-09, the approval id and the
  client order id, NFR-06), and ``custom_stoploss`` enforces it.
  TD-44: if the price has already passed the approved stop, the stop is set at the price itself,
  so the trade closes at market at once. Freqtrade would ignore a stop above the price and keep
  only the backstop.
  ADR-017: it also reports every filled simulated order, entries and exits, to the practice
  account's own books. ``bot_loop_start`` repeats any report that did not arrive (after a restart
  too), and until all have arrived no new entry is asked for (``fills_unreported``).
  S4-22: it also stores the approval on an entry that is still open, and reports the bot's open
  orders whenever they change, so the dashboard shows each order once.
  TD-51: with a trade's fills it also reports the exit orders that closed without one. A stop
  placed and replaced within one loop is on no list of open orders.
  TD-42: ``confirm_trade_entry`` first saves the approved stop and the approval's ids in the bot's
  own database, so an entry keeps them whenever the bot restarts. If they cannot be saved, there is
  no entry.
  TD-45: a list of open orders counts as delivered only once the books took it.
- ``version`` (S4-23) reports the approved configuration the launcher (``engine.launcher``) started,
  or why the bot stays in cash.
- ``check_entry_timeout`` (S4-22) cancels an entry that has not filled when the account or the
  platform is halted, or the halt cannot be read. It is asked for entries only: exits and stops
  stay.
  The class ``stoploss`` (-10%) is only a backstop, wider than any approved stop.
- ``custom_exit`` closes a trade whose approved stop is missing or unreadable (#122): the entry
  was sized for its approved stop, so the -10% backstop alone could lose several times the
  approved risk. The backstop stays in place until that exit fills, and nothing here can
  block an exit. Freqtrade calls ``custom_exit`` only while ``use_exit_signal`` is true, and
  ``exit_profit_only`` can hold back a losing exit signal, so both flags are fixed (the guard
  refuses a strategy that changes them; the config guard refuses a config that does).

These callbacks, the risky flags and the internal helpers cannot be overridden: the guard runs
in ``__init_subclass__``, so a bad strategy fails at import, before Freqtrade starts.

Freqtrade passes floats. They are converted once, here, with ``Decimal(str(x))``; all decisions
are made in Decimal by ``engine.strategy.risk_client``. This module runs only inside the pinned
Freqtrade image and is tested there (``container_tests``).
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Final, final

from freqtrade.enums import RunMode
from freqtrade.strategy import IStrategy, stoploss_from_absolute

from engine.strategy.guards import check_strategy_class
from engine.strategy.risk_client import (
    BacktestRiskClient,
    EntryRequest,
    RefuseAllRiskClient,
    RiskClient,
    is_approved,
)
from tradecore.money import MoneyError, floor_to_increment, to_decimal

if TYPE_CHECKING:
    from freqtrade.persistence import Trade

    from engine.strategy.risk_http import PlacedOrder

__all__ = ["DEFAULT_FEE_RATE", "EXIT_STOP_MISSING", "RISK_CONFIG_ENV", "TradeSignalStrategy"]

log = logging.getLogger(__name__)
# S4-23: Freqtrade logs every strategy parameter with its value here. Approved values are private
# (A32), so only its warnings are kept.
logging.getLogger("freqtrade.strategy.hyper").setLevel(logging.WARNING)

RISK_CONFIG_ENV: Final = "TRADEPLAT_RISK_CONFIG"
# S4-09: the risk service for dry-run entries. Any of them missing means no entry at all.
RISK_URL_ENV: Final = "TRADEPLAT_RISK_URL"
RISK_KEY_ENV: Final = "RISK_SERVICE_KEY"
RISK_KEY_ID_ENV: Final = "RISK_SERVICE_KEY_ID"  # TD-33: set with a per-account key
ACCOUNT_ENV: Final = "TRADEPLAT_ACCOUNT_ID"
CONFIG_VERSION_ENV: Final = "TRADEPLAT_CONFIG_VERSION"
CONFIG_STATUS_ENV: Final = "TRADEPLAT_CONFIG_STATUS"  # S4-23: what the launcher started, in words
MIN_KEY_LENGTH: Final = 32  # as riskengine.auth
DEFAULT_RISK_CONFIG: Final = "/opt/config/risk.toml"
# Binance spot taker fee without discounts. A higher configured fee is used if set; a lower one
# never is, so the fee assumption can only make sizing more conservative.
DEFAULT_FEE_RATE: Final = Decimal("0.001")
# Freqtrade turns the stake back into an amount in floating point. Asking for slightly less than
# the approved quantity keeps that amount from ever exceeding it; it only reduces risk.
STAKE_MARGIN: Final = Decimal("0.9999")
BACKTEST_MODES: Final = frozenset({RunMode.BACKTEST, RunMode.HYPEROPT})
STOP_KEY: Final = "stop_price"
APPROVAL_ID_KEY: Final = "approval_id"
CLIENT_ORDER_ID_KEY: Final = "client_order_id"
REPORTED_KEY: Final = "practice_reported"  # fills the practice books already hold (ADR-017)
CLOSED_KEY: Final = "practice_closed"  # exit orders reported as closed without a fill (TD-51)
SAVED_ENTRY_KEY: Final = "approved_entry {}"  # TD-42: one per pair, in Freqtrade's key-value store
# Exit reason for a trade whose approved stop is missing or unreadable (#122).
EXIT_STOP_MISSING: Final = "stop_missing"
# TD-44: the stop distance when the price is already at or below the approved stop. Freqtrade
# ignores a distance of 0; this one is far below any price tick, so the stop is the price itself.
STOP_AT_PRICE: Final = 1e-9


def _dec(value: object, name: str) -> Decimal:
    """Freqtrade's float (or int or str) as a finite Decimal; NaN and infinity raise."""
    if isinstance(value, bool) or not isinstance(value, int | float | str | Decimal):
        raise MoneyError(f"{name} has an unexpected type")
    return to_decimal(str(value), name=name)


class TradeSignalStrategy(IStrategy):
    """Base class for every strategy. Subclasses emit signals and a stop; nothing else."""

    INTERFACE_VERSION = 3
    can_short: ClassVar[bool] = False
    position_adjustment_enable: ClassVar[bool] = False
    use_custom_stoploss: ClassVar[bool] = True
    # #122: Freqtrade calls custom_exit only while use_exit_signal is true, and exit_profit_only
    # would hold back a losing exit signal (in which case custom_exit is not called either).
    use_exit_signal: ClassVar[bool] = True
    exit_profit_only: ClassVar[bool] = False
    stoploss = -0.10  # backstop only; the approved stop is enforced by custom_stoploss
    order_types: ClassVar[dict[str, Any]] = {
        "entry": "limit",
        "exit": "limit",
        "stoploss": "market",
        "stoploss_on_exchange": True,
    }

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        check_strategy_class(cls, TradeSignalStrategy)

    @final
    def version(self) -> str | None:
        """S4-23: the approved configuration this bot runs, or why it stays in cash. Freqtrade
        shows it as ``strategy_version`` in ``show_config`` and in its log."""
        return os.environ.get(CONFIG_STATUS_ENV) or None

    # Internal helpers (forbidden to subclasses; see engine.strategy.guards) ----------------------

    @final
    def _risk_client(self) -> RiskClient:
        client: RiskClient | None = getattr(self, "_selected_client", None)
        if client is None:
            client = self._select_risk_client()
            self._selected_client = client
        return client

    @final
    def _select_risk_client(self) -> RiskClient:
        """Backtest and hyperopt size at the approved ceiling; dry-run asks the risk service when
        it is configured (S4-09); every other case refuses all."""
        runmode = getattr(getattr(self, "dp", None), "runmode", None)
        if runmode == RunMode.DRY_RUN:
            return self._http_risk_client()
        if runmode not in BACKTEST_MODES:
            return RefuseAllRiskClient()
        path = Path(os.environ.get(RISK_CONFIG_ENV, DEFAULT_RISK_CONFIG))
        try:
            return BacktestRiskClient.from_file(path)
        except Exception:  # fail closed: no readable ceiling, no entries
            log.warning("risk_config_unreadable; every entry is refused")
            return RefuseAllRiskClient()

    @final
    def _http_risk_client(self) -> RiskClient:
        """The risk service client from the environment; anything missing refuses all.

        G1: ``risk_http`` is imported here only, never at module level, so it is not an attribute
        of this module and no strategy can reach it through ``engine.strategy.base``."""
        try:
            from engine.strategy.risk_http import HttpRiskClient, strategy_name  # noqa: PLC0415

            key = os.environ.get(RISK_KEY_ENV, "")
            if len(key) < MIN_KEY_LENGTH:
                raise ValueError("no usable risk service key")
            url, account, version = (
                os.environ.get(name, "") for name in (RISK_URL_ENV, ACCOUNT_ENV, CONFIG_VERSION_ENV)
            )
            if not (url and account and version):  # compose passes unset values as empty
                raise ValueError("risk service settings missing")
            return HttpRiskClient(
                url,
                key.encode("utf-8"),
                account_id=account,
                strategy=strategy_name(type(self).__name__),
                config_version=version,
                key_id=os.environ.get(RISK_KEY_ID_ENV) or None,
            )
        except Exception as exc:  # fail closed: never shows the key
            log.warning(
                "risk_service_unconfigured error=%s; every entry is refused", type(exc).__name__
            )
            return RefuseAllRiskClient()

    @final
    def _signal_stop(self, pair: str) -> Decimal:
        """The ``stop_price`` of the signal candle (the last analysed row, which must signal)."""
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        if dataframe is None or len(dataframe) == 0:
            raise MoneyError("no analysed candle")
        last = dataframe.iloc[-1]
        if STOP_KEY not in last.index or last.get("enter_long") != 1:
            raise MoneyError("the signal candle has no stop")
        return self._on_tick(pair, _dec(last[STOP_KEY], STOP_KEY))

    @final
    def _on_tick(self, pair: str, stop: Decimal) -> Decimal:
        """The stop rounded **down** to the pair's price tick, as the risk service requires; that
        only widens the stop distance, so the size never grows. Without a known tick the stop is
        sent as it is, and the service refuses it if it is off the tick."""
        market = getattr(self.dp, "market", lambda _pair: None)(pair)
        tick = ((market or {}).get("precision") or {}).get("price")
        if tick is None:
            return stop
        return floor_to_increment(stop, _dec(tick, "tick"))

    @final
    def _stored_stop(self, trade: Trade) -> Decimal | None:
        """The approved stop stored on the trade, or None if missing or unreadable.

        Unreadable covers anything that is not a finite number above zero, and any error while
        reading it. A stop of 0 or below would otherwise widen the stop beyond the backstop.
        """
        try:
            stored = trade.get_custom_data(STOP_KEY)
            if stored is None:
                return None
            stop = to_decimal(str(stored), name=STOP_KEY)
        except Exception:
            return None
        return stop if stop > 0 else None

    @final
    def _fee_rate(self) -> Decimal:
        configured = self.config.get("fee")
        if configured is None:
            return DEFAULT_FEE_RATE
        return max(DEFAULT_FEE_RATE, _dec(configured, "fee"))

    @final
    def _entry_request(
        self,
        pair: str,
        rate: object,
        stop: Decimal,
        quantity: Decimal,
        signal_ts: datetime | None = None,
    ) -> EntryRequest:
        equity = _dec(self.wallets.get_total_stake_amount(), "equity")
        return EntryRequest(
            pair=pair,
            entry_price=_dec(rate, "rate"),
            stop_price=stop,
            quantity=quantity,
            fee_rate=self._fee_rate(),
            equity=equity,
            signal_ts=signal_ts,
        )

    # Callbacks owned by the base (forbidden to subclasses) ----------------------------------------

    @final
    def custom_stake_amount(  # noqa: PLR0913, PLR0917 - Freqtrade's signature
        self,
        pair: str,
        current_time: datetime,
        current_rate: float,
        proposed_stake: float,
        min_stake: float | None,
        max_stake: float,
        leverage: float,
        entry_tag: str | None,
        side: str,
        **kwargs: Any,
    ) -> float:
        try:
            if side != "long":
                return 0.0
            if self._unreported():
                log.warning("entry_refused stage=size reason=fills_unreported")
                return 0.0
            stop = self._signal_stop(pair)
            request = self._entry_request(pair, current_rate, stop, Decimal(0), current_time)
            decision = self._risk_client().size(request)
            if not is_approved(decision):
                log.info("entry_refused stage=size reason=%s", getattr(decision, "reason", "?"))
                return 0.0
            stake = decision.quantity * request.entry_price * STAKE_MARGIN
            if stake <= 0 or stake > _dec(max_stake, "max_stake"):
                log.info("entry_refused stage=size reason=stake_out_of_range")
                return 0.0
            self._pending_stops()[pair] = stop
            return float(stake)
        except Exception as exc:  # fail closed: a stake of 0 means no trade
            log.warning("entry_refused stage=size error=%s", type(exc).__name__)
            return 0.0

    @final
    def confirm_trade_entry(  # noqa: PLR0913, PLR0917 - Freqtrade's signature
        self,
        pair: str,
        order_type: str,
        amount: float,
        rate: float,
        time_in_force: str,
        current_time: datetime,
        entry_tag: str | None,
        side: str,
        **kwargs: Any,
    ) -> bool:
        try:
            stop = self._pending_stops().get(pair)
            if side != "long" or stop is None:
                return False
            request = self._entry_request(pair, rate, stop, _dec(amount, "amount"))
            decision = self._risk_client().approve(request)
            if is_approved(decision):
                ids = (decision.approval_id, decision.client_order_id)
                if ids != (None, None):
                    self._save_entry(pair, stop, ids)
                    self._pending_approvals()[pair] = ids
                return True
            log.info("entry_refused stage=approve reason=%s", getattr(decision, "reason", "?"))
        except Exception as exc:  # fail closed: Freqtrade's wrapper would return True
            log.warning("entry_refused stage=approve error=%s", type(exc).__name__)
        self._pending_stops().pop(pair, None)
        return False

    @final
    def order_filled(
        self, pair: str, trade: Trade, order: Any, current_time: datetime, **kwargs: Any
    ) -> None:
        self._remember_entry(pair, trade, order)
        self._report_trade(trade)

    @final
    def bot_loop_start(self, current_time: datetime, **kwargs: Any) -> None:
        """ADR-017: repeat every fill report that has not arrived yet, then report the open orders
        if they changed. The first loop after a start looks at every trade; later loops only if a
        report failed. Never raises."""
        if not self._reports_fills():
            return
        try:
            from freqtrade.persistence import Trade as Trades  # noqa: PLC0415

            if self._unreported():
                done = [self._report_trade(trade) for trade in Trades.get_trades_proxy()]
                self._fills_reported = all(done)
            # An order whose fill is not in the books yet would look cancelled, so fills go first.
            if not self._unreported():
                self._report_open_orders(Trades.get_open_trades())
        except Exception as exc:
            log.warning("fills_unreadable error=%s", type(exc).__name__)

    @final
    def _report_open_orders(self, trades: list[Trade]) -> None:
        """Report every open order, only when the list differs from the last one that arrived."""
        listed_at = datetime.now(UTC)
        # Not ``trade.open_orders``: that leaves the stop out.
        waiting = [(trade, order) for trade in trades for order in trade.orders if order.ft_is_open]
        for trade, order in waiting:
            self._remember_entry(trade.pair, trade, order)
            self._recover_entry(trade.pair, trade, order)  # raises: never listed without its ids
        found = [self._placed(trade, order) for trade, order in waiting]
        refs = sorted(order.order_ref for order in found)
        if refs != getattr(self, "_orders_reported", None):
            if self._risk_client().report_open_orders(found, listed_at):  # type: ignore[attr-defined]
                self._orders_reported = refs
                self._orders_waiting = False
            elif not getattr(self, "_orders_waiting", False):  # said once, sent on every loop
                self._orders_waiting = True
                log.warning("open_orders_unreported count=%s", len(found))

    @final
    def _placed(self, trade: Trade, order: Any) -> PlacedOrder:
        from engine.strategy.risk_http import PlacedOrder  # noqa: PLC0415

        # "stoploss" is Freqtrade's own mark of the exchange-side stop, whatever its order type.
        if order.ft_order_side == "stoploss":
            kind = "stop"
        else:
            kind = "market" if order.order_type == "market" else "limit"
        price = None if kind == "market" else _dec(order.safe_placement_price, "price")
        entry = order.side == trade.entry_side
        return PlacedOrder(
            order_ref=order.order_id,
            client_order_id=trade.get_custom_data(CLIENT_ORDER_ID_KEY) if entry else None,
            pair=trade.pair,
            side=order.side,
            order_type=kind,
            quantity=_dec(order.safe_amount, "amount"),
            price=price,
            placed_at=order.order_date_utc,
        )

    @final
    def check_entry_timeout(
        self, pair: str, trade: Trade, order: Any, current_time: datetime, **kwargs: Any
    ) -> bool:
        """S4-22: True (cancel this unfilled entry) unless the halt is read and clear."""
        client = self._risk_client()
        if not self._reports_fills():
            return False
        reason: str | None = client.halt_reason()  # type: ignore[attr-defined]
        if reason is not None:
            log.warning("open_entry_cancelled pair=%s reason=%s", pair, reason)
        return reason is not None

    @final
    def _reports_fills(self) -> bool:
        """Only a dry-run bot connected to the risk service has practice books to report to."""
        return hasattr(self._risk_client(), "report_fill")

    @final
    def _unreported(self) -> bool:
        """True until every known fill is in the practice books (after a start: not yet known)."""
        return self._reports_fills() and getattr(self, "_fills_reported", False) is not True

    @final
    def _report_trade(self, trade: Trade) -> bool:
        """Report the trade's closed orders the books do not hold yet; False if one is missing."""
        if not self._reports_fills():
            return True
        try:
            from engine.strategy.risk_http import FilledOrder  # noqa: PLC0415

            # Fills first: a stop the books refuse must not hold back the sale that replaced it.
            for order in sorted(trade.orders, key=lambda order: not order.safe_filled):
                key = REPORTED_KEY if order.safe_filled else CLOSED_KEY
                sent = set(trade.get_custom_data(key) or [])
                if order.ft_is_open or order.order_id in sent:
                    continue
                if order.safe_filled:
                    self._recover_entry(trade.pair, trade, order)
                    fill = FilledOrder(
                        order=self._placed(trade, order),
                        quantity=_dec(order.safe_filled, "filled"),
                        price=_dec(order.safe_price, "price"),
                        filled_at=order.order_filled_utc or datetime.now(UTC),
                    )
                    taken = self._risk_client().report_fill(fill)  # type: ignore[attr-defined]
                elif order.side != trade.entry_side:
                    placed = self._placed(trade, order)
                    taken = self._risk_client().report_closed_order(placed)  # type: ignore[attr-defined]
                else:
                    continue
                if not taken:
                    raise MoneyError("the practice books did not take the order")
                sent.add(order.order_id)
                trade.set_custom_data(key, sorted(sent))
            return True
        except Exception as exc:  # the next loop repeats it; entries wait until then
            self._fills_reported = False
            log.warning(
                "fill_unreported pair=%s error=%s", getattr(trade, "pair", "?"), type(exc).__name__
            )
            return False

    @final
    def _remember_entry(self, pair: str, trade: Trade, order: Any) -> None:
        """Store the approved stop and the approval's ids on an entry's trade, once."""
        try:
            if order.ft_order_side != trade.entry_side:
                return
            stop = self._pending_stops().pop(pair, None)
            if stop is not None and trade.get_custom_data(STOP_KEY) is None:
                trade.set_custom_data(STOP_KEY, str(stop))
            ids = self._pending_approvals().pop(pair, None)
            if ids is not None:  # NFR-06: the order traces back to its approval
                trade.set_custom_data(APPROVAL_ID_KEY, ids[0])
                trade.set_custom_data(CLIENT_ORDER_ID_KEY, ids[1])
            self._recover_entry(pair, trade, order)
        except Exception as exc:  # the backstop stop still applies
            log.warning("stop_not_stored error=%s", type(exc).__name__)

    @final
    def _save_entry(self, pair: str, stop: Decimal, ids: tuple[str | None, str | None]) -> None:
        """TD-42: keep the approval in the bot's database before its order is placed, for a restart
        before the trade holds it. The next approval for the pair replaces it. Raises on failure."""
        from freqtrade.persistence import KeyValueStore  # noqa: PLC0415

        saved = {
            "at": int(datetime.now(UTC).timestamp() * 1000),  # an order's time has milliseconds
            STOP_KEY: str(stop),
            APPROVAL_ID_KEY: ids[0],
            CLIENT_ORDER_ID_KEY: ids[1],
        }
        key: Any = SAVED_ENTRY_KEY.format(pair)
        KeyValueStore.store_value(key, json.dumps(saved, separators=(",", ":")))

    @final
    def _recover_entry(self, pair: str, trade: Trade, order: Any) -> None:
        """TD-42: give an entry's trade whatever it still lacks of the approval saved for it. An
        order placed before that approval belongs to an earlier one and gets nothing."""
        if not self._reports_fills() or order.ft_order_side != trade.entry_side:
            return
        names = (STOP_KEY, APPROVAL_ID_KEY, CLIENT_ORDER_ID_KEY)
        missing = [name for name in names if trade.get_custom_data(name) is None]
        if not missing:
            return
        from freqtrade.persistence import KeyValueStore  # noqa: PLC0415

        key: Any = SAVED_ENTRY_KEY.format(pair)
        saved = json.loads(KeyValueStore.get_string_value(key) or "{}")
        if not saved or order.order_date_utc.timestamp() * 1000 < saved["at"]:
            return
        for name in missing:
            trade.set_custom_data(name, saved[name])

    @final
    def custom_stoploss(  # noqa: PLR0913, PLR0917 - Freqtrade's signature
        self,
        pair: str,
        trade: Trade,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        after_fill: bool,
        **kwargs: Any,
    ) -> float | None:
        try:
            stop = self._stored_stop(trade)
            if stop is None:  # custom_exit closes this trade; the backstop holds until then
                return self.stoploss
            distance = stoploss_from_absolute(float(stop), current_rate)
            if distance <= STOP_AT_PRICE:
                log.warning("stop_passed pair=%s; closing at market", pair)
                return STOP_AT_PRICE
            return distance
        except Exception as exc:  # never block an exit: fall back to the backstop
            log.warning("stop_unreadable error=%s", type(exc).__name__)
            return self.stoploss

    @final
    def custom_exit(
        self,
        pair: str,
        trade: Trade,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        **kwargs: Any,
    ) -> str | None:
        """Exit a trade whose approved stop is missing or unreadable (#122); fails toward exit."""
        try:
            if self._stored_stop(trade) is not None:
                return None
            log.warning("stop_missing pair=%s reason=%s; exiting", pair, EXIT_STOP_MISSING)
        except Exception as exc:  # an error here must never keep an unprotected trade open
            log.warning("stop_missing pair=%s error=%s; exiting", pair, type(exc).__name__)
        return EXIT_STOP_MISSING

    @final
    def _pending_stops(self) -> dict[str, Decimal]:
        stops: dict[str, Decimal] | None = getattr(self, "_approved_stops", None)
        if stops is None:
            stops = {}
            self._approved_stops = stops
        return stops

    @final
    def _pending_approvals(self) -> dict[str, tuple[str | None, str | None]]:
        approvals: dict[str, tuple[str | None, str | None]] | None = getattr(
            self, "_approval_ids", None
        )
        if approvals is None:
            approvals = {}
            self._approval_ids = approvals
        return approvals
