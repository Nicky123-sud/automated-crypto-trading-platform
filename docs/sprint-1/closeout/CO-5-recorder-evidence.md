# [CO-5] S1-09 closeout: record the recorder evidence

## Ticket control

| Field | Value |
|---|---|
| ID | CO-5 |
| Phase / sprint | Phase 1 / Sprint 1 closeout |
| State | **DONE** (4 Dec 2026): run 47004145959 finished at 00:47 UTC with all five segments successful; the owner accepted the format (O19, 01:54 UTC) and merged PR #26 at 02:00 UTC (`07c183c`) |
| GitHub | Issue #10, PR #26 |
| Source requirements | FR-05 (L2 order book, ADR-005), NEW-2 (calibration data) |
| Branch | `feat/10-orderbook-recorder`, the existing PR |
| Owner approvals | O19 (accept five segments as "24 hours unattended"); merge after a detailed review (exchange integration) |

## Business outcome
Proves that the recorder runs unattended, reconnects, and stores snapshots with exchange timestamps. This is the data that Phase 7 slippage calibration needs.

## Scope
**In:**
- From each segment's job summary and artefact, record: rows per table and pair, first and last exchange timestamps, the largest gap, the reconnect count, and the handover gaps between segments.
- Add the S1-09 progress entry on PR #26.
- Mark PR #26 ready, and give the owner a detailed review summary.

**Out:**
- Code changes, unless a defect is found. A defect gets its own fix commit with tests.
- Merging.

## Prerequisites
The run has finished: all five segments are completed, whatever their conclusion.

## Files likely affected (hypothesis)
`docs/progress-register.md` on the PR #26 branch.

## Contracts
`engine/recorder/report.py` output: rows, first, last and max gap per pair.

## Security and financial impact
Public data only. No keys.

## Failure modes
| Failure | Behaviour |
|---|---|
| A segment failed | Record it as a failure with its logs; do not hide it. The owner decides whether to rerun |
| A gap exceeds a segment's resync tolerance | Record the gap as a limitation |

## Implementation steps
1. Run `gh api repos/<repo>/actions/runs/47004145959/jobs` and download each segment summary.
2. Compile a table with one row per segment, plus totals.
3. Add the progress entry, push to `feat/10-orderbook-recorder`, and wait for CI.
4. Mark the PR ready and post the detailed review to the owner, noting the O19 decision.

## Tests and commands
The standard commands. The recorder unit tests must stay green.

## Acceptance criteria
- The evidence table covers five segments, totalling at least 24 h of recording, or is labelled for exactly what it covers.
- Reconnects are logged.
- Snapshots carry exchange timestamps.

## Evidence artefacts
Run and job links, the table, and the CI link.

## Docs and register updates
The progress register, BACKLOG.md, and the traceability row FR-05.

## Rollback
Revert the commit.

## Definition of done
The general DoD, the owner's O19 decision recorded, and PR #26 merged by the owner.
