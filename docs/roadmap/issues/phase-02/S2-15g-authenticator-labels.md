# [S2-15g] Authenticator labels: TOTP issuer and passkey display name

| Field | Value |
|---|---|
| ID | S2-15g |
| Phase | 8: Small-live readiness (moved from Phase 2 by the owner, 24 Dec 2026; ID and file path kept so links stay valid) |
| State | **BLOCKED, deferred to Phase 8** (owner, 24 Dec 2026: "Move the AfrikaFX authenticator naming change (#289) to Phase 8"). Decision C12 itself is not made. Filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #289 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:low`, `type:security`, `area:backend`, `needs:owner-decision`, `status:blocked` |
| Depends on | Owner decision C12 (not made) |
| Requirements | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections G.2 optional) |

## Objective
Change the TOTP issuer and the WebAuthn relying-party display name to AfrikaFX, leaving the RP ID unchanged so existing passkeys keep working.

## Business justification
Users see the product name in their authenticator apps; this is optional and touches auth, so it waits for the owner.

## Detailed instructions
1. Change the issuer and RP display name settings only.
2. Prove existing TOTP secrets and passkeys still verify.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`api/src/tradeapi/auth/`, settings

## Dependencies
Owner decision C12 (not made)

## Security considerations
Auth code: critical. RP ID unchanged; no secret rotated; no existing credential invalidated (tests).

## Testing requirements
- Existing TOTP and WebAuthn tests pass; a test proves an existing passkey still verifies.

## Acceptance criteria
- [ ] New labels shown; RP ID unchanged; existing credentials still work.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
`docs/security/SECURITY_CONTROLS.md` auth section.

## Deliverables
Two setting changes and tests.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert the settings.

## Owner approvals
Owner decision C12 first; critical (auth): owner's individual "merge N". Filing this issue authorises nothing (A25, A62).
