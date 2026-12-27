# Phase 8: Small-live readiness (Sprint 8), separate owner decision

Milestone: "Phase 8: Small-live readiness (separate owner decision)". Status: **Development authorised (A37, 7 Dec 2026); live steps not authorised. Real money.** A37 covers preparing this phase's documents, runbooks, guards and procedures. Every ticket still depends on G3 signed by the owner, and the key ceremony, the live-start record and any real money each need the owner's separate written approval. Claude Code never enables live mode, never sets `dry_run: false`, never handles a production key and never merges a PR that does any of those (CLAUDE.md).

## 1. Objective
Prepare and evidence everything needed so that the **owner** can choose to run the system with a small amount of real capital, and observe it for at least 4 weeks against G4.

## 2. Scope
- Legal and tax prerequisites (owner).
- Production key ceremony (owner only).
- The live-mode approval mechanism: code that *checks* a signed Owner approval record. Turning it on is the owner's act.
- Small-live daily review procedure.

## 3. Features
- The engine refuses to start live unless it finds a valid, Owner-signed approval record (FR-32, A15) naming the capital amount (O3), the configuration version and an expiry.
- The pre-start guard (S1-04) gains a live path only through an ADR approved by the owner. Until then the guard keeps refusing live.
- The production key is created by the owner in the exchange app on the trading sub-account (read plus spot trade, IP-locked, no withdrawal or transfer), pasted directly into Secrets Manager, and checked by `tradecore.keycheck` in production mode.

## 4. Technical architecture
No new services. An ADR (ADR-013 or later) records the live-start mechanism and is approved by the owner.

## 5. Dependencies
- G3 signed by the owner.
- A7 complete: security verification, legal opinion (O5), watchdog testing, pen test.
- O3 capital and O9 tax decided.
- A18 independent security review.

## 6. Required files and components
`engine/guard/validate_config.py` (live path behind the approval record, owner-merged only), `api/approvals/live.py`, `docs/operations/LIVE_KEY_CEREMONY.md`, `docs/operations/DAILY_REVIEW.md`.

## 7. Database changes
`live_approvals` (Owner signature, WebAuthn assertion, amount, configuration version, expiry, revoked_at).

## 8. API requirements
`POST /approvals/live` (Owner WebAuthn, typed confirmation, 24-hour delay), `POST /approvals/live/{id}/revoke` (immediate).

## 9. Security requirements
- Production keys never appear in Git, CI, logs or a Claude session.
- `keycheck` runs in production mode, including the IP restriction.
- Withdrawal-address whitelist and hardware-key 2FA on the master account.

## 10. Unit tests
Approval-record validation: signature, expiry, revocation, amount match.

## 11. Integration tests
The engine refuses live start without a valid record; revocation stops new entries immediately.

## 12. End-to-end tests
Run on the testnet with a simulated "live" approval record, to prove the mechanism without real money.

## 13. Failure and recovery tests
The approval expires mid-run, and entries stop; the key is revoked at the exchange, and the system halts and alerts.

## 14. Acceptance criteria
G4 in [ACCEPTANCE_CRITERIA.md](../../project/ACCEPTANCE_CRITERIA.md) after at least 4 weeks of small live trading. The owner signs. **G4's place is pending owner decision O17** (keep it as the Phase 8 to 9 gate, or fold it into Phase 9 acceptance).

## 15. Deliverables
The live-start mechanism (owner-merged), the key-ceremony runbook, the daily review procedure, and the G4 report.

## 16. Definition of done
The owner signs G4, or stops.

## 17. Issues

| ID | Title |
|---|---|
| [S8-01](../issues/phase-08/S8-01-legal-tax-prerequisites.md) | Legal opinion and tax treatment (owner) |
| [S8-02](../issues/phase-08/S8-02-live-key-ceremony.md) | Production key ceremony runbook (owner executes) |
| [S8-03](../issues/phase-08/S8-03-live-approval-mechanism.md) | Live-start approval record and guard (owner merges) |
| [S8-04](../issues/phase-08/S8-04-small-live-review.md) | Small-live daily review procedure and G4 report |
| [S8-05](../issues/phase-08/S8-05-multi-user-data-protection.md) | Multi-user data protection, user terms and risk disclosure (O22) |
| [S8-06](../issues/phase-08/S8-06-go-live-cutover-runbook.md) | Go-live cutover, first-day checks and rollback to dry-run (runbook and testnet rehearsal) |
| [S8-07](../issues/phase-08/S8-07-live-exposure-caps.md) | Exposure caps for a live account |
| [S8-08](../issues/phase-08/S8-08-live-venue-path.md) | The live path for balances, orders, stops and reconciliation, switched off until a signed approval |
| [S2-15g](../issues/phase-02/S2-15g-authenticator-labels.md) | Authenticator labels: TOTP issuer and passkey display name (moved from Phase 2 by the owner, 24 Dec 2026) |

## 18. Risks and unresolved decisions
Real capital can be lost, including beyond the floor in a fast market. O3, O5 and O9 are Open. The system is not a guarantee of profit.
