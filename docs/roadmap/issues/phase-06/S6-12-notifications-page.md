# [S6-12] Alert history read API and the Notifications page

| Field | Value |
|---|---|
| ID | S6-12 |
| Phase | 6: Paper trading and operational monitoring (Sprint 6) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #302 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:backend`, `area:frontend` |
| Depends on | S6-04 (#86, the `alerts` table and delivery); S2-15j |
| Requirements | Pack D.1 (Notifications); ADR-007 escalation and acknowledgement |

## Objective
Serve the account's alert history (severity, time, message, delivery status, acknowledged by and when) read-only, show it on a Notifications page and drive the top-bar bell; acknowledgement uses S6-04's existing action.

## Business justification
Alerts sent to Telegram or email must also be visible and acknowledgeable in the product.

## Detailed instructions
1. `GET /api/v1/accounts/{id}/alerts` paged.
2. Notifications page and bell count.
3. Platform alerts only to the platform owner.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`api/src/tradeapi/alerts/` (new), `web/src/features/notifications/` (new)

## Dependencies
S6-04 (#86, the `alerts` table and delivery); S2-15j

## Security considerations
Cross-account test; no recipient address, chat id or token served.

## Testing requirements
- Cross-account probe; forbidden-field test; page states.

## Acceptance criteria
- [ ] Alerts visible per account with severity and status.
- [ ] No delivery-channel identifiers served (tested).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
API design; monitoring runbook.

## Deliverables
Read API and page.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Critical if grants change; otherwise owner's "merge N". Filing this issue authorises nothing (A25, A62).
