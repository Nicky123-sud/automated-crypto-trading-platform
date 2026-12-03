# ADR-010 Exchange-side stop orders on Binance spot (spike M19)

**Status:** Provisional, 3 Dec 2026. **Partly evidenced.** The behaviour run on the spot testnet needs the owner's testnet key and has not been done yet. Answers spike M19 for FR-20.

**Context.** FR-20 requires an exchange-side stop-loss on every entry where the venue supports it, so a stop survives our own outage. We need to know which stop order types Binance spot offers, how Freqtrade places them, and how the testnet answers.

**Evidence so far.**

1. *Freqtrade 2026.11 source* (`exchange/binance.py`, pinned image): for Binance spot, `stoploss_on_exchange` is supported, the stop price parameter is `stopPrice`, and the only spot stop order type is **`stop_loss_limit`** (`stoploss_order_types = {"limit": "stop_loss_limit"}`). Market stops are listed only for futures, which are out of scope. `stoploss_blocks_assets` is true: a resting spot stop locks the coins it would sell.
2. *Testnet order types and filters (public, no key):* `python spikes/m19/stop_orders.py info` prints `orderTypes` and the price, lot, notional and percent-price filters for BTC/USDT and ETH/USDT. **Not obtained yet:** the spot testnet answered HTTP 451 (restricted location) to a GitHub-hosted runner on 3 Dec 2026 (run 47005494689), and this session's network blocks the host. It must run on the owner's machine, together with the probe below.
3. *Testnet behaviour (needs the owner's key):* `python spikes/m19/stop_orders.py probe` buys 20 USDT of BTC on the testnet, rests a STOP_LOSS_LIMIT sell 0.5% below the market, queries it, tries one stop above the market (expected to be refused because it would trigger immediately), cancels the stop and sells back. **Not run yet.**

**Decision (provisional).** Use Freqtrade's `stoploss_on_exchange: true` with `stop_loss_limit` on Binance spot. Set the limit price below the stop price by a configured gap so a fast move still fills, and treat a limit stop that does not fill as a known gap risk that the watchdog (ADR-004) and the daily-loss limit cover. Confirm or change this after the testnet probe.

**Rationale.** Binance spot has no stop-market order type for this use in Freqtrade, so a limit stop is the only exchange-side option. A resting stop keeps protecting the position if our engine is down.

**Alternatives considered.**
- *Software-only stops in Freqtrade:* they stop working when the engine stops, which is the case FR-20 exists for.
- *OCO orders (take-profit plus stop):* Freqtrade 2026.11 has no OCO code for Binance (none in `exchange/binance.py` or `freqtradebot.py`), so using them would mean placing orders outside Freqtrade, which ADR-001 rules out.

**Consequences.** A limit stop can be skipped by a gap through its limit price. The configured gap and the watchdog are the mitigation. This record moves to Approved only after the testnet probe output is recorded.
