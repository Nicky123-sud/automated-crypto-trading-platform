# ADR-015 Capped DCA dropped from v1

**Status:** Approved by the owner on 24 Dec 2026, 15:56 UTC ("Drop capped DCA from version 1 (#53)"). Register A64. Resolves conflict C6 and ticket S3-07.

**Context.**
- FR-10 lists capped DCA (buying more of a position as its price falls) among the built-in strategies.
- Freqtrade implements DCA through position adjustment. Those extra orders skip `confirm_trade_entry`, so they would never reach the risk service (ADR-009, path `pos_adjust`). CLAUDE.md forbids any path that bypasses the risk engine.

**Decision.**
1. Version 1 has no DCA strategy, in any form.
2. `position_adjustment_enable` stays false, and the existing guards keep refusing it.
3. FR-10 is met in v1 by the EMA/RSI trend and range mean-reversion candidates (ADR-006).

**Rationale.** It is the simplest option that keeps every entry independently checked. It removes a strategy, not a control.

**Alternatives considered.** DCA as independent entries, each one a separate trade with its own signal, stop and risk approval. Not chosen: it behaves differently from classic DCA, and would need its own G1 and G2 evidence.

**Consequences.**
- S3-07 is DROPPED and #53 closes. No code changes: position adjustment was already disabled and tested.
- Bringing DCA back in a later version needs a new ADR and the owner's approval.
