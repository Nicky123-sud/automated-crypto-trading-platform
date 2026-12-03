# ADR-008 Cash is the default state

**Status:** Provisional, 2 Dec 2026. Register P11.

**Context.** You asked for a system that knows when not to trade. The SDLC document pauses on faults but otherwise treats trading as normal.

**Decision.** A trade-permission gate runs before position sizing. It requires all of these:
- a validated strategy that is not in its own drawdown pause;
- a regime the strategy was validated in;
- volatility, spread and depth within limits;
- fresh data and a healthy exchange;
- no ML drift;
- an expected edge of at least 1.5× the round-trip cost.

Every refusal is logged with its reason.

**Rationale.** Most losses in automated trading come from trading when the edge is gone or too small to cover costs. Making cash the default puts the burden of proof on each trade.

**Alternatives considered.**
- *Fault-only pauses (original):* trades whenever nothing is broken. Rejected.
- *ML-only regime filter:* less explainable, and fails silently when the model drifts. Rejected as the sole gate; ML may contribute one input.

**Consequences.** There will be fewer trades, by design. The dashboard shows a "Not trading because…" panel so that an idle bot is visibly deliberate. The thresholds are provisional and will be calibrated in backtests.
