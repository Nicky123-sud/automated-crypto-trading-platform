# [TD-21] S4-09 re-checks the halt immediately before sending any entry order

| Field | Value |
|---|---|
| ID | TD-21 (N2) |
| Phase | 4: Risk and execution (note N2 from the review of PRs #193 and #194, 9 Dec 2026) |
| State | **Folded into S4-09** (batch 11e, 14 Dec 2026): its requirements are S4-09's A1.3 and TD-21 tests; #217 closes with S4-09's PR only when every criterion has evidence (the owner-run testnet case stays listed, not run) |
| GitHub | #217 (published 10 Dec 2026 with `.github/scripts/publish_phase_issues.sh 4 --apply`, TD-22; no `status:not-authorised` label, A37) |
| Labels | `priority:critical`, `type:security`, `area:risk`, `area:trading` |
| Depends on | S4-07a (#193), S4-09 |
| Requirements | ADR-007 (L2), FR-29, NEW-7 |

## Finding
S4-07a makes the risk service refuse every entry while an account or the platform is halted. It checks the halt when it decides. Between an approval and the moment the engine sends the order, a halt can be set: by the owner's emergency stop, the risk service's L1 or L2, or later the watchdog. Nothing yet stops an approved but unsent entry in that window.

## Requirements
1. Immediately before sending an **entry** order, the engine's risk client (S4-09) reads the persistent halt for its account and for the platform. If either is set, or the halt cannot be read, it does not send. It records the approval as unused with the reason `halted_before_send` or `halt_unknown`.
2. Exits and protective stops are never blocked by this check (ADR-007).
3. The read uses the same rule as the risk service: an unreadable halt is a halt (fail closed).
4. The check happens after any wait, and therefore after the approval, as late as possible before the exchange call. It is not a cached value from start-up.
5. On the testnet (A46), an integration test shows that an approval followed by a halt sends no entry.

## Tests
An approval followed by an account halt sends nothing. The same holds after a platform halt, and when the halt is unreadable. An exit during a halt is still sent. On the testnet, owner-run only, an approved entry with a halt set before send produces no order.

## Acceptance criteria
Part of S4-09's acceptance: no entry order is sent while halted, even with a valid approval.

## Evidence (S4-09 branch `feat/67-freqtrade-risk-client`, batch 11e)

| Requirement | Evidence |
|---|---|
| 1. Re-read the account and platform halt immediately before sending an entry; do not send if set or unreadable; reason `halted_before_send` or `halt_unknown` | `HttpRiskClient.approve` calls `POST /v1/halt-check` as its last step; `engine/tests/test_risk_http.py::test_an_approval_then_a_halt_or_an_unreadable_halt_sends_no_entry` (11 cases); in the image `test_risk_service_in_freqtrade.py::test_td21_an_approval_then_a_halt_sends_no_entry` |
| 2. Exits and stops never blocked | `test_risk_service_in_freqtrade.py::test_exits_never_call_the_service_even_while_halted` |
| 3. Unreadable halt is a halt | `risk/tests/test_halt_check.py::test_an_unreadable_halt_is_503_halt_unknown`, `test_halt_check_db.py::test_an_unreadable_halt_is_halt_unknown` |
| 4. As late as possible, not cached | the call happens inside `confirm_trade_entry`, after the approval checks (`test_risk_http.py::test_an_approval_gives_its_quantity_and_ids_then_the_halt_is_checked_last`) |
| 5. Testnet integration (owner-run) | **Not run** (no testnet order run is authorised); stays listed |

## Rollback
Revert with S4-09.
