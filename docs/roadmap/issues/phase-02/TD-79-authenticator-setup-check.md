# [TD-79] Setting up the owner's login checks one authenticator code before anything is saved

| Field | Value |
|---|---|
| ID | TD-79 |
| Phase | 2: Backend and dashboard |
| State | **DONE** (PR #498, `e514ee5`; filed 29 Dec 2026 after the owner could not sign in) |
| GitHub | #496 |
| Labels | `priority:high`, `type:bug`, `area:backend` |
| Depends on | S2-03 (#37, DONE), TD-40 (#321, DONE) |
| Requirements | FR-01, NFR-03; owner report, 29 Dec 2026 |

## Objective
`owner` and `owner --reset` save the new login only after the person typed a code from their app that the backend would accept.

## Business justification
The owner was locked out of the dashboard on 29 Dec 2026: every code was refused, and nothing at setup had said that the app and the login did not match.

## Background
`tradeapi.bootstrap_owner` replaced the password and the TOTP secret first and printed the key afterwards. A mistyped key, an old entry with the same name or a wrong clock was noticed only at the next sign-in, when the old login was already gone. `afrikafx.py owner --reset` also ran `docker compose up` for the backend, which can restart it during a long test run.

## Detailed instructions
1. Check first what can be refused (migrations, unknown owner, existing owner, email in use). Then show the key, ask for a code, at most five times, and only then write.
2. The database's clock decides, because in the local stack it is the backend's clock. Say so when this computer's clock differs by more than 30 seconds.
3. Store the time step of the accepted code, so that code cannot also be used to sign in.
4. A reset starts and restarts no service.

## Scope
**In:** the steps above, their tests and guides. **Out:** the name shown in the authenticator app (S2-15g, #289, deferred to Phase 8 by A70); the sign-in route, its limits and messages; the links for invited people, which already ask for a code.

## Files
`api/src/tradeapi/bootstrap_owner.py`, `scripts/afrikafx.py`, `.github/scripts/stack_auth_smoke.py`, `.github/scripts/local_start_check.py`.

## Security considerations
Authentication code, so critical. The key is still shown once in the person's own terminal and never logged or stored in plain text. A wrong code never changes the old login, its sessions or the audit log. Tries are limited to five per key; whoever runs the command already holds the database owner's connection.

## Testing requirements
- Database tests: no right code changes nothing (new login and reset); a later right code is accepted and used up; a wrong clock is named; every refusal comes before a key is shown.
- Tool test: a reset calls no `docker compose up`.
- CI `stack` and `local-start` jobs create the owner with a real code.

## Acceptance criteria
- [ ] Without a right code, no login is created and an existing one, its sessions included, still works.
- [ ] After a right code, that code is refused at sign-in and the next one works.
- [ ] A clock difference is named.
- [ ] `owner --reset` starts or restarts no service.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
`RUN_IN_BROWSER.md`, `RUNBOOK.md` 6.2, `DEVELOPMENT_SETUP.md` 3.2, progress register.

## Deliverables
The change, its tests and guides.

## Pull request expectations
One draft PR. Critical (auth): independent review, then the owner's "merge N".

## Risks and rollback
Revert the PR; no migration, no stored format changes.
