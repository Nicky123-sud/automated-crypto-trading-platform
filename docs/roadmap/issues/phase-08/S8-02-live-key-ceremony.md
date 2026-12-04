# [S8-02] Production key ceremony runbook (owner executes)

| Field | Value |
|---|---|
| ID | S8-02 |
| Phase | 8: Small-live readiness (separate owner decision) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #102 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `needs:owner-decision`, `status:blocked` |
| Depends on | S8-01; owner approval of Phase 8 |
| Requirements | FR-03, FR-04, ADR-002, A8 |

## Objective
Write the step-by-step runbook the **owner** follows to create the production trading key. Claude writes the procedure and never sees, handles or tests the key.

## Business justification
The production key is the single most sensitive asset. CLAUDE.md forbids Claude from requesting, reading, storing, printing or logging it.

## Technical requirements
`docs/operations/LIVE_KEY_CEREMONY.md`:
1. Create the trading sub-account.
2. Create the key: read plus spot trade only; no withdrawal, transfer or margin; IP-locked to the Elastic IP.
3. Paste it directly into Secrets Manager from the owner's device.
4. Run `keycheck` in production mode from the instance through SSM; only the verdict is printed.
5. Record the key's creation date (not the key) in the private operations log.

The runbook also covers rotation and revocation, and lists what a compromise looks like (link to [INCIDENT_RESPONSE.md](../../../security/INCIDENT_RESPONSE.md)).

## Implementation scope
**In:** runbook.
**Out:** any key handling by Claude.

## Files or components
`docs/operations/LIVE_KEY_CEREMONY.md`.

## Dependencies
S8-01.

## Security considerations
This document *is* the control.

## Testing requirements
A rehearsal of the ceremony with a **testnet** key.

## Acceptance criteria
The rehearsal is complete, and the owner confirms the runbook is clear.

## Definition of done
Owner sign-off.

## Documentation updates
`docs/security/SECRETS_MANAGEMENT.md`.

## Pull request expectations
Branch `docs/<issue>-key-ceremony`; the owner merges.

## Risks and rollback
Revocation steps are in the runbook.
