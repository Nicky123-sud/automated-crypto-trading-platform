# [S1-09] L2 order-book and trade recorder

Labels: `priority:medium`, `type:feature`, `area:trading`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Start accumulating L2 order-book snapshots and trades for later fill-model calibration.

## 2. Background
ADR-005 needs weeks of book data before paper trading.

## 3. Requirements
- Public WebSocket only
- Reconnect with backoff, logged
- Snapshots stored with exchange timestamps

## 4. Files or modules likely affected
- engine/recorder/
- tests/engine/

## 5. Dependencies
S1-05

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Runs locally; no AWS
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Unit tests with recorded messages; a 24-hour unattended run.

## 9. Acceptance criteria
- 24 hours unattended
- Reconnects logged
- Snapshots stored with exchange timestamps

## 10. Required evidence of completion
Log extract and row counts. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Hosting the recorder in AWS.

## 12. Related requirements and ADRs
FR-05, NEW-2, ADR-005

## 13. Priority and complexity
Priority: medium. Complexity: M.
