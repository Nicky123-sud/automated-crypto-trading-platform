# [S2-11] CI: web checks, Playwright, Trivy, ZAP

| Field | Value |
|---|---|
| ID | S2-11 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #45 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `area:devops` |
| Depends on | S2-09, S2-10; Trivy and OWASP ZAP pinned in the tooling inventory |
| Requirements | NEW-5, NFR-10, NEW-8 |

## Objective
Extend CI so the web app, end-to-end flows and container images are tested and scanned on every PR, and make `governance-checks` require the new jobs.

## Business justification
Independent scanners (NEW-5) must cover the new attack surface before Phase 3 adds Owner approvals.

## Technical requirements
- Job `web`: `pnpm install --frozen-lockfile`, lint, type-check, Vitest, `pnpm audit --audit-level high`.
- Job `e2e`: compose up (api, web, db, redis, and a recorded price fixture instead of the live feed), Playwright suite, traces uploaded on failure.
- Job `images`: build the `api` and `web` images. Trivy fails on CRITICAL or HIGH with a fix available. Every exception is listed in `.trivyignore` with a reason and an expiry date.
- Job `dast`: ZAP baseline against the local stack; fails on High.
- `governance-checks` lists every new job under `needs:`.
- All actions SHA-pinned; `permissions: contents: read`.


## Multi-user requirements (ADR-012, A27)
- The e2e suite runs with two seeded test accounts and proves that user A cannot see or act on user B's account in the UI or the API.

## Implementation scope
**In:** CI jobs, configuration.
**Out:** none.

## Files or components
`.github/workflows/ci.yml`, `.trivyignore` (only if needed, each entry justified), `web/playwright.config.ts`, `docs/tooling-inventory.md`.

## Dependencies
S2-09, S2-10.

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
No secrets in CI. Fork PRs run with a read-only token (never `pull_request_target`).

## Testing requirements
Canary: a throwaway PR with a deliberately vulnerable dependency and an XSS sink must fail. Close it unmerged, as in S1-03.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
A green run on the PR, and a canary run that fails in the expected jobs. Both runs are linked.

## Definition of done
Global definition of done.

## Documentation updates
`docs/development/CI_CD_STRATEGY.md`, `docs/security/SECURITY_CONTROLS.md` (scanner matrix).

## Pull request expectations
Branch `ci/<issue>-web-e2e-dast`.

## Risks and rollback
Slower CI. Reverting loses the coverage, so fix forward instead.
