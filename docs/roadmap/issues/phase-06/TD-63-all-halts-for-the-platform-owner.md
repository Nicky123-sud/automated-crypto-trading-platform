# [TD-63] the platform owner can see every halt in the admin view

| Field | Value |
|---|---|
| ID | TD-63 |
| Phase | 6: Monitoring and reliability |
| State | SPEC (27 Dec 2026): written on Claude Web's request in the review of #87 Part A. Claude Web marks it READY |
| GitHub | Not published |
| Labels | `priority:high`, `type:feature`, `area:backend`, `area:frontend`, `area:security` |
| Depends on | S6-05 Part A (#87), S4-07a (#65) |
| Requirements | FR-29, NEW-7, A27 (accounts kept apart) |

## Objective
The platform owner sees, in the admin view, which halts are set: the platform's and every account's. From there the owner can clear any of them.

## Business justification
The owner is the only person who can clear a halt. Today the page where they clear it cannot say what is halted, and it offers only the platform and the owner's own accounts. Another person's halt has to be cleared by calling the API by hand, during an incident.

## Background
- `GET /api/v1/halt` answers in the account view only, for the session's own account and the platform.
- `POST /api/v1/halt/clear` already accepts the platform or any account id, from the platform owner in the admin view, with a step-up and an incident report. It does not change here.
- No merged read returns other people's account ids to the admin view (S6-05 Part A, known limitations).

## Detailed instructions
1. Migration: a read-only `SECURITY DEFINER` function in the pattern of `platform_users` (0008). It calls `app_require_platform_owner` first, has a fixed `search_path`, is revoked from PUBLIC and is granted to `api_app` only. It returns one row for the platform and one for each account.
2. Rows hold: scope, account id, account name, halted, level, reason and since when. No balance, order, key state, email address or other personal data.
3. API: one read for the platform owner in the admin view. Anyone else, and the owner in an account view, is refused as on the other admin reads.
4. If the read fails, the answer is an error. It is never an empty list, which would look like "nothing is halted".
5. Page `/emergency-stop`, admin view: show the halts, halted ones first, and offer Clear for each. When the read fails, say that the halt state could not be read, and keep the platform stop usable.
6. After a stop or a clear, read the halts again and compare, as the account view does now. After an account is cleared, say whether the platform is still halted.
7. Halt reasons are text that a person or a service wrote: show them as text only.

## Scope
**In:** the function, the read, the page's admin view, tests. **Out:** any change to stop, clear, the step-up or the risk engine; stopping another person's account from the dashboard; Telegram; notifications.

## Files or components
`db/migrations/`, `db/tests/`, `api/src/tradeapi/admin/` or `halt/`, `api/openapi.json`, `web/src/features/emergency-stop/`, documents.

## Security considerations
This read crosses accounts on purpose, for the platform owner only. The check is made in the database as well as in the API, so a mistake in a route shows nothing. It adds no write.

## Testing requirements
- Database: a user who is not the platform owner is refused by the function; other roles cannot execute it; RLS on `halt_state` is unchanged.
- API: refused for an account owner, for a viewer, and in the account view; the platform row and two accounts' rows are right; a failing read is an error.
- Web: halted, not halted, unreadable; clearing another account asks for the step-up with that account's id.
- Browser: the platform owner sees and clears a halt of another test user.

## Acceptance criteria
- [ ] The admin view shows the platform's halt and every account's, with level, reason and time.
- [ ] The platform owner can clear any of them from the page, with a security key and a report.
- [ ] Nobody else can read the list, shown at the database and at the API.
- [ ] A failed read is never shown as "not halted".
- [ ] The stop and clear endpoints are unchanged.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`.

## Documentation updates
`DATABASE_ARCHITECTURE.md`, `THREAT_MODEL.md`, `INCIDENT_RESPONSE.md` 2.3, `BROWSER_TESTS.md`, backlog, progress register.

## Deliverables
The migration, the read, the page and their tests.

## Pull request requirements
Its own PR from the template. Critical (halt and grants): the owner's "merge N".

## Risks and rollback
A wrong grant would show halts across accounts; the database tests guard this. Revert the change to roll back: the page then works as in S6-05 Part A.
