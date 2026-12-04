# [CO-7] Resolve issue #29 (CodeQL clear-text-logging alerts)

## Ticket control

| Field | Value |
|---|---|
| ID | CO-7 |
| Phase / sprint | Phase 1 / Sprint 1 closeout |
| State | BLOCKED: PR #34 merged on 3 Dec 2026 (O20: fix-forward). Closes when the owner confirms CodeQL shows both alerts fixed on `main` |
| GitHub | Issue #29 |
| Source requirements | NEW-5 |
| Branch | `security/29-codeql-taint-names` (option 2) |
| Owner approvals | O20; merge after a detailed review (security) |

## Business outcome
Keeps the alert list clean and truthful. A false positive is either fixed so that the scanner understands the code, or dismissed with a written reason. It is never silently ignored.

## Scope (option 2, recommended)
**In:**
- In `engine/keycheck/__main__.py`, rename the environment-variable *name* constants. For example, `_SECRET_VAR` becomes `_SECRET_ENV_NAME`.
- In `.github/scripts/governance_check.py`, print a fixed label string, so the scanner no longer infers taint.
- The printed output stays byte-for-byte identical, and the tests prove it.

**Out:**
- Changing behaviour.
- Suppression comments.
- Dismissing alerts. That is option 1, which the owner does in GitHub if chosen.

## Failure modes
If the alerts remain after the change, report it. Do not add suppressions without the owner's written reason.

## Tests
- Snapshot tests of the exact stderr and stdout for the missing-variable and network-error paths in the key checker.
- The governance-check output for a planted fake key matches the previous text.

## Test commands
The standard commands. After the merge, check CodeQL's next run on `main`.

## Acceptance criteria
- Both alerts are closed by the code change, with output unchanged; or the owner dismisses them with the written reason in #29.

## Evidence artefacts
The CodeQL run link and the test output.

## Docs and register updates
The progress register, BACKLOG.md and SECURITY_CONTROLS.md.

## Rollback
Revert the commit.

## Definition of done
The general DoD, and issue #29 closed by the owner.
