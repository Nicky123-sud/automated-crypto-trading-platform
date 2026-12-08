# [TD-10] Current-session endpoint for the dashboard

| Field | Value |
|---|---|
| ID | TD-10 |
| Phase | 2: Backend and owner dashboard (technical debt proposed in PR #160, S2-09; refined in the review of 8 Dec 2026) |
| State | REFINED (8 Dec 2026). READY only when the owner names it in the Claude Code prompt or Claude Web marks it |
| GitHub | #161 |
| Labels | `priority:high`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-09 (#43, PR #160). Stack on PR #160 while it is unmerged (A38) |
| Blocks | S2-10 (#44): the Overview must not read the session from browser storage |
| Requirements | FR-01, FR-02, NEW-8, NFR-03 |

## Objective
Give the dashboard one server-side answer to "who am I signed in as, in which context, with which accounts", so that it stops guessing from `sessionStorage` and stops probing an account-scoped endpoint to learn whether the session is valid.

## Business justification
S2-09 shows the context and account list that sign-in returned, kept in `sessionStorage`, and checks the session by calling `GET /api/v1/halt`. After a context switch in another tab, a revoked membership or an expired session, the shell can show stale accounts, and a signed-in user with no active account gets a 403 that the shell has to interpret. A real endpoint removes the guesswork and the dependency on halt data (owner real-data rule, 7 Dec 2026).

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `8852eaf` plus PR #160 (`6483fd0`).

| Item | Value |
|---|---|
| Branch | `feat/161-current-session` |
| Owner approvals | Before starting: none. Before merging: **critical** (auth code path, A34 and #125): the owner's "merge N" |
| Migration | None |
| New dependencies | None |
| Files (hypotheses, checked against PR #160) | `api/src/tradeapi/auth/routes.py` (new route beside `/csrf`; reuse `AccountOut`, `SignedInOut`), `api/src/tradeapi/auth/sessions.py`, `api/openapi.json` (regenerated), `api/tests/auth/`, `api/tests/rbac/test_matrix.py`, `web/src/api/schema.ts` (regenerated), `web/src/api/client.ts` (`probeSession` replaced), `web/src/features/shell/ShellClient.tsx`, `web/src/features/session/store.ts` (removed or reduced to nothing account-related), web tests |

### API contract
`GET /api/v1/auth/session`, declaration `session` (any signed-in context; a `pending_totp` session is refused like today).

```json
{
  "context": "viewer",
  "active_account_id": "uuid or null",
  "accounts": [{"account_id": "uuid", "display_name": "text", "role": "account_owner"}],
  "expires_at": "2026-12-08T10:00:00+00:00",
  "as_of": "2026-12-08T09:00:00+00:00"
}
```

- `accounts` are the caller's own active memberships, read through the existing user-scoped row-level security. Never another user's account, never a platform-wide list.
- The response never contains a password hash, TOTP secret, session token or its hash, email hash, WebAuthn credential or IP hash. A schema test pins the exact field set.
- Responses carry `Cache-Control: no-store`.
- No session or an expired or revoked one: 401 with the standard error body. A pending session: the same refusal as other `session` routes.

### Failure modes
| Failure | Behaviour |
|---|---|
| Database unavailable | 503 (fail closed); the shell shows "unavailable", never the last known accounts |
| Session revoked or expired between calls | 401; the shell clears local state and goes to `/login` |
| Membership removed while signed in | The account disappears from `accounts` on the next call; if it was the active account, `active_account_id` is null |

### Implementation increments
1. API route, models and tests (unit, RBAC matrix entry, cross-user test, field-set test); regenerate `api/openapi.json`.
2. Web: regenerate `schema.ts`; `client.session()` replaces `probeSession`; the shell renders only what the endpoint returns; remove account data from `sessionStorage`.
3. Docs and progress register.

### Tests
- API: anonymous 401; pending refused; viewer and admin contexts; user A never sees user B's accounts (two seeded users with separate accounts); removed membership; exact field set; `Cache-Control: no-store`.
- Web (Vitest): shell on 200, 401 (redirect), 503 (unavailable, no accounts shown); no account data read from storage.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q api/tests
pnpm --filter web lint && pnpm --filter web typecheck && pnpm --filter web test && pnpm --filter web build
python .github/scripts/governance_check.py
```

### Acceptance criteria
- `GET /api/v1/auth/session` exists with the contract above and is in the RBAC matrix.
- The cross-user test and the field-set test pass in CI.
- The dashboard no longer calls `/api/v1/halt` to check the session and no longer reads accounts or context from browser storage.
- CI green, `tradeapi` coverage at 90% or more.

### Evidence artefacts
CI run link; test names; a note in the progress register.

### Documentation updates
`docs/architecture/SYSTEM_ARCHITECTURE.md` (frontend session flow), `docs/security/SECURITY_CONTROLS.md` if it lists auth endpoints, progress register.

### Rollback
Revert the PR; the S2-09 probe still works.

## Definition of done
Global definition of done ([DEFINITION_OF_DONE.md](../../../quality/DEFINITION_OF_DONE.md)) plus the acceptance criteria above.
