> **Status: DONE (PR #150, 7 Dec 2026).** Phases 3 to 9 development authorised (A37). Found in the independent review of PR #133 (#122), 7 Dec 2026. The repository file is the master.

# [TD-05] Measure and gate coverage of `engine/strategy/base.py` in CI

| Field | Value |
|---|---|
| ID | TD-05 |
| Phase | 3: Trading research and backtesting (technical debt from the #122 review) |
| State | **DONE** (PR #150, `6785d4b`, 7 Dec 2026): CI's `stack` job measures `engine/strategy/base.py` at 99% against the 95% gate |
| GitHub | #135 |
| Labels | `priority:medium`, `type:testing`, `area:devops`, `area:trading` |
| Severity | MEDIUM (evidence gap, not a defect) |
| Depends on | #122 (PR #133) merged |
| Requirements | CLAUDE.md engineering rules (coverage >= 95% for financial calculations), TESTING_STRATEGY.md |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `17b0320`. Not READY until the owner or Claude Web names it READY.

| Item | Value |
|---|---|
| Branch | `ci/135-strategy-base-coverage` |
| Prerequisites | #122 (DONE, PR #133). Independent of the running batch; if TD-04 (#134) has merged, its new tests count toward the figure |
| Owner approvals | Before starting: none. Before merging: **critical** (CI workflow change, #125): the owner's "merge N" |
| New dependency | None new: use `coverage==7.18.0`, the version already locked in `uv.lock`, installed into a throwaway container from a hash-pinned requirements file (`engine/strategy/container_tests/requirements-coverage.txt`, `--require-hashes`, wheel for the image's Python and platform). If the image's Python needs a different wheel, take the matching wheel of the same version and record its hash; if no matching wheel exists, stop and report |
| Image | The bot's image digest in `infra/compose/compose.yaml` is unchanged. Coverage is installed only in the `docker compose run --rm` test container, never in an image that runs the bot |
| Files (hypotheses) | `.github/workflows/ci.yml` (`stack` job step that runs the 40 container tests, around line 254), new `engine/strategy/container_tests/requirements-coverage.txt`, maybe a `.coveragerc` for the container run, `docs/tooling-inventory.md` (note the container use of `coverage`), `docs/development/TESTING_STRATEGY.md` |
| Facts from the code | Root `pyproject.toml` `[tool.coverage.run]` omits `*/engine/strategy/base.py` and `*/engine/strategy/container_tests/*` for the host `quality` job; keep that omit. The `stack` job runs `python -m unittest discover -s /opt/engine/strategy/container_tests -t /opt -v` inside the `freqtrade` service with `--entrypoint python` |

### Decisions
1. Run `python -m coverage run --branch --source=/opt/engine/strategy -m unittest discover ...` in the container, then `coverage report --include='*/engine/strategy/base.py' --fail-under=95 --show-missing`; write the report to `$GITHUB_STEP_SUMMARY`.
2. The gate is statement plus branch at 95%. If current coverage is below 95%, add tests in this PR; never lower the gate or exclude lines without a written reason the reviewer can check.
3. The pip install in the container uses `--no-deps --require-hashes --only-binary=:all:`.

### Failure modes
| Failure | Behaviour |
|---|---|
| Wheel hash mismatch | Step fails (no fallback to an unpinned install) |
| Coverage below 95% | Step fails with the missing-lines report |
| Container tests fail | Step fails as today |

### Test commands
```sh
docker compose -f infra/compose/compose.yaml run --rm --no-deps -T --entrypoint sh freqtrade -c "pip install --no-deps --require-hashes --only-binary=:all: -r /opt/engine/strategy/container_tests/requirements-coverage.txt && python -m coverage run --branch --source=/opt/engine/strategy -m unittest discover -s /opt/engine/strategy/container_tests -t /opt && python -m coverage report --include='*/engine/strategy/base.py' --fail-under=95 --show-missing"
python .github/scripts/governance_check.py
```
(Exact form may differ; the PR quotes the command that CI runs.)

### Acceptance criteria (in addition to those below)
- CI run shows the `base.py` figure and the gate; the figure replaces the NOT VERIFIED 99.3% in the progress register.
- Every existing required check still runs and passes.

### Evidence artefacts
CI run link with the job summary; the local lowering check described in the PR.

### Rollback
Revert the PR.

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
