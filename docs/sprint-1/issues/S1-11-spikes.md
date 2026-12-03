# [S1-11] Spikes: Freqtrade entry paths (M18) and testnet stop orders (M19)

Labels: `priority:high`, `type:research`, `area:trading`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Answer with evidence whether every Freqtrade entry path reaches the risk callback, and how exchange-side stops behave on the testnet.

## 2. Background
ADR-001 and ADR-003 depend on M18; FR-20 depends on M19.

## 3. Requirements
- ADR-009 (M18) and ADR-010 (M19) with reproduction steps

## 4. Files or modules likely affected
- docs/adr/
- spikes/

## 5. Dependencies
S1-04; S1-10 for M19

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Testnet only; no live venue
- Record versions tested
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Reproduction scripts.

## 9. Acceptance criteria
- Two ADRs with evidence, not opinion
- Any path that bypasses the callback is listed with a mitigation

## 10. Required evidence of completion
Two ADR files. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Fixing Freqtrade itself.

## 12. Related requirements and ADRs
ADR-001, ADR-003, FR-20

## 13. Priority and complexity
Priority: high. Complexity: M.
