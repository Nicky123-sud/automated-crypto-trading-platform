# [TD-39] Cancel on halt: unreadable numbers, a filled order with no trades, and orders never sent

| Field | Value |
|---|---|
| ID | TD-39 |
| Phase / sprint | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 from Claude Web's review of #316 (findings H-3, H-4, H-5). The owner starts it by naming it in a Claude Code prompt |
| GitHub | #319 (filed 24 Dec 2026) |
| Labels | `priority:high`, `type:security`, `area:risk` |
| Depends on | S4-07b (#235, PR #316) merged |
| Classification | **Critical** (order cancel path): the owner's own "merge N" |

## Objective
Close the three low findings in `cancel_entries_on_halt` before the halt watcher (S4-12 Part B, #70) calls it.

## Business justification
During an L2 halt, one odd exchange answer must never leave other entries open, and the counts and alerts must be true.

## Background
Nothing calls the function today, so there is no exposure. H-4 and H-5 were reproduced in the review of `fc8af23`.

## Technical requirements
1. **H-4:** a number the exchange sends that is not a number raises `decimal.InvalidOperation`, an `ArithmeticError`, which `_UNREADABLE` misses, so the pass ends early. Treat it as unreadable for that order and go on.
2. **H-5:** an order `FILLED` on the exchange whose trades list is empty is counted `cancelled` while our row stays `submitted`. Count it as `unrecorded`, with its warning event.
3. **H-3:** a local `new` order that never reached the exchange writes a critical event on every pass. Say so accurately instead: not on the exchange, nothing to cancel. Never expire or re-send it here; the reconciler owns that (R1, #219).

## Files or components
`engine/execution/halt_cancel.py`, `db/tests/test_halt_cancel.py`.

## Security considerations
Only buys are selected; protective stops and exits stay untouched (A0, A53). Nothing places or amends an order.

## Testing requirements
One test per finding, each with a second, healthy entry that must still be cancelled, on the mocked exchange only. One mutation check per fix. No testnet order.

## Acceptance criteria
- [ ] A malformed number on one order does not stop the pass.
- [ ] `FILLED` with no trades is `unrecorded`, and the next pass records it once the trades appear.
- [ ] A never-sent order raises no critical event, and its row is unchanged.

## Definition of done, documentation and deliverables
`docs/quality/DEFINITION_OF_DONE.md`; `RISK_ENGINE_ARCHITECTURE.md` if the counts change; a progress-register entry; one draft PR with every template section.

## Risks and rollback
Hiding a real failure would be worse than a noisy event, so an order the exchange does show open is always a failure. Rollback: revert the PR.
