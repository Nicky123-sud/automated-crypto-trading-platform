# 6. Risk and failure register

**Status: PROPOSAL.** Complements [THREAT_MODEL.md](../../security/THREAT_MODEL.md) and ADR-007. "Built" controls are
on `main` at `41c58aa`; others name the ticket. No control below is a guarantee: each reduces a risk.

Columns: ID · Risk · Prevention · Detection · Response · Recovery · Verification (test or drill) · Ticket.

## Trading and market

| ID | Risk | Prevention | Detection | Response | Recovery | Verification | Ticket |
|---|---|---|---|---|---|---|---|
| R-T1 | Strategy has no real edge | G1, G2 on 3+ years with doubled costs; DSR; G3 paper run | Verdicts; paper vs backtest | No activation | New candidate | G1/G2/G3 reports | #223, #52, #54, #93 |
| R-T2 | Overfitting, look-ahead | Causal indicators, warm-up, walk-forward, DSR | Leakage tests | Reject candidate | Re-research | Look-ahead tests | #51, #75 |
| R-T3 | Gap through a limit stop | Exchange-side `stop_loss_limit` with a gap (ADR-010); 0.5% sizing; floor | Fill vs stop slippage | Alert; hold behind stops (A53) | Reconcile, review | M19 probe; S4-15 drill | #69, #12, #73 |
| R-T4 | Regime change | Regime gate; strategy pause after 2% or 5 losses (P11) | Drift and regime monitors | Pause strategy | Owner review | Gate tests | #64, #81, #82 |
| R-T5 | Thin liquidity, wide spread | Edge >= 1.5 x round-trip cost; pairs limited to 3 | Spread in gate | Refuse | — | Gate tests | #64 |

## Financial and accounting

| ID | Risk | Prevention | Detection | Response | Recovery | Verification | Ticket |
|---|---|---|---|---|---|---|---|
| R-F1 | Float or rounding error | Decimal only; no-float checker in CI; round down | CI | Block merge | — | `tradecore.nofloat` | built |
| R-F2 | Double-counted fee or fill | Unique exchange trade id; `included_in_pnl` flag | Reconciliation | L2 | Reversal rows | T-09, #219 fills tests | #71, #68 |
| R-F3 | Allocating unrealised or unrecovered profit | Realised only; high-water mark; core-capital-first | Run inputs stored | Skip run | — | T-02, T-03, T-05 | #71 |
| R-F4 | Allocated money traded anyway | `E_elig = E - O` for sizing | Sizing tests | — | — | T-10 | #62, #71 |
| R-F5 | Sweep amount wrong or not done | Instruction only; owner confirms actual amount | Difference shown; reconcile | L2 on mismatch | Adjustment row | T-12, reconcile tests | #71, #70 |
| R-F6 | Automatic transfer or withdrawal | No permission on any key; no endpoint | Keycheck | Refuse key | — | Keycheck tests | built, #111 |
| R-F7 | Capital raised automatically | C0 changes only through S9-01; allocation never touches C0 | Audit | Refuse | — | T-11 | #105 |
| R-F8 | Daily loss wrongly triggered by a sweep | Sweep treated as transfer | — | — | — | T-12 | #71 |

## Execution

| ID | Risk | Prevention | Detection | Response | Recovery | Verification | Ticket |
|---|---|---|---|---|---|---|---|
| R-E1 | Two components place orders | ADR-014: Freqtrade only places | Import-boundary test | Block merge | — | Boundary test | #68 |
| R-E2 | Risk callback fails open | Explicit approval only; timeout refuses; stake from approval | Adversarial tests | Refuse | — | S4-09, S4-14 | #67, #72 |
| R-E3 | Duplicate order on retry | Deterministic client ids; lookup before every send | Lifecycle tests | No resend | Reconcile | #219 tests | #68 |
| R-E4 | Outcome unknown after send | Lookup; never retry blindly; expire unsent rows (R1) | `new` rows | Reconcile | — | #219 tests | #68 |
| R-E5 | Halt set but entry sent | Halt checked in risk and again just before send | Tests | Refuse | Cancel entries | TD-21 | #217 |
| R-E6 | Failed protective exit | Never automatic market sell (A53); stops kept | Alert | Owner decides | — | S4-08 tests | #66 |
| R-E7 | Rate limit or ban | Weight tracking, Retry-After, breaker | Breaker event | L1 | Cool-down | #219 tests | #68 |

## Operational

| ID | Risk | Prevention | Detection | Response | Recovery | Verification | Ticket |
|---|---|---|---|---|---|---|---|
| R-O1 | Engine crash or silent engine | Supervision; heartbeats | Watchdog | L2 | Reconcile before resume | Watchdog drills | #88 to #90 |
| R-O2 | Restart mid-order | Commit before send; reconcile at start | Start-up reconcile | Entries blocked until clean | — | #219 restart test | #68, #70 |
| R-O3 | Missing start-of-day snapshot | Snapshot job near 00:00 UTC | `start_of_day_unknown` | Entries refused | Next snapshot | S4-05 tests | built |
| R-O4 | Exchange outage | Unknown equity refuses entries | Breaker, stale marks | L1 / L2 | Reconcile | Chaos suite | #94 |
| R-O5 | Database outage | Risk refuses on read failure (`*_unknown`) | Health | Entries refused; exits via exchange stops | Restore | Restore drill | #85, #94 |
| R-O6 | Owner unavailable during an incident | L2 holds until owner; stops rest on exchange | Alerts | Hold | Runbook | Drill | #86, #92 |

## Security

| ID | Risk | Prevention | Detection | Response | Recovery | Verification | Ticket |
|---|---|---|---|---|---|---|---|
| R-S1 | Key theft | Trade-only, IP-locked, no withdrawal; encrypted at rest; vault separate (ADR-002) | Unknown orders in reconcile | L2; revoke key | Key ceremony | Pen test | #111, #99, #102 |
| R-S2 | Account takeover | Password + TOTP + WebAuthn step-up; lockout | Audit, devices | Lock | Reset | Auth tests | built, #221 |
| R-S3 | Cross-account leak | Forced RLS; isolation tests | Tests | Block merge | — | `test_isolation.py` | built |
| R-S4 | Secret in a public repo | gitleaks, push protection, governance check | CI | Rotate | — | CI | built |
| R-S5 | Vulnerable dependency or image | pip-audit, Trivy, pinned locks | CI | Patch | — | CI | #183, #188 |
| R-S6 | Production host or key used by mistake | Testnet host allowlist in code, config and DB; no production key exists | Tests | Refuse | — | #219 host tests | #68 |

## Infrastructure and data

| ID | Risk | Prevention | Detection | Response | Recovery | Verification | Ticket |
|---|---|---|---|---|---|---|---|
| R-I1 | Uncontrolled cloud cost | No `terraform apply` without approval | Budget alerts | Stop | — | P12 | #83 |
| R-I2 | Data loss | Encrypted backups (NFR-07) | Restore drill | Restore | — | Drill | #85 |
| R-I3 | Bad or missing candles | Downloader checks; gap detection | Gate | Refuse pair | Re-download | Data tests | #64 |
| R-I4 | Clock skew | NTP; UTC everywhere (A44) | Exchange timestamp check | Refuse | — | — | NFR-05 |

## Legal and business

| ID | Risk | Prevention | Response | Ticket |
|---|---|---|---|---|
| R-L1 | Regulated activity (Kenya VASP), data protection | Non-custodial model; other users testnet only until O5, O22 | Legal opinion before real money | #101, O22 |
| R-L2 | Investors expect guaranteed returns | Investor text states no guarantee (doc 10) | Correct any claim | — |
