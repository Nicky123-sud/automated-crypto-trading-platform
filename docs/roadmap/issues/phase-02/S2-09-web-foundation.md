# [S2-09] Next.js dashboard foundation

| Field | Value |
|---|---|
| ID | S2-09 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #43 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:feature`, `area:frontend` |
| Depends on | S2-08; Next.js, React, TypeScript, ESLint, Vitest and openapi-typescript approved in the tooling inventory |
| Requirements | FR-07, NFR-08, NEW-8 |

## Objective
Create the `web/` package with strict TypeScript, a typed API client generated from `api/openapi.json`, the authentication pages and secure headers.

## Business justification
A typed client prevents drift between API and UI. Secure defaults prevent XSS and clickjacking on the page that will later carry the emergency stop.

## Technical requirements
- `web/` in the pnpm workspace; Next.js App Router; TypeScript `strict`; ESLint; Vitest; `pnpm-lock.yaml` updated and frozen in CI.
- `openapi-typescript` generates `web/src/api/schema.ts`; CI fails if the file is stale.
- Pages: `/login` (password, then TOTP), `/` (protected shell), `/logout`.
- Headers: CSP without `unsafe-inline` for scripts, `frame-ancestors 'none'`, HSTS (prod), Referrer-Policy, Permissions-Policy.
- Money is displayed from Decimal strings with no float parsing.


## Multi-user requirements (ADR-012, A27)
- The layout shows the active account's name and, when the user has more than one account, an account switcher. A platform owner or admin sees platform views separately from any account's views.

## Implementation scope
**In:** scaffold, client, auth pages, headers, Dockerfile.
**Out:** dashboard views (S2-10).

## Files or components
`web/**`, `pnpm-workspace.yaml`, `pnpm-lock.yaml`, `infra/compose/compose.yaml`.

## Dependencies
S2-08.

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
XSS, CSRF token handling, cookie scope, dependency supply chain (`pnpm audit` in S2-11).

## Testing requirements
Vitest for the client wrapper and money formatting (no float paths); ESLint with no warnings; type-check.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
- The login flow works against the local API.
- Response headers are verified by a test.
- `pnpm install --frozen-lockfile` works from a clean clone.

## Definition of done
Global definition of done.

## Documentation updates
`docs/architecture/SYSTEM_ARCHITECTURE.md` (frontend section), `docs/development/DEVELOPMENT_SETUP.md`.

## Pull request expectations
Branch `feat/<issue>-web-foundation`.

## Risks and rollback
Large dependency surface: pin it and audit it. Rollback: revert.
