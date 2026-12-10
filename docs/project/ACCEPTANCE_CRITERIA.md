# Acceptance criteria: gates, phases and the definition of done

Status: gate thresholds G1 and G2 are taken from the SDLC document section 7.3 as amended by the blueprint (A1). G3 tolerances are **Open** (O11). Nothing on this page authorises the next phase; every phase needs the owner's separate written approval.

## 1. Definition of done

Moved to [quality/DEFINITION_OF_DONE.md](../quality/DEFINITION_OF_DONE.md) (ticket, phase and release levels).

## 2. Phase exit criteria

| Phase | Exit criteria | Who decides |
|---|---|---|
| 1 Foundation | All 12 Sprint 1 issues closed with evidence: green CI including every scanner, candle row counts and gap report, 24 h recorder logs, key checker testnet run, ADR-009 and ADR-010 with evidence, Terraform validate and Checkov clean | Owner approves Phase 2 |
| 2 Backend and dashboard | Owner logs in with 2FA and sees live public prices and testnet/dry-run balances on a phone; the permission matrix is tested for every endpoint × role; audit log is append-only and hash-chained; ZAP baseline has no high findings | Owner approves Phase 3 |
| 3 Research and backtesting | At least one strategy passes G1 and G2 under ADR-005 costs and under doubled costs; reports compare against holding cash and buy-and-hold BTC | Owner approves Phase 4 |
| 4 Risk and execution | Risk tests pass with coverage met; boundary tests at 1.99 / 2.00 / 2.01% and at the floor; testnet partial fill, duplicate request and restart-mid-order tests pass; kill-switch drill passes (section 4) | Owner approves Phase 5 |
| 5 ML (conditional) | Walk-forward report shows the filtered strategy beats the unfiltered one out of sample, or ML is formally dropped; rollback drill passes | Owner approves Phase 6 |
| 6 Paper and monitoring | Paper bot runs 24/7 in the cloud in dry-run; alerts arrive within 60 s; emergency stop survives restart and redeploy; watchdog drills pass; restore drill passes | Owner approves Phase 7 |
| 7 System validation | Gate G3 readiness report: 4+ weeks of paper results within O11 tolerances, zero unhandled errors, external review (O7) and pen test (O8) complete with criticals fixed | Owner decides on G3 |
| 8 Small live | Separate owner decision. Requires A7 (security verification, legal opinion, watchdog testing, pen test), O3 capital and O9 tax | Owner only |
| 9 Controlled operation | Separate owner decision after Phase 8 (and G4 if kept, O17) | Owner only |

## 3. Strategy gates (SDLC document section 7.3, amended)

| Gate | Pass criteria | Decides |
|---|---|---|
| G1 Backtest → walk-forward | At least 3 years of data, including the 2022 bear market and a sideways period. Profit factor > 1.2 after fees, spread and slippage (ADR-005 model). Still profitable with costs doubled. Maximum drawdown below the approved 10%. 100+ trades. Full metric set reported; win rate never shown alone. | Developer, recorded; owner sees the report |
| G2 Walk-forward → paper | At least 5 rolling in-sample/out-of-sample windows. Profitable in most out-of-sample windows. Stable parameters. Deflated Sharpe ratio reported (no pass/fail threshold until validated on real data; owner, 10 Dec 2026). Monte Carlo 95th-percentile drawdown (10,000 bootstrap resamples of trade order) within the limit. | Developer, recorded; owner sees the report |
| G3 Paper → small live | 4+ weeks of paper trading. Results within the O11 tolerance of backtest (proposal: net return within 30%, slippage within 2× the model). Zero unhandled errors. Kill-switch and watchdog drills passed. External review and pen test complete. Legal opinion received. | **Owner signs** |
| G4 Small live → scale (**pending owner decision O17**: keep as the Phase 8 to 9 gate, or fold into Phase 9 acceptance) | 4+ weeks live with small capital; slippage and fees as modelled; limits behaved as designed | **Owner signs** |

Passing a gate lowers risk; it does not guarantee future profit. Paper-trading success is never permission for live trading.

## 4. Kill-switch drill pass criteria (testnet, ADR-007)

- Halt written within 5 s of the trigger.
- Every open entry order cancelled within 10 s.
- The O4 rule applied within 90 s.
- First alert delivered within 60 s.
- Scenarios: crash feed, frozen exchange, partial fills, limit exits that never fill.
- The halt survives an engine restart and a redeploy. Only the Owner, with step-up authentication, can clear it.

## 5. Watchdog drill pass criteria (Phase 6, ADR-004)

The watchdog must detect and halt within the following times. In none of the scenarios may it place or increase a position.

| Scenario | Detect and halt within |
|---|---|
| Engine killed mid-trade (silent engine) | 2 min |
| Frozen price feed | 30 s stale threshold plus one watchdog cycle |
| Order with no matching approval record | One watchdog cycle |
| Exchange balance differs from the ledger | One watchdog cycle |
| Loss rate abnormal, or equity near the floor | One watchdog cycle |
