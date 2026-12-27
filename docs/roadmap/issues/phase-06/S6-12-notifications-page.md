# [S6-12] Alert history read API and the Notifications page

| Field | Value |
|---|---|
| ID | S6-12 |
| Phase | 6: Paper trading and operational monitoring (Sprint 6) |
| State | **IN REVIEW** (READY by Claude Web, 27 Dec 2026), for practice accounts. The alerts, their stored state and the acknowledgement came with S6-16 (#334, PR #414). This ticket adds the paged history, the count and the page. Alerts sent by email or for testnet accounts stay with #86 and #329 |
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
`api/src/tradeapi/alerts/`, `web/src/features/notifications/`, `web/src/app/(app)/notifications/`, the bell in `web/src/features/shell/`

## Dependencies
S6-04 (#86, the `alerts` table and delivery); S2-15j

## Security considerations
Cross-account test; no recipient address, chat id or token served.

## Testing requirements
- Cross-account probe; forbidden-field test; page states.

## Acceptance criteria
- [x] Alerts visible per account with severity and status.
- [x] No delivery-channel identifiers served (tested).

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
