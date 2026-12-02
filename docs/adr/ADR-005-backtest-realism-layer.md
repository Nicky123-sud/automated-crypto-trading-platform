# ADR-005 Execution-realism layer for backtesting
**Status:** Provisional (2 Dec 2026)
**Decision:** Wrap Freqtrade's backtester with pessimistic fills (limit fills only on trade-through, one-candle delay, worst-case intra-candle order), a fee/spread/slippage model and exact exchange precision. Strategies must stay profitable with costs doubled. Record L2 order books from Sprint 1 for calibration.
**Consequences:** Fewer strategies pass. NautilusTrader is the upgrade path if order-book simulation is needed.
