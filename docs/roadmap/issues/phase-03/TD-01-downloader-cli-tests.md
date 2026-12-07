# [TD-01] Unit tests for the candle downloader CLI and store

| Field | Value |
|---|---|
| ID | TD-01 (technical debt found in the 3 Dec 2026 baseline audit) |
| Phase | 3: Trading research and backtesting (prerequisite) |
| State | **READY** (marked by the owner, 7 Dec 2026, A38 second batch). Refined 7 Dec 2026 (PR #146) |
| GitHub | #58 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:medium`, `type:testing` |
| Depends on | Owner approval of Phase 3 |
| Requirements | FR-06, NFR-10 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `17b0320`. Phase 3 development is authorised (A37), so the "NOT AUTHORISED" state above is superseded. Not READY until the owner or Claude Web names it READY.

| Item | Value |
|---|---|
| Branch | `test/58-downloader-cli` |
| Prerequisites | None open (Phase 3 authorised, A37) |
| Owner approvals | Before starting: none. Before merging: non-critical (tests only, no workflow change, no new package): self-merge when CI is green, the branch is current and Claude Web's review recommends the merge |
| Files (hypotheses) | New `engine/tests/test_downloader_cli.py`, new or extended `engine/tests/test_downloader_store.py`, `db/tests/` (real-database store tests run in the existing `database` job); `docs/progress-register.md` |
| Facts from the code | `engine/downloader/__main__.py` holds `APPROVED_PAIRS = ("BTC/USDT", "ETH/USDT", "BNB/USDT")`, timeframes `1m 5m 1h 1d`, and refuses other pairs with `parser.error`. The spec's statement counts (78 and 33) are from 3 Dec; re-measure |

### Decisions
1. No network: the HTTP opener and checksum source are injected fakes. No behaviour change; a defect found gets its own commit with a regression test and is named in the PR.
2. BNB/USDT is covered (A30).
3. Coverage is shown in CI by a test-step command already run by the `quality` job, or by a `pytest --cov` invocation in the PR description quoting CI's output. If showing it in CI needs a workflow edit, stop: that is a critical change and goes to the owner.

### Test commands
```sh
uv run pytest -q engine/tests/test_downloader_cli.py engine/tests/test_downloader_store.py --cov=engine.downloader --cov-branch --cov-report=term-missing
REQUIRE_DB=1 uv run pytest -q db/tests
uv run ruff check . && uv run mypy
```

### Acceptance criteria (in addition to those below)
- `engine/downloader/__main__.py` and `engine/downloader/store.py` each at or above 90% (branch coverage on), quoted from real output.
- Other-pair refusal, retry on checksum mismatch, idempotent upsert (second run inserts zero rows) and NUMERIC round-trip without float are each tested.

### Rollback
Revert the PR.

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
