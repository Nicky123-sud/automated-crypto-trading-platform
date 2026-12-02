# ADR-007 Staged kill switch

**Status:** Provisional, 2 Dec 2026. Register P9; the final rule for failed exits is O4.

**Context.** The SDLC document's kill switch market-sells everything at once. You asked how unfilled limit exits in fast markets are handled.

**Decision.** Three levels. L1 pauses entries. L2 sets a persistent halt and cancels entry orders. L3, on a floor breach, adds an exit ladder: limit sells at bid minus 0.2%, re-priced every 10 seconds and widening 0.3% per round within a 2% collar, for at most 60 seconds. Then the O4 rule applies: either market-sell in slices, or hold behind exchange-side stops and page you. Only the Owner role, with a hardware key, can restart, after an incident report.

**Rationale.** Selling at market straight away locks in the worst price in a crash. Chasing forever leaves the account exposed. A bounded ladder followed by your pre-chosen rule is predictable and testable.

**Alternatives considered.**
- *Immediate market-sell (original):* certain to be flat, but can sell into the bottom of a wick. Kept as option A of O4.
- *Halt only, never sell:* avoids selling the bottom, but losses can run past the floor without limit. Kept as option B, with exchange stops.

**Consequences.** The floor is a trigger, not a guaranteed maximum loss, and the expectation statement must say so. The testnet build implements both O4 options.
