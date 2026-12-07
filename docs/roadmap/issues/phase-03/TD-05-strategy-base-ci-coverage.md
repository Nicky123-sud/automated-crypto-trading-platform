> **Status: SPEC.** Phases 3 to 9 development authorised (A37). Found in the independent review of PR #133 (#122), 7 Dec 2026. The repository file is the master.

# [TD-05] Measure and gate coverage of `engine/strategy/base.py` in CI

| Field | Value |
|---|---|
| ID | TD-05 |
| Phase | 3: Trading research and backtesting (technical debt from the #122 review) |
| State | SPEC. Not READY: Claude Web refines it and marks it READY |
| GitHub | #135 |
| Labels | `priority:medium`, `type:testing`, `area:devops`, `area:trading` |
| Severity | MEDIUM (evidence gap, not a defect) |
| Depends on | #122 (PR #133) merged |
| Requirements | CLAUDE.md engineering rules (coverage >= 95% for financial calculations), TESTING_STRATEGY.md |

## Objective
Make CI measure the coverage of the strategy base (risk callback, sizing, stop and the `stop_missing` exit) and fail below 95%, instead of relying on a local tracer.

## Background
- `pyproject.toml` (about line 70) omits `*/engine/strategy/base.py` and `*/engine/strategy/container_tests/*` from the coverage gate, because they import `freqtrade`, which exists only in the pinned image.
- The CI `stack` job runs the 40 container tests inside the image (`Ran 40 tests ... OK` on PR #133), but measures no coverage. The image has no `coverage` package.
- PR #133 reports 99.3% from a local stdlib tracer. That figure is NOT VERIFIED by CI.

## Technical requirements
1. Run the container tests under `coverage` inside the pinned image in the `stack` job. Options for refinement: a hash-pinned `coverage` wheel installed into the container at test time, or a small derived image built in CI from the pinned digest. No change to the image digest used for the bot.
2. Gate `engine/strategy/base.py` at `--fail-under=95` (statement and branch), and print the report to the job summary.
3. Keep the existing omit for the host `quality` job (freqtrade is not importable there).
4. Record `coverage` (dev only, pinned version and hash) in `docs/tooling-inventory.md`.

## Tests and evidence
- CI run link showing the coverage report for `base.py` and the gate.
- A deliberate local check that lowering coverage below 95% fails the step (described in the PR, not committed).

## Acceptance criteria
- The `stack` job reports `base.py` coverage and fails below 95%.
- No required check is removed or weakened; the bot's image digest is unchanged.

## Definition of done
Global definition of done; TESTING_STRATEGY.md and the progress register updated.

## Security and financial impact
Critical change under A34/#125 (CI workflow and a new dev dependency): the owner approves the dependency and merges.

## Rollback
Revert the PR.
