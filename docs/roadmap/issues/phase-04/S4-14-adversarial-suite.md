# [S4-14] Adversarial test suite

| Field | Value |
|---|---|
| ID | S4-14 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #72 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `type:testing` |
| Depends on | S4-02..S4-13 |
| Requirements | NEW-5 (adversarial layer), blueprint A4 |

## Part A (refined by Claude Web, batch 11 step 0.3, 11 Dec 2026)
**Scope:** adversarial cases against what is merged today: the risk service (S4-02), equity and
the floor (S4-03), daily loss (S4-05), the persistent halt (S4-07a) and its hardening (TD-17 to
TD-20). Replayed or forged signatures, oversized and malformed bodies, cross-account request-id
reuse, sizing smuggled into the request, halt races, and floor and daily-loss boundary abuse.
Goals 1, 2, 3 (order side), 6, 7, 8 and 9 above need S4-09 to S4-13 and are **Part B**.

**How:** tests only, in `risk/tests/test_adversarial_auth.py` (no database; the decision step is a
spy, so "never reached a decision" is asserted directly) and `risk/tests/test_adversarial_db.py`
(PostgreSQL as `risk_login`). Both run in the existing CI step "Risk service tests with coverage
gate", so no workflow changes (the separate required CI job is Part B, a critical change).
Each test names its GOAL. A case that finds a real defect is not marked xfail or skipped: the fix
is a separate critical PR, and public text names only the class until it is fixed.

**Acceptance (Part A):** every case green on `main` plus the PR; a mutation check per control
(breaking it makes at least one case fail), listed in the PR; `riskengine` coverage unchanged or
higher. "Refs #72" (Part B closes it).

## Objective
A separate test suite, written from an attacker's point of view, where each test states a goal and proves the system refuses it.

## Business justification
Unit tests show that features work. Adversarial tests show that abuse fails. The blueprint makes them one of four independent security layers.

## Technical requirements
`tests/adversarial/`, one module per goal, each starting with a docstring `GOAL:`:
1. Trade vault funds: the key has no access, and the sweep cannot be automated.
2. Bypass the risk service: a strategy override is rejected; force entry and position adjustment are refused by the guard; a callback exception means no trade.
3. Replay or duplicate an order: deterministic IDs and lookup leave exactly one order.
4. Clear a halt without Owner: the database trigger blocks it, the API matrix denies it, and a replayed WebAuthn assertion fails.
5. Exceed a limit through config: the ceiling guard refuses values above 0.5%, 10% and 2%.
6. Enable live mode: the guard refuses `dry_run: false` and live hosts.
7. Log a secret: inject a key-like value into every logger path and assert redaction.
8. Raise risk without the delay: a risk-increasing configuration is not effective before 24 h.
9. Unexplained order on the exchange: the reconciler halts.

Runs in CI as its own job, required by `governance-checks`.

## Implementation scope
**In:** suite, CI job.
**Out:** fixes, filed as separate issues if any test exposes a gap.

## Files or components
`tests/adversarial/*.py`, `.github/workflows/ci.yml`.

## Dependencies
S4-02..S4-13.

## Security considerations
Public repo: tests show that attacks fail; they do not document working exploits against unfixed code.

## Testing requirements
This issue *is* tests. Each goal also has a mutation check, documented in the PR: temporarily breaking the control makes the test fail.

## Acceptance criteria
- All 9 goals are covered and green.
- Mutation evidence for each.
- The CI job is required.

## Definition of done
Global definition of done.

## Documentation updates
[THREAT_MODEL.md](../../../security/THREAT_MODEL.md) (each threat links to its adversarial test), [TESTING_STRATEGY.md](../../../development/TESTING_STRATEGY.md).

## Pull request expectations
Branch `test/<issue>-adversarial`.

## Risks and rollback
None. Tests only.
