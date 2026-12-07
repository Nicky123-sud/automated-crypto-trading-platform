# Complete development roadmap

Status: **Provisional plan** (3 Dec 2026, issue #27). The phase structure is the approved planning basis (A1, GitHub milestones Phase 0–9). Writing this plan authorises nothing: each phase starts only after the owner approves it in writing (A19). Production deployment and live trading are separate owner decisions and never follow automatically from any phase.

## 1. Phases at a glance

Each phase is one two-week sprint for one part-time owner plus Claude Code. The estimates are optimistic (Phase 0 report, section C5). Re-baseline them after Phase 1 using measured velocity. A failed gate moves the dates, not the standard.

| Phase | Plan | Objective | Key requirements | Exit gate | Issues |
|---|---|---|---|---|---|
| 0 | (done) | Governance, plan approval | A1–A24 | Owner approval (A19) | PR #1 |
| 1 | [PHASE_01](phases/PHASE_01_FOUNDATION.md) | Engineering foundation and financial core; public market data | FR-03..06, FR-21 math, FR-31 grants, NEW-3, NEW-5, NEW-6, NFR-10 | Sprint 1 exit evidence | S1-01..S1-13 |
| 2 | [PHASE_02](phases/PHASE_02_BACKEND_DASHBOARD.md) | API with auth, RBAC and audit; live public prices; owner dashboard (read-only) | FR-01, FR-02, FR-05 relay, FR-07, FR-31, NFR-03, NFR-08 | Phase approval | [S2-01..S2-12](issues/phase-02/) |
| 3 | [PHASE_03](phases/PHASE_03_RESEARCH_BACKTESTING.md) | Strategy framework, realism backtester, walk-forward, owner-approved config | FR-10, FR-11, FR-16, FR-17, FR-32, NEW-2 | G1, G2 | [S3-01..S3-11](issues/phase-03/) |
| 4 | [PHASE_04](phases/PHASE_04_RISK_EXECUTION.md) | Independent risk service, permission gate, kill switch, order lifecycle, reconciliation, ledger (testnet) | FR-19..27, NEW-4, NEW-7, NFR-02, NFR-05, NFR-06 | Kill-switch drill | [S4-01..S4-15](issues/phase-04/) |
| 5 | [PHASE_05](phases/PHASE_05_MACHINE_LEARNING.md) | Conditional ML signal filter and regime detector | FR-12..15 | Beats unfiltered strategy out of sample, or dropped | [S5-01..S5-09](issues/phase-05/) |
| 6 | [PHASE_06](phases/PHASE_06_PAPER_MONITORING.md) | Cloud dry-run deployment, alerts, emergency stop, watchdog, backups; paper trading starts | FR-18, FR-28, FR-29, NEW-1, NFR-01, NFR-04, NFR-07, NFR-09 | Watchdog and restore drills | [S6-01..S6-10](issues/phase-06/) |
| 7 | [PHASE_07](phases/PHASE_07_SYSTEM_VALIDATION.md) | Paper continues; calibration; chaos and security hardening; external review and pen test; G3 readiness report | FR-30, NEW-2 calibration, NEW-5, A7, A18 | G3 readiness report (owner decides) | [S7-01..S7-08](issues/phase-07/) |
| 8 | [PHASE_08](phases/PHASE_08_SMALL_LIVE_READINESS.md) | **Separate owner decision.** Preparation for small live capital | A6, A7, O3, O5, O9 | G4 (owner signs; **pending O17**) | [S8-01..S8-04](issues/phase-08/) |
| 9 | [PHASE_09](phases/PHASE_09_CONTROLLED_OPERATION.md) | **Separate owner decision.** Controlled operation, handover, maintenance | O13, FR-14 automation | Owner acceptance | [S9-01..S9-03](issues/phase-09/) |

## 2. Dependency graph

```mermaid
flowchart LR
  P1[Phase 1 Foundation<br/>tradecore, db, CI, data] --> P2[Phase 2 API + dashboard<br/>auth, RBAC, audit, halt API]
  P1 --> P3[Phase 3 Research<br/>strategies, realism backtester]
  P2 --> P4[Phase 4 Risk + execution<br/>risk service, kill switch, ledger]
  P3 --> P4
  P3 -.optional.-> P5[Phase 5 ML filter<br/>ships only if it beats baseline OOS]
  P4 --> P6[Phase 6 Paper + watchdog<br/>cloud dry-run, alerts, drills]
  P5 -.-> P6
  P6 --> P7[Phase 7 Validation<br/>calibration, pen test, external review]
  P7 -->|G3: owner signs| P8[Phase 8 Small live<br/>separate decision]
  P8 -->|G4 if kept, O17: owner signs| P9[Phase 9 Operation<br/>separate decision]
```

**Critical path:** foundation → API (halt and Owner approvals) → risk service → paper trading with watchdog → validation → G3. Nothing reaches real money without the watchdog drills, the external review, the pen test and the legal opinion (A7).

**Why the API comes before the risk service.** The persistent halt, Owner step-up approvals and the audit log are needed by the risk service and the kill switch. Building the API first means the risk service plugs into real authorisation rather than a stub that could be forgotten (blueprint section 6).

## 3. Mapping from the owner's 11-phase directive (3 Dec 2026)

The owner chose to keep the approved phase structure and map the directive onto it. Every item in the directive is covered as follows.

| Directive phase | Covered by | Notes |
|---|---|---|
| 01 Engineering foundation and repository setup | Phase 1 (S1-01..S1-13) | Mostly done; see the progress register. Frontend foundation moves to Phase 2 (S2-09), because Phase 1 has no UI. |
| 02 Exchange integration and market data | Phase 1: S1-08 candles, S1-09 recorder, S1-10 key checker. Phase 2: S2-07 live price relay. Phase 4: S4-10 order client, rate limits and backoff. | Testnet and Kenya access: P1 and O2. GitHub runners get HTTP 451 from the Binance testnet, so testnet steps run on the owner's machine. |
| 03 Independent risk and capital engine | Phase 1: S1-06 sizing math and ceilings. Phase 4: S4-02..S4-09, S4-13 | Service waits for the Phase 2 API (halt, approvals) |
| 04 Order execution and financial ledger | Phase 4: S4-10..S4-13, S4-01 source-of-truth ADR | Testnet only |
| 05 Strategy development and backtesting | Phase 3: S3-01..S3-11 | Grid excluded (A14); DCA constraint C6 |
| 06 Backend API and application services | Phase 2: S2-01..S2-08, S2-12; more endpoints added in Phases 3, 4 and 6 | |
| 07 Frontend trading dashboard | Phase 2: S2-09..S2-11; more views in S3-11, S4-06 ("not trading because"), S6-05 | |
| 08 Machine learning and signal filtering | Phase 5: S5-01..S5-09 | Filter only; never authorises orders |
| 09 Independent watchdog and reliability | Phase 6: S6-06..S6-08. Phase 7: S7-02 chaos suite | The watchdog never opens or increases a position |
| 10 Security hardening and independent review | Continuous from Phase 1 (CI scanners, threat model). Phase 2: S2-12. Phase 4: S4-14. Phase 7: S7-03, S7-04, S7-06, S7-07 | The external reviewer (O7) and pen tester (O8) are owner decisions |
| 11 Testnet validation and release readiness | Phase 4: testnet execution and the kill-switch drill. Phase 6: paper run and watchdog drills. Phase 7: long-running tests, calibration, G3 readiness report | Release readiness ends at a report; nothing goes live automatically |

**No phases were added beyond Phase 9.** Paper trading (Phases 6 and 7) is in the approved plan but was not in the directive's list. It stays, because Gate G3 depends on it.

## 4. Owner decisions by deadline

| Needed before | Decision | Register |
|---|---|---|
| Phase 2 start | Phase 2 approval; machine user (recommended) | A19 pattern, O14 |
| Phase 2 exit | External reviewer named | O7 |
| Phase 3 start | Licence and personal-data position before strategy code is public (decided: A32, A36) | O15, O16 |
| Phase 3 | Final exchange (fee tiers for calibration); capped DCA under ADR-009 | O2, C6 |
| Phase 4 | Split ratio; kill-switch exit rule A or B; floor ratchet; daily reset time zone | O1, O4, O10, O12 |
| Phase 6 start | Hosting budget and `terraform apply` (cloud cost) | P12 |
| Phase 6 | Gate G3 tolerances | O11 |
| Phase 7 | Pen-test provider and budget | O8 |
| Gate G3 | Legal opinion; maintenance procedures | O5, O13 |
| Phase 8 | Starting and small-live capital; tax treatment | O3, O9 |

## 5. Cross-cutting rules for every phase

- One issue and one PR at a time; branch `<type>/<issue>-<slug>`; template complete; CI green before merge.
- The owner merges every PR, in every phase (A23). Claude reviews, tests and recommends approval.
- Every new tool goes in [docs/tooling-inventory.md](../tooling-inventory.md) with owner approval.
- Results, tuned parameters, trained models and real balances never go into this public repository.
- At the end of each phase: write a phase completion report in `docs/reports/`, then stop and wait for approval.

## 6. Status and gates (3 Dec 2026, from the [baseline audit](../reports/BASELINE_AUDIT_2026-12-03.md))

| Phase | State | Approval checkpoint before it starts |
|---|---|---|
| 0 | DONE (PR #1, A19) | Done |
| 1 | IN CLOSEOUT: 8 of 13 tasks done; CO-1 to CO-9 remain ([BACKLOG.md](BACKLOG.md)) | Approved (A19) |
| 2 | APPROVED (A26, 3 Dec 2026); S2-01 READY. Runs alongside the Phase 1 closeout | Approved; O14 (machine user) still recommended |
| 3 | DEVELOPMENT AUTHORISED (A29 research track; A37 for the whole phase, 7 Dec 2026); S3-01 DONE | O2 for calibration; C6 for S3-07; exit G1, G2 |
| 4 | DEVELOPMENT AUTHORISED (A37) | Order-generating testnet runs need separate approval (O18); ADR-001, -003, -007, -009 approved; O1, O4, O10, O12 |
| 5 | DEVELOPMENT AUTHORISED (A37) | G1, G2 evidence for the base strategy |
| 6 | DEVELOPMENT AUTHORISED (A37); spend NOT authorised | P12 spend and `terraform apply` (S6-01); O11 |
| 7 | DEVELOPMENT AUTHORISED (A37) | O7, O8 engaged |
| 8 | DEVELOPMENT AUTHORISED (A37); live steps and real money NOT authorised, **separate decision** | G3 signed; O3, O5, O9; live-start record (S8-03) |
| 9 | DEVELOPMENT AUTHORISED (A37); operation NOT authorised, **separate decision** | Owner decision (G4 if kept, O17); O13 |

| Gate | Where | Criteria | Signs |
|---|---|---|---|
| G1 | End of Phase 3 | [ACCEPTANCE_CRITERIA.md](../project/ACCEPTANCE_CRITERIA.md), section 3: PF > 1.2 after costs, profitable with doubled costs, max drawdown < 10%, 100+ trades, 3+ years of data | Recorded; the owner reviews |
| G2 | End of Phase 3 | 5+ walk-forward windows, profitable in most, stable parameters, deflated Sharpe, Monte Carlo drawdown within the limit | Recorded; the owner reviews |
| G3 | End of Phase 7 | 4+ weeks paper within O11, zero unhandled errors, drills passed, external review, pen test, legal opinion | **Owner** |
| G4 | End of Phase 8 | 4+ weeks small live as modelled. **Place pending O17** | **Owner** |

Estimate: about 16 more two-week sprints at best for one part-time owner. Low confidence; re-baselined in the Phase 1 report (CO-9).

## 7. Issue specifications

The index is in [issues/README.md](issues/README.md), and the state of every ticket is in [BACKLOG.md](BACKLOG.md). Phase 1 specifications live in [docs/sprint-1/issues/](../sprint-1/issues/). Issues for a later phase are published to GitHub only when that phase is approved (owner decision, 3 Dec 2026).
