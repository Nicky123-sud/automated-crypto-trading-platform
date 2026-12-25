# [S2-17] System health and bot-state reads, and the System Health page

| Field | Value |
|---|---|
| ID | S2-17 |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #290 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:feature`, `area:backend`, `area:frontend` |
| Depends on | S2-15j for the page; S4-09 (#67) for the engine heartbeat it reads, where merged |
| Requirements | Pack D.1 (System Health, bot state UNVERIFIED in the top bar); A40 |

## Objective
Serve the health of each component (database, Redis, migrations, Freqtrade engine, risk service, market-data relay) and the bot state (running, stopped, dry-run, last heartbeat) read-only, and show them on a System Health page and in the top bar.

## Business justification
The owner and users must see whether the bot is actually running and healthy before trusting any number on screen; today `/ready` covers only database, Redis and migrations.

## Detailed instructions
1. Extend the readiness model with engine, risk-service and price-relay checks, each healthy, degraded, unavailable or unknown with its last successful time.
2. `GET /api/v1/system/health` (signed-in) and `GET /api/v1/bot` (state, mode label, last heartbeat; no host, URL or key).
3. System Health page and the top-bar bot state from these reads; unknown shows UNVERIFIED.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`api/src/tradeapi/health.py`, new `api/src/tradeapi/system/`, `api/openapi.json`, `web/src/api/schema.ts`, `web/src/features/system/` (new)

## Dependencies
S2-15j for the page; S4-09 (#67) for the engine heartbeat it reads, where merged

## Security considerations
Read-only. Responses never include hosts, URLs, ports, keys or account identifiers (schema test). A failing check reports unavailable, never healthy.

## Testing requirements
- API tests per component state, including a timing-out dependency.
- Forbidden-field schema test.
- Page tests for each state; no invented status.

## Acceptance criteria
- [ ] Each component reports one of four states with a time.
- [ ] Bot state comes only from the engine; unknown is UNVERIFIED.
- [ ] No infrastructure detail in any response (tested).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
`docs/architecture/API_DESIGN.md` route list.

## Deliverables
Two read endpoints, System Health page, top-bar bot state.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; endpoints are additive.

## Owner approvals
Non-critical unless a grant or role changes; owner's "merge N". Filing this issue authorises nothing (A25, A62).
