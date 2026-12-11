# ADR-014 One order-submission authority per account

**Status:** **Approved**, 11 Dec 2026 (decision A60, the owner's "approve PD-2"; decision register P17 resolved). Proposed
10 Dec 2026 by Claude Web in the AfrikaFX assessment ([00-assessment.md](../product/afrikafx/00-assessment.md),
finding C-1). PR #219 (S4-10) adds the boundary below (the A0 change) before it merges. It refines ADR-001; it
reverses nothing. Approval of this ADR authorises no merge, no testnet order run and no live trading.

**Context.** ADR-001 makes Freqtrade the execution engine; Freqtrade places orders through its built-in CCXT layer.
PR #219 (S4-10, unmerged) adds a second signed Binance testnet client in `engine/execution/` with `place`,
`cancel`, `amend` and lookups, and S4-07b (cancel entries on halt) and S4-08 (L3 ladder) plan to use it. Two
components able to place orders on one account would allow duplicate entries, an entry that never passed
Freqtrade's `confirm_trade_entry` (and therefore the risk service), cancels the other side does not expect, and
reconciliation that cannot attribute an order to its intent. The platform has no direct CCXT dependency today.

**Decision.**
1. **Freqtrade is the only component that places or amends orders** on a trading account: entries, exits and
   exchange-side stops (ADR-010, S4-11). Every entry passes `confirm_trade_entry` and the risk service (S4-09).
2. The platform client in `engine/execution/` may **read** (orders, fills, balances, lookups by client id),
   **reconcile** (S4-12) and **cancel entry orders** while a halt is set (S4-07b, S4-08 step 2). It never cancels a
   protective stop (A53) and never places an order from any service.
3. `place` and `amend` in `engine/execution/` stay available only to the owner-authorised testnet probe (M19, CO-8)
   and the `testnet_orders` tests. An import-boundary test proves no module under `risk/`, `api/`, `engine/strategy`
   or any service entry point can reach them.
4. CCXT is used only inside Freqtrade. Adding CCXT, or any other order library, as a direct dependency needs a new
   ADR and the owner's approval.
5. When the platform cancels an order Freqtrade placed, the halt is already persistent, so Freqtrade cannot replace
   it (risk refusal plus TD-21 re-check); Freqtrade observes the cancellation on its next order refresh and the
   reconciler records both sides. This behaviour is tested in the pinned Freqtrade image (INFERRED from Freqtrade's
   order handling; to be VERIFIED by a container test in S4-07b).

**Rationale.** One writer makes every order attributable to one approval. Cancel authority outside Freqtrade is
still needed, because the cases that need a cancel most (Freqtrade stuck or down) are the cases where Freqtrade's
own API cannot answer. Cancelling reduces exposure; placing increases it, so only placing is centralised.

**Alternatives considered.**
- *Freqtrade for everything, cancels through its REST API; platform read-only.* Purest, but no cancel when
  Freqtrade is down. Rejected; it remains the normal path while Freqtrade is healthy.
- *Platform's own engine on CCXT or the standard library as the only placer; Freqtrade for signals.* Full control,
  but replaces tested exchange code with new code on the riskiest path. Rejected for v1, as in ADR-001.
- *Both may place, coordinated by locks.* Rejected: two placement paths double the review surface for no benefit.

**Consequences.** PR #219 keeps its client, ids, state machine and reconcile logic; its `place` and `amend` are
fenced to tests and the probe. S4-07b and S4-08 use cancel and reads only. S4-11 must say that L3 leaves stops
untouched (assessment finding C-9). External review (A7, O7) covers the boundary test.
