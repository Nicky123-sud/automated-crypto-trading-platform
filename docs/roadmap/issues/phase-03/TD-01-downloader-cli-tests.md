# [TD-01] Unit tests for the candle downloader CLI and store

| Field | Value |
|---|---|
| ID | TD-01 (technical debt found in the 3 Dec 2026 baseline audit) |
| Phase | 3: Trading research and backtesting (prerequisite) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #58 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:medium`, `type:testing` |
| Depends on | Owner approval of Phase 3 |
| Requirements | FR-06, NFR-10 |

## Objective
Raise unit coverage of `engine/downloader/__main__.py` (78 statements) and `engine/downloader/store.py` (33 statements) from 0% to at least 90%. Today they run only in the CI `database` job and the evidence workflow.

## Business justification
Sprint 3 backtests depend on the candle store. A regression in argument parsing, retry logic or upsert behaviour would surface only in a long evidence run.

## Technical requirements
- CLI tests with a fake HTTP opener and a fake store: argument validation, approved pairs only, retry on checksum mismatch, gap report output.
- Store tests through a fake connection, and through the real database in the CI `database` job: idempotent upsert, NUMERIC round-trip.

## Implementation scope
**In:** tests only.
**Out:** behaviour changes. A defect found gets its own fix commit.

## Files or components
`engine/tests/test_downloader_cli.py`, `db/tests/test_candle_store.py` (extend).

## Security considerations
Public data only.

## Testing requirements
Coverage of at least 90% for both modules, shown in CI.

## Acceptance criteria
The coverage report shows at least 90% for both files, and all tests pass.

## Definition of done
The general DoD.

## Documentation updates
The progress register.

## Pull request expectations
Branch `test/<issue>-downloader-cli`.

## Risks and rollback
None. Tests only.
