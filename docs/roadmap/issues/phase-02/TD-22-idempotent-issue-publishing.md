# [TD-22] Idempotent issue publishing: match by spec ID, read TD specs, dry run by default

| Field | Value |
|---|---|
| ID | TD-22 |
| Phase | 2 (tooling; the script serves every phase). Batch 8b, Track A, before S4-05 |
| State | FILED (10 Dec 2026). Work authorised by the owner in the batch 8b prompt (option A); Claude Code does not set READY |
| GitHub | #201 |
| Labels | `priority:medium`, `type:governance`, `area:devops` |
| Depends on | None |
| Requirements | A25 (every phase's specs are published as issues), A37 (Phases 3 to 9 authorised), A47 (no automatic merges) |

## Business outcome
The owner and Claude Web can publish new ticket specs (S and TD) for any phase, and run the publisher again without creating a duplicate issue.

## Finding
In batch 8 (sync PR #199) the dry run of `.github/scripts/publish_phase_issues.sh 4`:
- listed none of TD-18 to TD-21, because the script reads only `S*.md`;
- offered to create `[S4-08] L3 kill switch…`, a duplicate of #66: the spec's title changed when it was refined, and the script matches exact titles only;
- would add `status:not-authorised` to every new issue, although Phases 3 to 9 are authorised (A37).

## Scope
1. Read every spec file of the phase folder: `S*.md` and `TD-*.md`.
2. A spec counts as published when any issue, open or closed, has a title that starts with the same `[ID]` (for example `[S4-08]`). An identical title is no longer required. This removes the S4-08 duplicate with no special case.
3. Fetch existing issues with REST paging: `gh api 'repos/{owner}/{repo}/issues?state=all&per_page=100&page=N'` until a page is empty. Pull requests are skipped.
4. Dry run by default. Issues are created only with an explicit `--apply` flag. A second run creates nothing.
5. `status:not-authorised` is added only with `--not-authorised`, never by default.
6. The logic lives in a small Python module (standard library only, no new dependency), with a thin shell wrapper at the existing path.
7. Report title mismatches (the ID exists but the issue title differs from the spec's title) without changing any issue.

## Out of scope
Renaming #66 or any other issue (only on the owner's word). Editing labels. Publishing anything as part of this PR: publishing happens after the merge.

## Prerequisites
None. Owner approval of option A: given in the batch 8b prompt (10 Dec 2026).

## Files likely affected (hypotheses until verified)
`.github/scripts/publish_phase_issues.sh` (wrapper), new `.github/scripts/publish_issues.py`, new tests under `.github/scripts/tests/` or `tests/tooling/`, `docs/progress-register.md`.

## API and data contracts
None (GitHub issues only, through `gh`).

## Security and financial impact
None financial. The script calls `gh` with argument lists (no shell), reads only the repository's spec files and creates issues only with `--apply`. It never edits or closes issues.

## Failure modes
- `gh` fails or returns a non-list page: stop with an error and create nothing.
- A spec has no `[ID]` title or no Labels row: stop with an error that names the file, before any issue is created.
- Two specs with the same ID: stop with an error.

## Implementation steps
1. The module: spec parsing, paged issue fetch, a plan (skip, create, mismatch), apply.
2. The wrapper keeps the old command line (`<phase> [--apply]`).
3. Tests with a fake `gh` runner.

## Migration and backward compatibility
`--apply` keeps its meaning. One change in behaviour: `status:not-authorised` is no longer added unless asked for.

## Tests
pytest with a fake `gh` runner:
- an existing issue is skipped;
- a missing spec is created;
- a title that changed while the ID exists is skipped and reported (the S4-08 case);
- two runs in a row: the second creates nothing;
- paging stops at the first empty page, and pull requests are ignored;
- `status:not-authorised` is added only with the flag;
- a malformed spec stops the run before any creation.

## Test commands
`uv run --locked pytest .github/scripts/tests -q`; `uv run --locked ruff check --no-cache .github/scripts`; `uv run --locked mypy` (if the path is covered).

## Acceptance criteria
- `publish_phase_issues.sh 4` (dry run) lists exactly the unpublished Phase 4 specs, including TD-18 to TD-21, and does not list S4-08.
- Running with `--apply` twice creates each issue once.
- All the tests above pass in CI.

## Evidence
The CI run link; the Phase 4 dry run output after the merge.

## Documentation
The script's header text and the progress register.

## Rollback
Revert the PR. The old script is restored, and no issue is changed.

## Owner approvals
Before starting: given (option A). Before merging: the owner's "merge N" (A47).

## Definition of done
The general DoD, plus the post-merge Phase 4 publication of TD-18 to TD-21, with their numbers recorded in a docs PR.
