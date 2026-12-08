# [S2-11] CI: web checks, Playwright, Trivy, ZAP

| Field | Value |
|---|---|
| ID | S2-11 |
| Phase | 2: Backend and owner dashboard |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt |
| GitHub | #45 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `area:devops` |
| Depends on | S2-09 (DONE), S2-10 (stack on it while unmerged); Playwright, Trivy and OWASP ZAP approved by the owner (A43) |
| Requirements | NEW-5, NFR-10, NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `ci/45-web-e2e-dast`, stacked on the S2-10 PR while it is unmerged |
| Owner approvals | Before starting: none (A43). Before merging: **critical** (CI and security workflows, new dependency): the owner's "merge N" |
| New dependencies | `@playwright/test` (exact version, in `pnpm-lock.yaml`), Trivy (binary version pinned; action SHA-pinned), OWASP ZAP baseline (action SHA-pinned or image pinned by digest). Check each against the advisory database and record version, licence and result in `docs/tooling-inventory.md`, moving the three rows from Provisional to Approved (A43) |
| Migration | None |
| Files (hypotheses) | `.github/workflows/ci.yml`, `web/playwright.config.ts`, `web/e2e/`, `.trivyignore` (only if needed), `.zap/rules.tsv` (only if needed), `docs/tooling-inventory.md` |

### Decisions (refinement)
1. The repository uses **pnpm** (root `pnpm-lock.yaml`): `pnpm install --frozen-lockfile`.
2. **Retain security reports (A43):** Trivy (JSON and SARIF), the ZAP report and the Playwright report are uploaded as workflow artifacts with 30-day retention, and summarised in the job summary. No SARIF upload to code scanning in this ticket (it would need `security-events: write`); propose it separately if wanted.
3. Every job: `permissions: contents: read`, actions pinned by SHA, no secrets, no `pull_request_target`.
4. The e2e stack uses a recorded price fixture (labelled `simulated`), two seeded test accounts and the cross-account check.
5. Trivy fails on CRITICAL or HIGH with a fix available; ZAP baseline fails on High. Every exception is listed with a reason and an expiry date.
6. `governance-checks` lists the new jobs under `needs:`.

### Failure modes
A scanner download failure fails the job (never skipped); a flaky e2e is fixed, never retried into green.

### Acceptance criteria
As below: a green run on the PR and a canary PR (vulnerable dependency plus an XSS sink) that fails in the expected jobs, closed unmerged. Both runs linked.

### Rollback
Revert the PR.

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
