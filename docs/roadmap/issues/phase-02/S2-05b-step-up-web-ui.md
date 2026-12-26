# [S2-05b] Hardware-key screens in the dashboard and virtual-authenticator E2E test

| Field | Value |
|---|---|
| ID | S2-05b |
| Phase | 2: Backend and owner dashboard |
| State | **IN REVIEW** (25 Dec 2026): built, see Evidence. The owner's "merge N" is needed |
| GitHub | #221 (published 10 Dec 2026 with `publish_phase_issues.sh`, batch 9 step 0) |
| Labels | `priority:high`, `type:security`, `area:frontend` |
| Depends on | S2-05 (DONE), S2-09 (DONE), S2-11 (Playwright in CI; stack on it while unmerged) |
| Requirements | FR-01 (hardware-key step-up), NFR-03, NFR-08, NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/39-step-up-web` |
| Owner approvals | Before merging: **critical** (auth): the owner's "merge N" |
| New dependencies | None: no browser WebAuthn library (`navigator.credentials` directly) |
| Migration | None |

### Decisions (refinement)
1. The dialog shows exactly the action, account and phrase the API binds; nothing is cached in local storage.
2. The Playwright test uses a Chromium virtual authenticator that performs real signatures; no server check is relaxed.
3. Physical-key verification stays a pre-production step (A39).

### Acceptance criteria
As below.

### Rollback
Revert the PR.

## Objective
Let each user register, name, list and revoke their security keys, and complete a step-up (key touch plus typed confirmation) from the dashboard, using the S2-05 API.

## Business justification
The API alone cannot be used by people. Owner actions in later phases (clear a halt, approve a configuration, approve live) need these screens.

## Technical requirements
- Pages: "Security keys" (register with label and TOTP code, list, revoke, a warning while no backup key exists); a reusable step-up dialog showing the action, the payload summary and the exact confirmation phrase.
- Uses `navigator.credentials.create` / `get` with the options returned by the API, unchanged; no WebAuthn library in the browser unless approved in the tooling inventory.
- CSRF and session handling as in S2-09; no credential data kept in local storage.

## Multi-user requirements (ADR-012, A27)
- A user sees and manages only their own keys. The step-up dialog names the account the action applies to.

## Implementation scope
**In:** the screens and dialog, unit tests, a Playwright test with a Chromium virtual authenticator (CDP `WebAuthn.addVirtualAuthenticator`).
**Out:** API changes (S2-05); real Owner actions (later phases).

## Files or components
`web/` pages and components (paths fixed when S2-09 exists), Playwright spec under the S2-11 layout.

## Dependencies
S2-05, S2-09, S2-11 (Playwright pinned).

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
Phishing resistance comes from the origin binding in WebAuthn; the page must be served from the configured origin. No security check is weakened for the test (the virtual authenticator performs real signatures).

## Testing requirements
Vitest for the components; Playwright: register a primary and a backup key, step-up succeeds, wrong phrase refused, revoked key refused, last key cannot be revoked.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
- The Playwright flow passes in CI with the virtual authenticator.
- The dialog always shows the exact action and phrase that the API binds.

## Definition of done
Global definition of done.

## Documentation updates
`docs/security/SECURITY_CONTROLS.md` (UI part of step-up), progress register.

## Pull request expectations
Branch `feat/<issue>-step-up-ui`. Critical (auth UI): the owner merges.

## Risks and rollback
Browser support differences; tested on Chromium in CI, the owner's browsers checked manually. Rollback: revert.

## Evidence (25 Dec 2026)

| Criterion | Where |
|---|---|
| Real data only; nothing returned means no number | `web/src/features/security-keys/SecurityKeys.test.tsx` |
| Browser flow with the virtual authenticator: primary and backup key, step-up succeeds, wrong phrase refused (on the page and by the API), revoked key refused, last key kept | `web/e2e/security.keys.spec.ts` |
| The dialog shows the exact action and phrase the API binds | `web/src/features/security-keys/stepup.test.tsx`: the API's answer must carry the same action and the same payload hash, computed in the browser, or nothing can be confirmed. The names are compared with `tradeapi/owner/stepup.py` |

Still open by design: a check with physical keys before production (A39, S6-02), and the owner's own browser.
