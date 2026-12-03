# [S1-10] Exchange key permission checker

Labels: `priority:critical`, `type:security`, `area:trading`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Refuse any exchange key that has withdrawal, transfer or margin permission.

## 2. Background
FR-04 extended; CLAUDE.md never-list. The live check needs a Binance spot testnet key created and stored by the owner (blocker in docs/review-package.md).

## 3. Requirements
- Accept read plus spot trade only
- Refuse withdrawal, transfer, margin, futures
- Fail closed when permissions cannot be read

## 4. Files or modules likely affected
- libs/tradecore/keycheck.py
- tests/tradecore/

## 5. Dependencies
S1-06; owner-created testnet key for the final step

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Mocked responses for every combination
- The testnet key is read from the environment at run time, never written to disk or logs
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Every permission combination mocked; one run against the testnet key.

## 9. Acceptance criteria
- Every unsafe combination refused
- Unknown or unreadable permissions refused
- Testnet run passes

## 10. Required evidence of completion
Test output. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Any production key.

## 12. Related requirements and ADRs
FR-03, FR-04, A8

## 13. Priority and complexity
Priority: critical. Complexity: S.
