# [S1-05] Baseline database schema and migrations

Labels: `priority:high`, `type:feature`, `area:backend`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Create the baseline schema through migrations, with an append-only audit log and a persistent halt state.

## 2. Background
FR-31 requires append-only audit, NEW-7 a halt that survives restarts. Schema changes only through migrations (CLAUDE.md).

## 3. Requirements
- Alembic baseline: candles (hypertable), orderbook_snapshots, audit_log, risk_events, capital_ledger, halt_state
- App role has INSERT/SELECT only on audit_log
- Up and down migrations

## 4. Files or modules likely affected
- db/migrations/
- db/roles.sql
- tests/db/

## 5. Dependencies
S1-04

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Money columns use NUMERIC, never float
- Grants created by migration, not by hand
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Apply, roll back, re-apply; an UPDATE and a DELETE on audit_log as the app role must fail; halt_state survives a container restart.

## 9. Acceptance criteria
- Migrations apply and roll back cleanly
- The grant test proves no UPDATE or DELETE on audit_log
- halt_state value persists across restart

## 10. Required evidence of completion
Migration test output. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Hash-chaining (Sprint 2).

## 12. Related requirements and ADRs
FR-31, NEW-7, NFR-06

## 13. Priority and complexity
Priority: high. Complexity: M.
