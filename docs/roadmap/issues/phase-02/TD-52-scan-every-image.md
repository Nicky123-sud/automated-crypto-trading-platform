# [TD-52] Scan the risk, marketfeed and practicefeed images as well

| Field | Value |
|---|---|
| ID | TD-52 (filed as TD-50 on 25 Dec 2026; renumbered the same day because #364 has that ID) |
| Phase | 2: Backend and dashboard |
| State | **IN REVIEW**: named READY for the 25 Dec 2026 run (lane 3, S1) |
| GitHub | #363 |
| Labels | `priority:medium`, `type:security`, `area:infra` |
| Depends on | S2-11 (#45, PR #181) |
| Requirements | NFR-03, A43 |

## Objective
Every image we build is scanned by Trivy on every pull request, not only `api` and `web`.

## Business justification
The risk service decides whether a trade may be placed. A known vulnerability in its image should block a merge as it does for the dashboard.

## Background
The CI job `images` builds and scans `api` and `web`. `risk/Dockerfile`, `engine/marketfeed/Dockerfile` and `engine/practicefeed/Dockerfile` use the same Python base, but nothing scans the images built from them.

## Detailed instructions
1. In `.github/workflows/ci.yml`, build the three images in the `images` job and add them to its scan loop, with the same flags.
2. Fix findings by moving to an official base image or a fixed package. No `.trivyignore` entry without the owner's decision.
3. Report the Freqtrade image separately and without blocking: we do not build it.

## Scope
**In:** the steps above. **Out:** new scanners, image signing.

## Security considerations
Adds coverage only. Job permissions stay `contents: read`.

## Testing requirements
- The job summary shows a count for each of the five images.
- `engine/tests/test_ci_scan_gates.py` passes unchanged.

## Acceptance criteria
- [ ] Five images scanned, 0 fixable CRITICAL or HIGH in each.
- [ ] A finding in any of the five fails the `images` job.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
`docs/tooling-inventory.md` and the progress register.

## Deliverables
The workflow change and a green run.

## Pull request expectations
One draft PR. Critical (CI and security workflow): waits for the owner's "merge N".

## Risks and rollback
The job takes longer. Revert the PR.
