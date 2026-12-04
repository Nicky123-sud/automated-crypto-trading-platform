# [S9-01] Capital-change procedure (owner-only, never automatic)

| Field | Value |
|---|---|
| ID | S9-01 |
| Phase | 9: Controlled operation (separate owner decision) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #105 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:governance`, `needs:owner-decision`, `status:blocked` |
| Depends on | G4 signed |
| Requirements | CLAUDE.md "never increase trading capital automatically" |

## Objective
Document and implement how the owner changes trading capital. It always goes through a new live approval record (S8-03) with the 24-hour delay for increases. There is no automated path.

## Business justification
Scaling up after good results is where over-confidence costs the most. The delay and the explicit record are the protection.

## Technical requirements
- `docs/operations/CAPITAL_CHANGE_PROCEDURE.md`.
- C0 changes re-baseline the floor only through an Owner approval, never automatically. The O10 ratchet only if decided.
- A test asserts that no code path changes C0 or the allocation without an approval record.

## Implementation scope
**In:** procedure, test.
**Out:** any automatic scaling.

## Files or components
As above, plus `tests/adversarial/test_capital_change.py`.

## Dependencies
G4.

## Security considerations
Owner step-up for every change.

## Testing requirements
The adversarial test.

## Acceptance criteria
The procedure is written, and the test passes.

## Definition of done
Owner sign-off.

## Documentation updates
Decision register.

## Pull request expectations
Branch `docs/<issue>-capital-change`; the owner merges.

## Risks and rollback
None.
