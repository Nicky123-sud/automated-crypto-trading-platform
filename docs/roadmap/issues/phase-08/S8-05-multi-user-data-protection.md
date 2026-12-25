# [S8-05] Multi-user data protection, user terms and risk disclosure (O22)

| Field | Value |
|---|---|
| ID | S8-05 |
| Phase | 8: Small-live readiness (Sprint 8, separate owner decision for any live step) |
| State | **BLOCKED**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #304 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:critical`, `type:governance`, `type:security`, `needs:owner-decision`, `status:blocked` |
| Depends on | O22 (owner: legal opinion and Kenya data-protection position before any other user trades real money); TD-07 (erasure design, DONE); S8-01 (#101) |
| Requirements | A27 / ADR-012 (multi-user, non-custodial, invite-only); O22; TD-07 |

## Objective
Before any user other than the owner trades real money: the data-protection position (registration if required, lawful basis, retention, erasure, breach notification), user terms, a plain-language risk disclosure, and the in-product consent and erasure flows that implement them.

## Business justification
S8-01 covers the owner's own legal position; other users bring personal data and consumer-protection duties that no ticket covers yet.

## Detailed instructions
1. Owner obtains counsel's written position (Claude prepares the question list and a data map from the schema).
2. Draft terms, privacy notice and risk disclosure for counsel's review (no legal advice claimed).
3. Implement consent capture at invitation acceptance and the erasure request flow on TD-07's crypto-shredding.
4. Retention schedule applied by a scheduled job.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`docs/legal/` (new, drafts only), `api/src/tradeapi/account/`, migration for consent records, `web/src/features/account/`

## Dependencies
O22 (owner: legal opinion and Kenya data-protection position before any other user trades real money); TD-07 (erasure design, DONE); S8-01 (#101)

## Security considerations
Personal data minimised; consent records per user under RLS; erasure proven by test; no personal data in the public repository.

## Testing requirements
- Cross-account and erasure tests; consent required before key submission (test).

## Acceptance criteria
- [ ] Counsel's position recorded by the owner (not stored if confidential).
- [ ] Consent and erasure flows implemented and tested.
- [ ] No other user can enable real-money trading before this closes.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Security controls; data map.

## Deliverables
Data map, drafts, flows.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert code; drafts remain.

## Owner approvals
O22 owner decision first; auth/personal-data code is critical: owner's individual "merge N". Filing this issue authorises nothing (A25, A62).
