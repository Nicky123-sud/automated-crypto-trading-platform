# [S7-03] Security hardening and threat-model validation

| Field | Value |
|---|---|
| ID | S7-03 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #95 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security` |
| Depends on | Phase 6 complete |
| Requirements | NEW-5, NFR-03, NFR-04, A18 |

## Objective
Validate every threat-model row against the deployed system, close the gaps, and produce the internal security report that goes to the external reviewer and the pen tester.

## Business justification
A18 and A7 require independent security review before live capital. Arriving with a validated threat model makes that review effective.

## Technical requirements
- For each row in [THREAT_MODEL.md](../../../security/THREAT_MODEL.md): status (control verified, test link, or gap with an issue).
- IAM policy tests run in CI against the Terraform plan (deny paths).
- NFR-04 evidence: a testnet call from a non-whitelisted IP is rejected.
- Dependency review: pip-audit, pnpm audit and Trivy clean, or exceptions justified with expiry dates.
- Secrets review: no secret in any image layer, environment dump or log sample.
- Hardware-key 2FA confirmed on GitHub, AWS root, the exchange master account and the dashboard Owner role (owner attests).

## Implementation scope
**In:** validation, fixes for small gaps (larger ones get their own issues), report.
**Out:** the external review (S7-06) and the pen test (S7-07).

## Files or components
`docs/security/THREAT_MODEL.md`, `docs/reports/SECURITY_REPORTS/phase-07-internal.md`, IAM tests.

## Dependencies
Phase 6.

## Security considerations
Public repo: describe the vulnerability class of unfixed gaps, not exploit steps.

## Testing requirements
Every row has a test link or an open issue.

## Acceptance criteria
No unvalidated threat rows. Every gap has an issue. The report is ready for the reviewers.

## Definition of done
Global definition of done.

## Documentation updates
Threat model, security controls.

## Pull request expectations
Branch `security/<issue>-hardening`.

## Risks and rollback
None.
