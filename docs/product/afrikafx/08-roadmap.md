# 8. Prioritised implementation roadmap and ticket reconciliation

**Status: PROPOSAL.** It keeps the approved Phase 0 to 9, Sprint 1 to 9 and G1 to G3 structure and the batch
prompts already issued (batches 9, 10 and 11, 10 Dec 2026). Every item maps to an existing issue; the only
additions are **Parts** of existing issues. Nothing here marks a ticket READY (Claude Web does that, per ticket,
under A38 and A59). Dates are the estimates of the demo critical path (10 Dec 2026), not commitments.

## 8.1 Now: decisions that unblock the most (owner)

| Order | Decision | Unblocks |
|---|---|---|
| 1 | PD-2: approve ADR-014 (one order authority) | PR #219 merge (S4-10), S4-07b, S4-08 |
| 2 | PD-7: exposure-cap values | S4-04 Part B, S4-06, S4-09 approving real sizes |
| 3 | M19 probe authorisation (PR #206, #12) | S4-11 exchange stops, ADR-010 to Approved |
| 4 | PD-9: merge #205 (A59) | Pace rules recorded in the repository |
| 5 | Private calibration file and candle backfill | G1 and G2 verdicts on #52 and #54 |
| 6 | PD-1, PD-3 to PD-6 (allocation) | S4-13 refined (#71) |
| 7 | O7, O8, O5, O22, P12, O11 (long lead) | Phases 6 to 8 |

## 8.2 Wave 1, Phase 4 safety core (critical, individual "merge N"), in dependency order

| # | Ticket | Issue | State | Depends on | Acceptance (summary) |
|---|---|---|---|---|---|
| 1 | S4-10 order lifecycle, R1 to R4 fixed, ADR-014 boundary | #68 / PR #219 | Changes required | PD-2 | #219 tests + import-boundary test |
| 2 | TD-18/19/20 risk-service hardening | #214 to #216 / PR #225 | In review | — | PR tests |
| 3 | S4-04 Part A pre-trade checks without cap values | #62 | Batch 10 A2 | #225 | Refuses `exposure_caps_not_configured`; sizing on `E_elig` input ready |
| 4 | S4-07b cancel entry orders on halt (cancel only, ADR-014) | to publish (batch 10 step 0) | Batch 10 A3 | #219 | Stops never cancelled |
| 5 | S4-12 Part A reconciler | #70 | Batch 11 A1 | #219 | Start, 60 s, every fill; unexplained = L2 |
| 6 | S4-09 risk client with TD-21 | #67 (+#217, grouping G1) | Batch 11 A2 | S4-04a, #225 | Timeout refuses; stake from approval |
| 7 | S4-06 permission gate | #64 | Batch 11 A3 | S4-04a, S3-09a | Every refusal has text |
| 8 | S4-11 exchange stops | #69 | Blocked | M19 run | Stop rests on exchange per entry |
| 9 | S4-08 L3 ladder | #66 | After S4-12 | S4-07b | No automatic sell (A53) |
| 10 | S4-12 Part C position read model (**proposed Part**) | #70 | Spec to write | #219 | Average cost, realised and unrealised P&L known answers |
| 11 | S4-13 ledger postings (Part A) and allocation policy with eligible equity (**Part B, proposed**) | #71 | Spec to refine to doc 05 | S4-12, PD-1 for Part B | T-01 to T-14 |
| 12 | S4-14 adversarial suite, S4-15 kill-switch drill | #72, #73 | Later | all above; drill authorisation | Drill report |

## 8.3 Wave 2, research and dashboard (non-critical except where marked)

S3-12 G1 evaluator (#223, PR #226); S3-08 range candidate (#54, PR #227); S3-11 Part A gate-report API (#57);
S5-09 Part A regime classifier (#82); TD-23 to TD-26 (PR #228); TD-27 (PR #229); S4-16 orders and fills view (to
publish, batch 10/11); S6-10 Part A local demo runbook (#92); S2-05b hardware-key screens (#221, after #181);
S2-12 threat model (#46). Allocation and capital screens follow S4-13 Part B.

## 8.4 Milestones

| Milestone | Content | Estimate (demo plan) | Gate |
|---|---|---|---|
| M1a owner-led testnet/paper demo | Waves 1 to 2 items 1 to 8, demo runbook | 23 Dec 2026 earliest; early Jan realistic | none passed; labelled testnet/simulated |
| M1b hosted invite-only testnet demo | S6-01 to S6-04, S2-13b, S2-14b | Jan 2027 | P12 spend approval |
| G1, G2 | Verdicts on #52, #54 | from 18 Dec if data ready; may fail | owner sign-off |
| Phase 4 complete | items 9 to 12 | Jan 2027 | — |
| Phase 5 ML | #74 to #82 (veto only) | after G2 | S5-01 dependency approval |
| Phase 6 deploy, watchdog, paper | #83 to #92 | from Jan 2027 | P12 |
| G3 | 4+ weeks paper, reviews, pen test, calibration | Feb 2027 earliest | owner sign-off |
| Phase 8 small owner-only pilot | #101 to #104 | March 2027 earliest; Apr to May realistic | legal, owner's separate written approval |
| Other users on real money | — | not datable | O22, O5, pilot review |

## 8.5 Ticket reconciliation (owner's domains to issues)

A market data: #41, #64 (stale gate). B analysis: inside strategy tickets #52, #54; #82. C strategies: #52, #54,
#53 (C6 decision), #55, #64. D research and ML: #57, #223, #74 to #82, #106. E validation: #62, #64, #215.
F risk: #62, #64, #66, #217, TD-20 #216, S4-07b. G execution: #67, #68, #69, #72. H positions: #69, #70 (Part C).
I capital: #70, #71. J allocation: #71 (Part B), #105. K operations: #84 to #92, #94. L analytics: #93, #97
(extended). M security: #46, #95, #96, #98, #99, #102, #110, #111, #127, #183, #184, #188, #221, #222.
N dashboard: #208 to #211, S4-16, #57, #64 panel, #71 screens.

## 8.6 Blockers

Owner inputs (calibration file, cap values, M19 authorisation, laptop checks #41, #43, #127, #29, #2, #11);
critical-PR review throughput (about 11 critical PRs on the M1a path); spend approval (P12); external engagements
(O7, O8); legal (O5, O9, O22).
