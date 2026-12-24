# [TD-41] Switch to the platform admin view in the dashboard

| Field | Value |
|---|---|
| ID | TD-41 |
| Phase | 2: Backend and owner dashboard |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #322 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-04 (#38, DONE), S2-09 (#43), S2-11 (#45) for the browser test. Before the admin screens of S2-13 (#110) |
| Requirements | ADR-012, FR-02 |

## Objective
The platform owner can enter and leave the admin view from the dashboard with a fresh authenticator code.

## Business justification
The merged Backtests page is for the admin view, and the dashboard has no way to enter it.

## Background
VERIFIED at `c2bd319`: `POST /api/v1/auth/context` exists and asks for a TOTP code, but no file in `web/src` calls it. Signed in as the platform owner, `/backtests` shows "Not permitted".

## Detailed instructions
1. Add a control in the shell, shown only to platform roles, that asks for a TOTP code and calls the existing route with the generated client.
2. Show the current view (account or platform admin) at all times, with a control to return to the account view.
3. Re-read the session after a switch and drop every value of the previous view.
4. Link the Backtests page only where it can be opened.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** New admin screens (S2-13b), any API or role change. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/features/shell/`, `web/src/api/client.ts`

## Dependencies
S2-04 (#38, DONE), S2-09 (#43), S2-11 (#45) for the browser test. Before the admin screens of S2-13 (#110)

## Security considerations
The server decides the role; the browser only shows it. The code is never stored or logged.

## Testing requirements
- Vitest: wrong code, throttled, expired session, non-platform user sees no control.
- Playwright: switch, open Backtests, return.

## Acceptance criteria
- [ ] The owner opens Backtests from the dashboard.
- [ ] An account-only user never sees the control and is still refused by the API.
- [ ] A wrong code changes nothing.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
SECURITY_CONTROLS (UI part).

## Deliverables
The control, tests, screenshots at 390 px and 1440 px.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; the page stays unreachable.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". It touches auth UI. Filing this issue authorises nothing (A25).
