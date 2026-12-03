# [S1-08] Public candle downloader with gap report

Labels: `priority:high`, `type:feature`, `area:trading`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Store 3 years of 1m, 5m, 1h and 1d candles for BTC/USDT and ETH/USDT from public data, idempotently.

## 2. Background
FR-06; pairs Approved (A13).

## 3. Requirements
- Public endpoint only, no key
- Gap report
- Idempotent: a rerun inserts zero rows
- Respect exchange rate limits

## 4. Files or modules likely affected
- engine/downloader/
- tests/engine/

## 5. Dependencies
S1-05

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Use exchange timestamps as the key
- Back off on rate-limit responses
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Unit tests with recorded responses; one real public run.

## 9. Acceptance criteria
- Row counts per pair and timeframe recorded
- Gap report produced
- Rerun inserts zero rows

## 10. Required evidence of completion
Row counts and gap report. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Live WebSocket prices (Sprint 2+).

## 12. Related requirements and ADRs
FR-05, FR-06, NFR-05

## 13. Priority and complexity
Priority: high. Complexity: M.
