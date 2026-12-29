# Architecture decision records

All records are **Provisional**. They are my recommendations, and none becomes Approved until you say so. None of them changes an Approved decision: the risk limits (0.5%, 10%, 2%), the user model (A27: multiple users, non-custodial) and the no-live-trading restriction are inputs to every record, not outputs. Each record uses the same six parts: status, context, decision, rationale, alternatives considered and consequences.

## Index

| ADR | Title | Status | Register | Owner approval needed by | Notes |
|---|---|---|---|---|---|
| [ADR-001](ADR-001-freqtrade-execution-engine.md) | Freqtrade as the execution engine | Provisional | P3 | Sprint 4 start | Must be read with ADR-009 |
| [ADR-002](ADR-002-vault-physical-separation.md) | Physical separation of protected profits | Provisional | P4 | Sprint 4 | Split ratio stays Open (O1) |
| [ADR-003](ADR-003-risk-engine-separate-service.md) | Risk engine as a separate, fail-closed service | Provisional | P5 | Sprint 4 start | |
| [ADR-004](ADR-004-watchdog-authority.md) | Watchdog authority, per exchange | Provisional | P6 | Sprint 6 | Depends on O2 |
| [ADR-005](ADR-005-backtest-realism-layer.md) | Execution-realism layer for backtesting | Provisional | P7 | Sprint 3 start | |
| [ADR-006](ADR-006-grid-dropped-v1.md) | Grid strategy dropped from v1 | Provisional, but the decision itself is **Approved (A14)** | P8, A14 | Done | Grid must not be reintroduced |
| [ADR-007](ADR-007-staged-kill-switch.md) | Staged kill switch | Provisional | P9 | Sprint 4 start | Exit rule O4 |
| [ADR-008](ADR-008-cash-default-permission-gate.md) | Cash is the default state (permission gate) | Provisional | P11 | Sprint 4 start | |
| [ADR-009](ADR-009-freqtrade-entry-paths.md) | Freqtrade entry paths and the risk callback (M18) | Provisional, evidenced | P3 | Sprint 4 start | **Critical pre-live hazard:** the callback fails open, and three entry paths bypass it. Mitigations S4-09; CI trace guards upgrades |
| [ADR-012](ADR-012-multi-user-non-custodial.md) | Multiple users, each trading their own exchange account (non-custodial) | Direction **Approved (A27)**; details Provisional until merged | A27, O21 | Phase 2 (now) | Supersedes A10's single-user scope |
| [ADR-013](ADR-013-bnb-usdt-third-pair.md) | BNB/USDT as a third trading pair | Direction **Approved (A30)**; details Provisional until merged | A30, A13, O23 | Now | Each pair passes G1/G2 on its own |
| [ADR-010](ADR-010-testnet-stop-orders.md) | Exchange-side stop orders on Binance spot (M19) | Provisional, partly evidenced | P3 | Sprint 4 | Evidence item 2 via CO-4; item 3 needs O18 |
| [ADR-011](ADR-011-source-of-truth.md) | Exchange as source of truth; reconciliation model (rules R1 to R7) | Provisional | A41 | Sprint 4 start (S4-02 onward cite it) | Reconciler S4-12 tests every rule |
| [ADR-014](ADR-014-single-order-submission-authority.md) | One order-submission authority per account (Freqtrade places; the platform client reads, reconciles and cancels entries) | Approved (A60, 11 Dec 2026) | P17 | Resolved; A0 boundary goes into PR #219 | Refines ADR-001; proposed in the AfrikaFX assessment |
| [ADR-015](ADR-015-capped-dca-dropped-v1.md) | Capped DCA dropped from v1 | Approved (A64, 24 Dec 2026) | A64, C6 | Done | DCA needs a new ADR to return |
| [ADR-016](ADR-016-exposure-caps.md) | Exposure caps: 30% per pair, 60% in total, practice and testnet accounts | Direction **Approved (A72)**; details Provisional until merged | A72 | Now | On top of A3, A4 and A5, which are unchanged |
| [ADR-017](ADR-017-practice-account-books.md) | The practice account keeps its own books; Freqtrade reports fills to them | **Approved (A72)**; details merged (#341, #346, #367, #379) | A72 | Now | Resolves S4-20 (#325); refines ADR-011 R7 |
| [ADR-018](ADR-018-approved-configuration-to-the-bot.md) | The bot gets its approved configuration from the risk service; a launcher starts it, in cash when nothing is approved | Provisional until merged | A15, A32 | Now | S4-23 (#328) |
| [ADR-019](ADR-019-permission-gate-inputs.md) | One trusted source and one age limit for each input of the permission gate | Provisional until merged | P11, P18 | Before S4-28 step 2 | Eight questions for the owner stay open in it; no threshold |
| [ADR-021](ADR-021-public-applications.md) | Anyone may apply for an account; the platform owner decides about each one; off by default | Direction **Approved (A86)**; details Provisional until merged | A27, A86 | Before S2-28 step 2 | Amends ADR-012 point 7. Going live needs a separate approval |

Planned:
- the ML stack ADR (S5-01);
- the exposure-cap ADR (S4-04 Part B, A68).

A new ADR takes the next number, starts as Provisional, and gets a row in this index and in the decision register in the same PR. An ADR is never edited to reverse its decision silently: a change is a new ADR that supersedes the old one.
