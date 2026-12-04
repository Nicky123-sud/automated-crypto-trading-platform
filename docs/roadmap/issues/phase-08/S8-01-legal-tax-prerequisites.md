# [S8-01] Legal opinion and tax treatment (owner)

| Field | Value |
|---|---|
| ID | S8-01 |
| Phase | 8: Small-live readiness (separate owner decision) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #101 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:governance`, `needs:owner-decision`, `status:blocked` |
| Depends on | G3 signed by the owner; owner approval of Phase 8 |
| Requirements | A7, O5, O9, O16 |

## Objective
The owner obtains a written legal opinion (Kenya VASP Regulations 2026; personal-use reading; the chosen exchange's permission to serve Kenyan users; the licence position of a public repo built on GPL-3.0 software) and tax advice. Claude prepares the briefing pack.

## Business justification
A7 makes the legal review mandatory before real capital. The blueprint notes the 2026 regulatory changes.

## Technical requirements
Briefing pack: system description, personal-use facts (A10), exchange, data held, open-source licences in use. Factual only: Claude gives no legal advice.

## Implementation scope
**In:** briefing pack.
**Out:** the opinion itself (owner and counsel).

## Files or components
`docs/reports/RELEASE_REPORTS/legal-briefing-pack.md` (no personal data beyond what is already public, per O15).

## Dependencies
G3.

## Security considerations
Keep personal and financial details out of the public repo.

## Testing requirements
None.

## Acceptance criteria
The owner records in the decision register that O5 and O9 are resolved (content may stay private).

## Definition of done
Decision register updated by the owner.

## Documentation updates
Decision register.

## Pull request expectations
Branch `docs/<issue>-legal-pack`.

## Risks and rollback
An adverse opinion stops Phase 8.
