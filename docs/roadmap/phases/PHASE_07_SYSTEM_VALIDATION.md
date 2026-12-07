# Phase 7: System validation (Sprint 7)

Milestone: "Phase 7: System validation". Status: **Development authorised (A37, 7 Dec 2026).** O7 and O8 must be engaged. The phase ends in a **G3 readiness report**. It does not activate live trading; G3 is the owner's decision.

## 1. Objective
Prove, with independent evidence, that the system behaves as designed over a long run, under failure and under attack, and that paper results match the backtest within the agreed tolerance.

## 2. Scope
- Paper-versus-backtest calibration.
- Long-running reliability and chaos testing.
- Security hardening and threat-model validation.
- Audit-log integrity.
- Monthly report.
- External code review.
- External penetration test.
- G3 readiness report.

## 3. Features
- Calibration report: modelled versus simulated-paper fills, and recorded-book slippage versus the model, with tolerances from O11.
- Chaos suite: kill the engine, Redis or database; network partition to the exchange; clock skew (NTP); disk full; each with an expected outcome.
- Monthly PDF/CSV report that matches the ledger to the cent (FR-30).
- Fixes for findings from the external review and the pen test, tracked to closure.

## 4. Technical architecture
No new services. `tests/chaos/` and `tests/adversarial/` are extended. Report generation lives in `api/reports/`.

## 5. Dependencies
The Phase 6 paper run (at least 4 weeks in total by G3); O7 reviewer and O8 pen-test provider and budget named by the owner; O11 tolerances.

## 6. Required files and components
`tests/chaos/`, `api/reports/`, `docs/reports/` (calibration, chaos, security, G3 readiness), `docs/security/THREAT_MODEL.md` (validated).

## 7. Database changes
Possibly `reports` metadata only. Any change goes through a migration.

## 8. API requirements
`GET /reports/monthly?month=` (Owner/Admin); export as CSV or PDF.

## 9. Security requirements
- Every critical and high finding from review and pen test is fixed or formally accepted by the owner in writing.
- Dependency review: no known exploitable vulnerabilities.
- IAM policy tests; audit-chain verification in CI and nightly.

## 10. Unit tests
Report arithmetic against ledger fixtures (to the cent, Decimal).

## 11. Integration tests
Nightly audit-chain verification; reconciliation over the full paper period.

## 12. End-to-end tests
The full paper period: at least 4 weeks with zero unhandled errors.

## 13. Failure and recovery tests
The chaos suite, with each scenario's expected outcome verified; a second restore drill; a second kill-switch drill on the deployed stack against the testnet.

## 14. Acceptance criteria
The G3 criteria in [ACCEPTANCE_CRITERIA.md](../../project/ACCEPTANCE_CRITERIA.md), all evidenced in the readiness report.

## 15. Deliverables
The calibration report, chaos report, external review report, pen-test report, fix log, and the G3 readiness report.

## 16. Definition of done
All S7 issues closed. The readiness report states plainly which criteria are met and which are not. The owner reads it and decides on G3.

## 17. Issues

| ID | Title |
|---|---|
| [S7-01](../issues/phase-07/S7-01-calibration-report.md) | Paper-versus-backtest calibration report |
| [S7-02](../issues/phase-07/S7-02-chaos-suite.md) | Long-running reliability and chaos suite |
| [S7-03](../issues/phase-07/S7-03-security-hardening.md) | Security hardening and threat-model validation |
| [S7-04](../issues/phase-07/S7-04-audit-integrity.md) | Audit-log integrity verification and tamper tests |
| [S7-05](../issues/phase-07/S7-05-monthly-report.md) | Monthly PDF/CSV report (FR-30) |
| [S7-06](../issues/phase-07/S7-06-external-code-review.md) | External independent code review (O7) |
| [S7-07](../issues/phase-07/S7-07-penetration-test.md) | External penetration test (O8) |
| [S7-08](../issues/phase-07/S7-08-g3-readiness-report.md) | Gate G3 readiness report |

## 18. Risks and unresolved decisions
- The external review and pen test depend on the owner engaging providers (O7, O8) and have lead times. Engage them during Phase 5 or 6.
- If paper results fall outside tolerance, G3 fails. That moves the dates, not the standard.
