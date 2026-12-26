# [TD-60] An approval that waited behind a withdrawal is never answered "approved"

| Field | Value |
|---|---|
| ID | TD-60 |
| Phase | 4: Risk and execution |
| State | **READY** by Claude Web, 26 Dec 2026, after S6-16 Part B (#334) |
| GitHub | #400 |
| Labels | `priority:low`, `type:bug`, `area:trading` |
| Depends on | TD-48 (#376, merged) |
| Requirements | ADR-018, NFR-06 |

## Objective
The answer to an approval says what is true: "approved" only if the configuration can take effect.

## Business justification
The owner must be able to trust the answer. Today a rare overlap says "approved" for a configuration that stays in cash.

## Background
Found in Claude Web's review of #376 (LOW). `strategy_config_approve` reads the time at the start of its transaction and then waits for the lock that a withdrawal of the same strategy may hold. Its approval is then dated before the withdrawal, and nothing from before a withdrawal can take effect. It fails safe: the bot stays in cash.

## Detailed instructions
1. In a new migration, `strategy_config_approve` looks, once it holds the lock, for a withdrawal of the same strategy that is newer than the start of its own transaction (the time it would date the approval by).
2. If there is one, it records nothing and answers `superseded`, so the owner looks at the new state and approves again on purpose.
3. No other rule of the function changes: the 24 hours, the halt check, the hash and the owner check stay.

## Scope
**In:** one function in one migration, its tests, documentation. **Out:** any limit, any other function, the screens.

## Files or components
`db/migrations/versions/` (next free number), `db/tests/`, `docs/architecture/DATABASE_ARCHITECTURE.md`

## Security considerations
The change can only refuse more. Row-level security, the owner check and the step-up proof stay.

## Testing requirements
- Two connections, both orders: the withdrawal first and the approval waiting; the approval first and the withdrawal waiting.
- An approval that did not wait behaves as before.
- The downgrade restores the earlier function exactly.

## Acceptance criteria
- [ ] An approval that waited behind a withdrawal answers `superseded` and records nothing.
- [ ] In the other order the withdrawal cancels the pending approval, as today.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
DATABASE_ARCHITECTURE, progress register.

## Deliverables
The migration and its tests.

## Pull request expectations
Critical (approval of strategy configurations, migration): a draft PR that waits for the owner's "merge N".

## Risks and rollback
Low. Downgrade the migration.
