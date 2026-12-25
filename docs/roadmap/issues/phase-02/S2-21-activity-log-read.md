# [S2-21] Activity log: audit read API and Activity Logs page

| Field | Value |
|---|---|
| ID | S2-21 |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #294 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:feature`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-06 (audit hash chain, DONE); S2-15j for the page |
| Requirements | Pack D.1 (Activity Logs: audit chain is written but not readable); A27 (per-account isolation); FR-31 |

## Objective
A paged, filterable, read-only view of the account's audit events (auth and security, user, strategy, risk, trading, system) with time, severity, description and reference id.

## Business justification
Users and the owner must be able to see who did what and when; the audit chain is written today but nobody can read it in the product.

## Detailed instructions
1. `GET /api/v1/accounts/{id}/activity` with keyset paging and type and time filters; the session's account only (404 otherwise).
2. Platform-level events visible only to the platform owner through a separate route.
3. Free text redacted with the TD-02 rules; no IP, user agent, key or hash material served.
4. Activity Logs page on the shared DataTable.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`api/src/tradeapi/audit/`, a migration only if `api_app` needs a SELECT grant or a view on `audit_log`, `api/openapi.json`, `web/src/features/activity/` (new)

## Dependencies
S2-06 (audit hash chain, DONE); S2-15j for the page

## Security considerations
A grant or view on `audit_log` makes the PR critical (RLS and grants rule). Cross-account test required. Redaction test for secrets and identifying fields. Read-only: no route can change or delete audit rows.

## Testing requirements
- Cross-account probe.
- Forbidden-field schema test.
- Paging and filter tests.
- Database test that `api_app` cannot UPDATE or DELETE audit rows.

## Acceptance criteria
- [ ] An account sees only its own events; the platform owner alone sees platform events.
- [ ] No secret, IP or hash material served (tested).
- [ ] Audit rows stay append-only (tested).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
`docs/architecture/API_DESIGN.md`, `docs/security/SECURITY_CONTROLS.md`.

## Deliverables
Read API, page, tests.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert the routes; drop the view or revoke the grant in a down migration.

## Owner approvals
Critical if a grant or view is added: owner's individual "merge N". Filing this issue authorises nothing (A25, A62).
