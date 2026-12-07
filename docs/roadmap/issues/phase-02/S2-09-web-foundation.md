# [S2-09] Next.js dashboard foundation

| Field | Value |
|---|---|
| ID | S2-09 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (marked by the owner, 7 Dec 2026, A38 second batch). **Stopped at the ticket stage (A38):** it depends on S2-08, which waits for S2-07 (#41); it starts when its prerequisite is READY and has a PR. Refined 7 Dec 2026 (PR #146) |
| GitHub | #43 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:feature`, `area:frontend` |
| Depends on | S2-08; Next.js, React, TypeScript, ESLint, Vitest and openapi-typescript approved in the tooling inventory |
| Requirements | FR-07, NFR-08, NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `17b0320`. The owner approved the web packages on 7 Dec 2026, 17:37 UTC. Not READY until the owner or Claude Web names it READY.

| Item | Value |
|---|---|
| Branch | `feat/43-web-foundation` |
| Prerequisites | S2-08 (#42) merged, because `openapi.json` is the client's source. **Owner approval of the package set: given 7 Dec 2026, 17:37 UTC, in the project thread** ("Approve the web package set"): `next`, `react`, `react-dom`, `typescript`, `eslint` with `eslint-config-next`, `vitest`, `openapi-typescript`, and their `@types/*`. Exact versions still go to the owner at merge (critical PR) |
| Owner approvals | Before merging: **critical** (new dependencies and a CI workflow change, #125): the owner's "merge N" |
| Versions | Exact versions (no `^` or `~`) in `web/package.json`, frozen in `pnpm-lock.yaml`. Use the newest patched stable release of each at implementation time; for Next.js take the release that includes the December 2026 security fixes announced on nextjs.org, and check the GitHub advisory database for every package before pinning. Record each package, version, licence and purpose in `docs/tooling-inventory.md` (Node 22.x and pnpm 10.28.0 are already listed) |
| Migration | None |
| Files (hypotheses) | New `web/**` (App Router, `src/api/schema.ts` generated, `src/api/client.ts`, `src/lib/money.ts`, `middleware.ts` for CSP nonces), `pnpm-workspace.yaml`, `pnpm-lock.yaml`, `infra/compose/compose.yaml` (service `web`), `.github/workflows/ci.yml` (one `web` job: frozen install, lint, type-check, Vitest, schema freshness), `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/development/DEVELOPMENT_SETUP.md` |
| Facts from the code | No `web/` directory exists. The API serves its schema at `/api/openapi.json` only when docs are enabled; S2-08 commits `api/openapi.json`, which is the generator's input. Auth is S2-03 (password, then TOTP, session cookie, CSRF rule). |

### Decisions
1. **Real data only (A40).** This ticket shows no account metric. The shell shows only the signed-in user's name and active account from the API. A test renders the shell with the API returning errors or nothing and asserts that no digit is shown as a value.
2. Money: `src/lib/money.ts` formats Decimal strings by string manipulation only. An ESLint rule (`no-restricted-syntax` / `no-restricted-globals`) forbids `parseFloat`, `Number(` and unary `+` in `src/lib/money.ts` and any file under `src/features/`; a Vitest test feeds 18-decimal strings and checks exact output.
3. Headers: CSP with a per-request nonce for scripts and no `unsafe-inline` for scripts; `frame-ancestors 'none'`; `Referrer-Policy: no-referrer`; `Permissions-Policy` denying camera, microphone, geolocation; HSTS only when `NODE_ENV=production`. A test checks every header on `/login` and `/`.
4. API calls go to the same origin through a Next.js rewrite to the API; cookies stay `HttpOnly`, `Secure` outside local dev, `SameSite=Strict`; the CSRF token is sent as S2-03 requires.
5. Account switcher: shown only if the API already exposes the user's memberships. If it does not, show the active account only and file a follow-up ticket; do not add an API endpoint in this PR.

### Failure modes
| Failure | Behaviour |
|---|---|
| API unreachable | Login page shows "service unavailable"; no cached or sample values |
| Session expired | Redirect to `/login` |
| Stale `schema.ts` | CI fails |

### Implementation increments
1. Scaffold, lint, type-check, Vitest, money formatter and its no-float rule.
2. Generated client, login (password then TOTP), logout, protected shell.
3. Headers and their test; Dockerfile and compose service; CI `web` job; docs.

### Test commands
```sh
pnpm install --frozen-lockfile
pnpm --filter web lint && pnpm --filter web typecheck && pnpm --filter web test
pnpm --filter web gen:api && git diff --exit-code web/src/api/schema.ts
python .github/scripts/governance_check.py
```

### Acceptance criteria (in addition to those below)
- Packages pinned exactly and listed in the tooling inventory with the owner's approval date (7 Dec 2026).
- No-float lint rule present and proven by a failing fixture described in the PR.

### Evidence artefacts
CI run link; screenshot of `/login` and the empty shell at phone width, labelled local (no real account data).

### Rollback
Revert the PR; remove the compose service and CI job.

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
