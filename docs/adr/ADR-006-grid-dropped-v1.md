# ADR-006 Grid strategy dropped from v1

**Status:** Provisional, 2 Dec 2026. Register P8; changes FR-10.

**Context.** A classic grid keeps many resting buy and sell orders open at once. Freqtrade supports one open entry and one open exit order per trade.

**Decision.** Replace the grid with a range mean-reversion strategy that holds one entry and one exit order at a time and pauses when price leaves the range.

**Rationale.** It captures the same ranging-market behaviour within the engine's limits, without patching Freqtrade's core.

**Alternatives considered.**
- *Patch Freqtrade for multiple orders:* forks a core component, and the backtester would not model it. Rejected.
- *Run the grid on Hummingbot:* a second engine to secure and operate. Deferred to v2.

**Consequences.** FR-10 changes from "Grid" to "range mean-reversion". A true grid can return in v2 on an engine that supports it.
