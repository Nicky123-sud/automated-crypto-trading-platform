# [TD-26] Overview: guard the unavailable-data behaviour (never fabricate values) and halt visibility

| Field | Value |
|---|---|
| ID | TD-26 |
| Phase | 2 (frontend follow-up to S2-10). Frontend track (A59) |
| State | FILED (10 Dec 2026). Not READY: Claude Web marks READY |
| GitHub | #211 |
| Labels | `priority:high`, `type:testing`, `area:frontend` |
| Depends on | S2-10 (#44, PR #170) merged. Best done before or with TD-23 to TD-25 |
| Requirements | Owner review of the #170 screenshots (10 Dec 2026, 15:04 UTC), item 4 and the HALTED note; CLAUDE.md "never present simulated data as real" |

## Business outcome
Layout and label work (TD-23 to TD-25) can never quietly start showing made-up portfolio values or hide a halt. Missing data stays visibly unavailable.

## Finding
#170 shows UNAVAILABLE when a portfolio value or metric cannot be read, and shows HALTED account and platform states. The owner wants that preserved; today it rests on the S2-10 tests alone, with no test that names it as a rule for later UI changes.

## Scope
1. Regression tests for the Overview: for every key metric and the portfolio value, an unreadable or missing input renders the unavailable label and no number (no zero, no placeholder, no last-known value presented as current).
2. Tests that HALTED account and platform states render a visible banner or badge in every layout (narrow and wide), and that no UI control on the Overview starts trading, clears a halt or changes permissions.
3. A short rule in the dashboard docs: "unavailable means no value; never substitute a value; HALTED is always visible".

## Out of scope
Any change to halt behaviour, the risk service, trading permissions or data sources.

## Prerequisites
#170 merged. No new dependency.

## Files likely affected (hypotheses until verified)
`web/src/features/overview/Overview.test.tsx`, `web/src/features/overview/view.test.ts`, a dashboard doc under `docs/` (for example `docs/architecture/SYSTEM_ARCHITECTURE.md` dashboard section).

## API and data contracts
None.

## Security and financial impact
Protects against presenting simulated or missing data as real (CLAUDE.md never-list). No CSP change.

## Failure modes
A test that only checks for the word "unavailable" could pass while a number is also shown: tests check both the label and the absence of a numeric value.

## Tests
As in scope; Vitest component and view tests.

## Acceptance criteria
- Tests fail if any Overview metric shows a number when its input is unavailable.
- Tests fail if HALTED account or platform state is not visible at narrow or wide layouts.
- The rule is written in the dashboard docs.
- web CI green.

## Definition of done
Acceptance criteria met with CI evidence; progress register updated.

## Docs
Dashboard doc rule; progress register entry.

## Deliverables
Tests and a doc line.

## PR requirements
Draft PR from `test/<issue>-unavailable-guard`, template filled. Non-critical (tests and docs).

## Risks and rollback
None (tests only). Revert the PR.
