# [TD-27] Bandit scans all of the platform's Python code (engine, risk, backtest)

| Field | Value |
|---|---|
| ID | TD-27 |
| Phase | 2 (CI hardening; it covers code of every phase). Batch 9, Track C |
| State | READY (batch 9, named by the owner in the prompt of 10 Dec 2026); filed in step 0 |
| GitHub | #222 (published 10 Dec 2026 with `publish_phase_issues.sh`, batch 9 step 0) |
| Labels | `priority:high`, `type:security`, `area:devops` |
| Depends on | None |
| Requirements | NEW-5 (independent security verification), NFR-03 |

## Business outcome
Every Python package that can touch an order, a key or the risk decision is scanned by Bandit on every PR, not only the API and the libraries.

## Finding
The CI step `security (gitleaks, bandit, semgrep, pip-audit)` runs `bandit -r libs api .github/scripts -x '*/tests/*'`. `engine/` (order execution since S4-10, keycheck, the recorder and downloader), `risk/src` (the risk service) and `backtest/src` are not scanned by Bandit. Semgrep and CodeQL run on them, but Bandit's Python rules (subprocess, hashing, random, XML, binding, temp files) do not.

## Scope
1. Extend the Bandit step to `engine`, `risk/src` and `backtest/src`, tests still excluded (`-x '*/tests/*'`). `engine/strategy/container_tests` counts as tests.
2. Fix every finding in code.
3. A `# nosec` only where the code is right as written: it names the finding (`# nosec B603`) and gives a one-line reason, and each one is listed in the PR. Never to get a green pipeline (CLAUDE.md).

## Out of scope
Changing Bandit's version or configuration, other scanners, and any finding in code not reached by the step.

## Prerequisites
None. Owner approval: the batch 9 prompt (10 Dec 2026). Critical, because it changes a security workflow, but it only tightens.

## Files likely affected (hypotheses until verified)
`.github/workflows/ci.yml` (the Bandit step); modules under `engine/`, `risk/src`, `backtest/src` with findings; `docs/development/CI_CD_STRATEGY.md`; `docs/progress-register.md`.

## API and data contracts
None.

## Security and financial impact
Security: more code under a static check; no rule is relaxed. Financial: none. A fix must not change behaviour, and the existing tests show that.

## Failure modes
- A finding cannot be fixed without changing behaviour: stop and report it, with the rule and the line, rather than suppress it.
- The step fails on a path that does not exist: the step fails (CI red), never skipped.

## Implementation steps
1. Run the widened command locally and list every finding by rule and file.
2. Fix each one, smallest change first; add a `# nosec` with a reason only where the code is right as written.
3. Widen the CI step in the same PR, so CI proves the result.

## Migration and backward compatibility
None.

## Tests
The existing suites (engine, risk, backtest, db) must pass unchanged. CI's Bandit step is the test for the new coverage.

## Test commands
`uv run --locked bandit -r libs api .github/scripts engine risk/src backtest/src -x '*/tests/*'`; the full CI suite.

## Acceptance criteria
- The CI Bandit step scans `libs api .github/scripts engine risk/src backtest/src` (tests excluded) and passes on the head commit.
- Every `# nosec` added names its rule and reason, and is listed in the PR.
- No test was changed to make a finding go away.

## Evidence
The local Bandit output before and after; the CI run link.

## Documentation
`docs/development/CI_CD_STRATEGY.md` (what Bandit scans); the progress register.

## Rollback
Revert the PR. The step returns to its old paths, and the code fixes stay harmless.

## Owner approvals
Before starting: the batch 9 prompt. Before merging: critical (security workflow), the owner's own "merge N".

## Definition of done
The general DoD. Bandit green over every listed path in CI.
