# 0. Evidence-based project assessment (10 Dec 2026)

**Status: PROPOSAL** (Claude Web). Evidence base: `main` at `41c58aa` (all 10 CI checks green on that commit,
VERIFIED through the check-runs API), [progress-register.md](../../progress-register.md),
[decision-register.md](../../decision-register.md), [BACKLOG.md](../../roadmap/BACKLOG.md), the 13 ADRs, the 76 open
issues and the 10 open pull requests, read on 10 Dec 2026 at about 21:00 UTC.

## 1. What AfrikaFX currently is

A **pre-trading platform under construction**, not a trading bot yet. It is a private, invite-only, multi-user,
non-custodial spot platform (A27, ADR-012) whose security, identity, research and risk-control foundations are
built and tested, while the parts that turn a signal into a risk-approved order do not exist on `main` yet.

- **Nothing can trade, even in dry-run.** The risk service refuses every entry with `not_implemented`
  (`risk/src/riskengine/pipeline.py`, line 155: `decide` returns `not_implemented` after the halt, day and capital
  checks pass). VERIFIED. S4-04 (#62) replaces that.
- Freqtrade runs in dry-run only, and outside backtesting its strategies use `RefuseAllRiskClient`
  (`engine/strategy/risk_client.py`). VERIFIED.
- No order has been placed by the platform on any venue. The M19 testnet probe is not authorised yet (#12, PR #206).

## 2. What the repository actually contains (VERIFIED by listing `main`)

| Area | Code on `main` | Tests and evidence |
|---|---|---|
| `api/` (FastAPI) | auth (password, TOTP, WebAuthn step-up, sessions, devices), RBAC, admin and invitations, crypto-shredding, per-account testnet keys, audit hash chain, halt API, capital API (`/capital/starting`, `/capital/ratchet`), strategy configuration API, public market relay | `api/tests` (19 top-level files plus subfolders); `tradeapi` 96.29% coverage in CI at `732f5f0` (progress register) |
| `risk/` (separate service, ADR-003) | caller authentication, persistent halt, equity and start-of-day snapshots, capital floor with the upward-only ratchet (A45), daily loss and L1 pause (S4-05); the pipeline refuses everything else | `riskengine` 99.24% in CI at `732f5f0` (gate 80%) |
| `libs/tradecore/` | Decimal money, sizing (`size_long_position`), metrics (Sharpe, Sortino, CAGR, drawdown), risk config, no-float checker, keycheck | 99.09% in CI (gate 95%) |
| `engine/` | strategy base `TradeSignalStrategy` with the fail-closed stop rules (#122, TD-04), `TrendEmaRsi` candidate (S3-06), public market feed to Redis with stale flags, order-book and trade recorder, candle downloader, keycheck, dry-run guard | engine tests plus container tests in the pinned Freqtrade image |
| `backtest/` | runner, cost and fill realism, baselines, doubled costs, walk-forward, deflated Sharpe, Monte Carlo, research regime labels, Freqtrade job, private research store | `backtest` 98.76% in CI (gate 95%) |
| `db/` | migrations 0001 to 0016 (one head), forced RLS on every per-account table, cross-account isolation tests | `database` CI job |
| `web/` (Next.js) | login, logout, shell, Overview (prices, candle chart, labelled values) | Vitest in CI; Playwright, Trivy and ZAP held in PR #181 |
| `infra/` | local compose stack; S3 Terraform module validated, never applied (A58) | `stack` and `terraform` CI jobs |

## 3. Implemented and verified

Phase 1 groundwork; S2-01 to S2-06, S2-09, S2-10, S2-13a, S2-14a, TD-07, TD-11; S3-01, S3-04, S3-05, S3-06,
S3-09a, S3-10; S4-02, TD-17, S4-07a, S4-03, S4-05 (merged PRs listed in the progress register; latest
`c9a1e39` S4-05, `6a69693` S2-10, `41c58aa` S3-06). "Verified" here means merged with green CI and reviewed;
it does **not** mean a gate has passed: **G1, G2 and G3 are all Awaiting**, and no strategy has a verdict.

## 4. Incomplete (code exists, scope not finished)

- Risk pipeline: S4-04 sizing, exposure caps and stop validation missing; S4-06 permission gate missing.
- Order lifecycle S4-10 (#68): PR #219, **changes required** (R1 to R4 from the 10 Dec review).
- Risk-service hardening TD-18/19/20: PR #225 open. G1 evaluator S3-12: PR #226. Range candidate S3-08: PR #227.
- S2-11 web CI and DAST (PR #181, held); S2-05b hardware-key screens (#221); S2-13b and S2-14b screens.
- `capital_ledger` table exists since migration 0001 (entry types `deposit`, `withdrawal`, `realised_pnl`, `fee`,
  `sweep_instruction`, `sweep_confirmed`, `reconciliation_adjustment`, `reversal`), but **nothing writes to it**.

## 5. Missing (no code on `main`)

Freqtrade-to-risk-service client (S4-09 #67); exchange-side stops (S4-11 #69); reconciler (S4-12 #70); L3 exit
ladder (S4-08 #66); positions view and position P&L; capital ledger postings and the allocation job (S4-13 #71);
the whole profit-allocation policy (new, see section 8); watchdog (S6-06 to S6-08); alerts and Telegram (S6-04);
deployment (S6-02); backups (S6-03); ML (Phase 5, #74 to #82); live regime detector (S5-09 #82); performance and
capital-allocation reports beyond the research metrics (S7-05 #97 covers the monthly report only).

## 6. Needs correction

| # | Finding | Evidence | Fix |
|---|---|---|---|
| C-1 | **Two order-submission paths are being built.** Freqtrade places orders through its own CCXT layer (ADR-001), and PR #219 adds a second signed client (`engine/execution/client.py`: place, cancel, amend) that S4-07b and S4-08 will use on the same account | PR #219 description; S4-08 spec step 2; ADR-001 | Decide [ADR-014](../../adr/ADR-014-single-order-submission-authority.md) (Provisional) before #219 merges: Freqtrade is the only order-placing authority; the platform client is read, reconcile and cancel-only |
| C-2 | The status table of the progress register is stale: it says migrations 0001 to 0013 and "A59 is a proposal" | progress-register.md section 1 versus `db/migrations/versions` (0016 is the head) | Refresh in the next backlog sync (PR #224 or batch 10 step 0) |
| C-3 | The profit model in the repository is a **two-way** split with one ratio (O1, FR-26, S4-13); the owner's new requirement is a **three-way** policy (reinvest, reserve, withdrawal) | decision-register.md O1; S4-13 spec | Refine S4-13 to the policy in [05](05-accounting-and-profit-allocation.md); O1 is superseded in scope (PD-1) |
| C-4 | S4-13 says the split is computed from realised profit "since last sweep" with no loss carry-forward, so a loss after a sweep could be followed by an allocation before it is recovered | S4-13 technical requirements | Use the realised high-water mark rule in 05, section 5 |
| C-5 | Requirements still carry the SDLC numbers (FR-21 "at most 1%", FR-22 "e.g. 3%") | requirements-mapping.md | Already overridden by the approved 0.5% / 2% / 10%; label the FR rows "superseded by A-limits" in the next docs sync |
| C-6 | "CCXT" is listed as a stack component, but the platform has **no direct CCXT dependency**: CCXT is used only inside Freqtrade, and PR #219 uses the standard library | `pyproject.toml` files; PR #219 decision 1 | Record in ADR-014 that CCXT is reached only through Freqtrade |
| C-8 | FINANCIAL_SAFETY_SPEC.md section 1 still shows O12, O10 and O4 as Open and the floor and daily checks as "not built"; they were decided (A44, A45, A53) and built (S4-03, S4-05) | `docs/architecture/FINANCIAL_SAFETY_SPEC.md`; decision register | Refresh in the next docs sync |
| C-9 | S4-11 acceptance still says "cancel-and-replace during L3 works", but S4-08 (after A53) says "never cancel a stop as part of L3" | S4-11 spec line 45; S4-08 step 3 | Amend S4-11 to "the stop survives L3 untouched" |
| C-7 | Sizing uses account equity; once reserve and withdrawal allocations exist, money already allocated away (but not yet swept) would still be sized as trading capital | `tradecore/sizing.py`; S4-03 equity | Sizing base = eligible trading equity (05, section 7) |

## 7. Does the architecture support the complete investor objective?

**Mostly yes, with three gaps.** The layering (strategies emit signals, a separate deterministic risk service
approves, one execution engine places, a reconciler compares with the exchange, an append-only ledger records,
a watchdog on separate infrastructure can halt) is sound and is already the approved design (ADR-001, -003, -004,
-007, -008, -011, -012). The gaps: (1) the execution-authority ambiguity (C-1); (2) no position and P&L service
between fills and the ledger; (3) no allocation policy. "Without losing the core capital" can only mean the
**capital floor and drawdown controls** (floor = C0 x 0.90, optional upward ratchet, 2% daily pause), never a
guarantee: a gap through a limit stop, an exchange failure or a venue insolvency can still lose money (06).

## 8. Are financial accounting and profit allocation adequately designed?

**No, not yet.** The ledger table and the floor exist; postings, position accounting, realised/unrealised P&L,
fee attribution, loss carry-forward, the three-way allocation and its reconciliation are specified only at
ticket-outline level (S4-13) or not at all. Deliverable [05](05-accounting-and-profit-allocation.md) supplies the
specification. The allocation is **accounting only**: no automatic withdrawal or transfer, ever (ADR-002, A8).

## 9. Are the risk engine and execution engine sufficiently independent?

**Yes for the design, not yet proven in code.** The risk service is a separate process with caller
authentication (TD-17), its own persistent halt and Decimal checks; strategies cannot place orders; the base
class refuses anything that is not exactly an approved `RiskDecision`. Not yet proven: the Freqtrade risk client
(S4-09) that makes every entry path call the service and stake from the approval, the halt re-check immediately
before send (TD-21 #217), and the single-authority rule (C-1). External review (A7, O7) is still required.

## 10. Highest-priority remaining work

1. Decide ADR-014 and fix PR #219 (R1 to R4) accordingly. 2. S4-04 Part A (#62) so the pipeline can approve.
3. S4-09 (#67) with TD-21. 4. S4-11 exchange stops (needs the M19 probe, #12). 5. S4-12 reconciler (#70).
6. S4-13 ledger refined to 05 (#71). 7. G1/G2 verdicts on S3-06 and S3-08 (needs candles and the calibration
file). 8. Watchdog and deployment (S6), which need P12 spend approval. Details in [08](08-roadmap.md).

## 11. Existing tickets and PRs that already cover the requirements

See the "Existing ticket" column of [04](04-capability-matrix.md). No new ticket is proposed where one exists.
No new issue is proposed (the owner wants the count down): the three gaps become **Parts** of existing issues:
a position and P&L read model as **S4-12 Part C** (#70), the allocation policy and eligible trading equity as
**S4-13 Part B** (#71), and live performance and allocation reports as an extension of **S7-05** (#97). Details in 08.

## 12. Unresolved owner decisions

| ID | Decision | Recommendation |
|---|---|---|
| **PD-1** | Replace the two-way split (O1) by a three-way allocation policy; adopt 50 / 30 / 20 as the first policy | OWNER DECISION REQUIRED, plus investor approval. Claude makes no recommendation on the percentages (financial choice); recommends adopting the policy *structure* |
| **PD-2** | ADR-014 single order-submission authority | Approve: Freqtrade places; platform client reads, reconciles, cancels |
| **PD-3** | Where the reserve sits: swept to the vault with the withdrawal share, or left in the sub-account but excluded from sizing | Swept to the vault (ADR-002: exchange-enforced separation) |
| **PD-4** | Allocation period | Weekly, Monday 00:00 UTC, same clock as O12 |
| **PD-5** | Does reinvestment ever raise C0 (and so the floor)? | Never automatically; only through S9-01 (owner-only capital change) |
| **PD-6** | Allocation while halted, below the realised high-water mark or with an unclean reconciliation | No allocation in any of those states |
| **PD-7** | Exposure-cap values (S4-04, S4-06, S4-09) | Owner sets; Part A refuses with `exposure_caps_not_configured` |
| **PD-8** | Demo strategy source D-A (demo critical path) | As recommended in the demo plan |
| **PD-9** | Record the owner's 10 Dec A59 approval (PR #205) | Merge #205 |
| Existing | O22 legal and data protection; O5 Kenya VASP opinion; O7 reviewer; O8 pen test; O11 G3 tolerances; O3 capital; O9 tax; P12 hosting spend; M19 probe authorisation (#12, PR #206); DSR threshold | Unchanged; see the register's owner decision queue |

## 13. Next implementation instructions for Claude Code

[09-claude-code-prompt.md](09-claude-code-prompt.md). In short: finish batches 9 to 11 as already issued; the
only new instruction is a docs-only sync that refines S4-13 to the allocation spec and records ADR-014 as
Provisional, plus the #219 boundary change once the owner decides PD-2. No rewrite, no new trading code path.
