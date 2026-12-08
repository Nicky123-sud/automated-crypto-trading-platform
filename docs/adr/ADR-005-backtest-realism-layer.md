# ADR-005 Execution-realism layer for backtesting

**Status:** Provisional, 2 Dec 2026. Register P7.

**Context.** Freqtrade's backtester has only candle data. Limit orders fill at the exact price once touched, and unfilled orders, spread and slippage are not modelled ([Backtesting traps](https://brookmiles.github.io/freqtrade-stuff/2021/04/12/backtesting-traps)). You required fees, spread, slippage, liquidity, precision, partial fills and delays to be modelled.

**Decision.** Wrap Freqtrade's backtester with pessimistic fills: a limit fills only if price trades through it, entries execute one candle late, and the worst-case order is assumed inside each candle. Add maker and taker fees, half-spread, size-dependent slippage and exact exchange precision. Every strategy must stay profitable with costs doubled. Record L2 order books from Sprint 1, and calibrate the model against paper and small-live fills.

**Rationale.** It meets your requirement without replacing the engine, and the order-book recording gives evidence to tighten or loosen the model later.

**Alternatives considered.**
- *Freqtrade defaults:* rejected, because strategies that only work under idealised fills would pass.
- *NautilusTrader for backtesting:* L2 and L3 book simulation, partial fills and queue position ([docs](https://nautilustrader.io/docs/latest/concepts/backtesting/fill-prices-and-matching/)), but it would mean maintaining strategies on two engines. Deferred as the upgrade path.

**Consequences.** Fewer strategies pass, by design. Partial fills are approximated, not simulated from the book, until calibration data exists.

**Implemented (S3-02, 7 Dec 2026).** `backtest/` (workspace member) re-fills a Freqtrade export's intents (`backtest.intents.from_freqtrade`, numbers read as Decimal from the JSON text) with `backtest.fills.simulate`: a limit fills only on a trade-through by one tick, at the limit; entries no earlier than the next candle (within a configurable window); market orders at the next open; a stop at the stop or the gap open, never better; stop before target in one candle; only the stop is live in the entry candle; quantities down to the step, prices against the trader; below the minimums rejected; a missing candle is `no_data`. Costs plug in through the `CostModel` protocol; S3-02 ships only `NoCost` (`cost_model="none"`), which S3-04 refuses in reports. The export's field names are checked against the pinned Freqtrade image in CI (`engine/strategy/container_tests/test_freqtrade_export.py`).

**Costs implemented (S3-03, 7 Dec 2026).** `backtest.costs.RealisticCosts` charges every fill a `CostBreakdown` (fee, half-spread, slippage, total; quote currency, Decimal): maker fee for a filled limit, taker for market and stop fills, from the versioned table `backtest/fees/binance_spot_v1.toml` (Binance public base tier, **Provisional until O2**, no BNB discount or VIP tier); half-spread from recorded order books (median by UTC hour, falling back to the symbol's all-hours median; no data for a symbol fails construction); slippage `k * atr * (size / volume) ** alpha` per unit (Decimal, precision 28), with zero or missing volume or ATR refusing the fill as `no_data`. `multiplier` 2 doubles every component exactly. `round_trip_cost` (entry plus exit as taker) serves the permission gate (S4-06). `python -m backtest.calibrate` fits `k`, `alpha` from recorded public trades and writes a versioned file to the git-ignored `backtest/.private/` (A32); fewer than 1,000 trades per symbol writes nothing. Costs are reported beside the pessimistic fill price, not folded into it.
