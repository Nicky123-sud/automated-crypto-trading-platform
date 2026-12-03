# [S3-10] Private storage for results and parameters

| Field | Value |
|---|---|
| ID | S3-10 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #56 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:security`, `area:infrastructure`, `needs:owner-decision` |
| Depends on | Owner decision on the storage location |
| Requirements | CLAUDE.md public-repository rule |

## Objective
Give backtest results, tuned parameters and (later) trained models a private, versioned, integrity-checked home outside the public Git repository.

## Business justification
The repo is public (A11). Committing tuned parameters or results would publish the strategy edge and, later, balances.

## Technical requirements
- The owner chooses one option:
  - (a) a local encrypted directory outside the repo, backed up by the owner (no cost);
  - (b) a private S3 bucket, which needs cloud spend approval;
  - (c) a separate **private** GitHub repository.
  
  Until the owner decides, option (a) is the default: a path from `RESEARCH_STORE` in the environment.
- `backtest.store.put(kind, obj) -> sha256` and `get(sha256)`; content-addressed; a manifest with timestamp and inputs hash.
- `.gitignore` covers the default local path. A governance check refuses tracked files under `results/`, `models/` or `*.params.json`.

## Implementation scope
**In:** store API, local backend, gitignore and governance rule.
**Out:** an S3 backend (only after spend approval).

## Files or components
`backtest/src/backtest/store.py`, `.gitignore`, `.github/scripts/governance_check.py`, tests.

## Dependencies
Owner decision (default (a)).

## Security considerations
Integrity is verified by hash on every read. Nothing sensitive is committed.

## Testing requirements
- Put/get round trip; tampering is detected.
- The governance check fails on a tracked file in a forbidden path (negative test).

## Acceptance criteria
The store works locally, and the governance check blocks a planted results file.

## Definition of done
Global definition of done.

## Documentation updates
`docs/security/SECRETS_MANAGEMENT.md` (data classification), [DEVELOPMENT_SETUP.md](../../../development/DEVELOPMENT_SETUP.md).

## Pull request expectations
Branch `feat/<issue>-research-store`.

## Risks and rollback
The owner's local disk is a single copy; the owner must back it up. Rollback: revert.
