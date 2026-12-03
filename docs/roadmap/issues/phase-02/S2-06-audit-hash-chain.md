# [S2-06] Hash-chained audit log and verifier

| Field | Value |
|---|---|
| ID | S2-06 |
| Phase | 2: Backend and owner dashboard |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #40 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `area:backend` |
| Depends on | S2-02 |
| Requirements | FR-31 (Provisional: grants plus hash-chaining) |

## Objective
Make `audit_log` tamper-evident: each row stores the hash of the previous row, computed in the database, with a verifier that detects any edit, deletion or reorder.

## Business justification
Grants stop the application from editing history (S1-05), but a database superuser could. A chain makes tampering detectable, which matters for incident reports and the external review.

## Technical requirements
- Migration 0003 adds `prev_hash BYTEA`, `hash BYTEA NOT NULL` and a BEFORE INSERT trigger: `hash = sha256(prev_hash || canonical_json(row))`. It serialises inserts with an advisory lock.
- Canonical JSON: sorted keys, UTC ISO timestamps, no floats (the writer rejects them).
- `python -m tradeapi.audit.verify` walks the chain and reports the first broken link.
- `tradeapi.audit.write(actor, action, details)` is the only writer.

## Implementation scope
**In:** migration, trigger, writer, verifier, verification in CI against the test database.
**Out:** external anchoring of the head hash (S7-04).

## Files or components
`db/migrations/versions/0003_audit_hash_chain.py`, `api/src/tradeapi/audit/{write,verify}.py`, tests.

## Dependencies
S2-02.

## Security considerations
A superuser could recompute the whole chain. The limitation is documented; daily head-hash anchoring is the mitigation in S7-04.

## Testing requirements
- Database tests: insert N rows and the chain verifies.
- Tampering cases, each detected at the right row: an UPDATE as superuser, a DELETE as superuser, and a reorder.
- Concurrency: 50 parallel inserts and the chain is still valid.

## Acceptance criteria
The verifier detects each tamper case. `api_app` and `trading_app` still cannot UPDATE or DELETE.

## Definition of done
Global definition of done, with `database` job evidence.

## Documentation updates
`docs/architecture/DATABASE_ARCHITECTURE.md`, `docs/security/SECURITY_CONTROLS.md`.

## Pull request expectations
Branch `feat/<issue>-audit-chain`.

## Risks and rollback
The trigger adds insert latency (acceptable at audit volume). Downgrade drops the columns and the trigger.
