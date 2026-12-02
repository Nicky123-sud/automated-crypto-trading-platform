# [S1-04] Local Docker stack with dry-run-only Freqtrade

Labels: `priority:high`, `type:feature`, `area:infrastructure`, `area:trading`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
One command brings up Postgres with TimescaleDB, Redis and pinned Freqtrade, and the stack refuses to start in live mode.

## 2. Background
ADR-001: Freqtrade pinned, dry-run only until Gate G3. CLAUDE.md forbids `dry_run: false`.

## 3. Requirements
- docker compose with health checks
- Freqtrade image pinned by digest
- Config validator that exits non-zero if `dry_run` is false or force-entry is enabled

## 4. Files or modules likely affected
- infra/compose/
- engine/config/
- engine/validate_config.py

## 5. Dependencies
S1-02

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- The validator runs before Freqtrade starts, as the container entrypoint
- No exchange key is needed: public data only
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Health checks; a test config with `dry_run: false` must be refused.

## 9. Acceptance criteria
- All health checks pass
- Start with `dry_run: false` is refused with a clear log line
- Force-entry disabled in config

## 10. Required evidence of completion
Health output and the refused-start log. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Any key. Any order.

## 12. Related requirements and ADRs
ADR-001, FR-18, NFR-10

## 13. Priority and complexity
Priority: high. Complexity: M.
