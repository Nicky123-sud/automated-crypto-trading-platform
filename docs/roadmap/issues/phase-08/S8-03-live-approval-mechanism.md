# [S8-03] Live-start approval record and guard (owner merges)

| Field | Value |
|---|---|
| ID | S8-03 |
| Phase | 8: Small-live readiness (separate owner decision) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #103 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `area:trading`, `needs:owner-decision`, `status:blocked` |
| Depends on | G3 signed; owner approval of Phase 8; an ADR approved by the owner; O3 (capital) |
| Requirements | FR-32, A15 |

## Objective
Build the mechanism by which the engine *could* start live: only with a valid, unexpired, Owner-signed approval record naming the capital and configuration. Claude writes and tests it against the testnet. **Only the owner merges it and only the owner ever creates a live approval.**

## Business justification
A15: live configuration changes need Owner approval. The guard currently refuses live mode unconditionally; replacing that needs an explicit, auditable mechanism.

## Technical requirements
- An ADR describes the mechanism and the change to the guard, and the owner approves it before any code is merged.
- `live_approvals` table: owner, WebAuthn assertion hash, amount (O3), configuration version, created_at, effective_at (+24 h), expires_at, revoked_at.
- The guard allows a non-dry-run configuration **only** if a valid record exists and the key passes production `keycheck`; otherwise it refuses, exactly as now.
- Revocation is immediate: the engine checks the record before every entry and halts when it is revoked or expired.
- CI keeps proving that every committed configuration is dry-run. The governance check is unchanged.

## Implementation scope
**In:** ADR, mechanism, testnet tests with a simulated approval.
**Out:** creating any real live approval; changing `dry_run` in any committed file.

## Files or components
`docs/adr/ADR-0xx-live-start.md`, `engine/guard/validate_config.py`, `api/src/tradeapi/approvals/live.py`, a migration, tests.

## Dependencies
G3, the ADR, O3.

## Security considerations
This touches the most important guard in the system. CLAUDE.md: Claude never merges a PR that enables live mode.

## Testing requirements
- Guard tests: no record, expired, revoked, wrong config version, wrong amount and bad signature are all refused.
- The adversarial suite gains "start live without a valid record".

## Acceptance criteria
- Every refusal case is tested.
- The owner reviews and merges.
- No committed file contains `dry_run: false`.

## Definition of done
Owner merge and owner sign-off.

## Documentation updates
ADR, `RISK_ENGINE_ARCHITECTURE.md`, threat model.

## Pull request expectations
Branch `feat/<issue>-live-approval`; draft until the ADR is approved; **owner merges**.

## Risks and rollback
Rollback: revert, which restores the unconditional refusal.
