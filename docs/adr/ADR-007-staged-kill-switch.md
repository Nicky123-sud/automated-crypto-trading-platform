# ADR-007 Staged kill switch
**Status:** Provisional (2 Dec 2026); final rule depends on O4.
**Decision:** L1 pause entries (daily loss 2%, stale data, errors, gate fails); L2 persistent halt + cancel entry orders (emergency stop, watchdog anomaly, silent engine, unexplained order/balance); L3 floor breach -> persistent halt + exit ladder: limit at bid -0.2%, re-price every 10 s widening 0.3% per round within a 2% collar, max 60 s, then the O4 rule (A: market-sell in 4 slices over 20 s; B: hold behind exchange stops and page the owner). Testnet default A until O4 is decided. Restart only by the Owner role with a hardware key after an incident report.
**Consequences:** The floor is a trigger, not a guaranteed maximum loss; the expectation statement must say so.
