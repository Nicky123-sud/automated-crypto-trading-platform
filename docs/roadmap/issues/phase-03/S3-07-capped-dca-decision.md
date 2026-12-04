# [S3-07] Capped DCA under ADR-009 (owner decision first)

| Field | Value |
|---|---|
| ID | S3-07 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #53 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:medium`, `type:research`, `area:trading`, `needs:owner-decision` |
| Depends on | Owner decision on conflict C6 |
| Requirements | FR-10 (capped DCA) |

## Objective
Resolve conflict C6, then implement or formally drop capped DCA.

## Business justification
FR-10 lists capped DCA. ADR-009 disables Freqtrade position adjustment, because adjustment orders skip `confirm_trade_entry` and therefore the risk service. Implementing DCA the Freqtrade way would bypass the risk engine, which CLAUDE.md forbids.

## Technical requirements
The owner chooses one option, and the choice is recorded as an ADR:
- **Option A, drop DCA from v1.** FR-10 is amended in the requirements mapping (Provisional until approved).
- **Option B, DCA as independent entries.** Each safety order is a separate trade, opened by a new signal, so each one passes `confirm_trade_entry` and the risk service. Caps on the number of concurrent trades per pair and total exposure come from the risk service (S4-04). This changes how DCA averages (separate trades, separate stops) and must be backtested as such.

`position_adjustment_enable` stays false in both options.

## Implementation scope
**In:** an ADR with the owner's decision; if B, the strategy plus G1/G2 evaluation.
**Out:** enabling position adjustment.

## Files or components
`docs/adr/ADR-0xx-capped-dca.md`, `docs/requirements-mapping.md`; if B, `engine/user_data/strategies/capped_dca.py`.

## Dependencies
Owner decision; S3-01, S3-05 for option B.

## Security considerations
Any design that lets an order skip the risk service is rejected.

## Testing requirements
If B: tests that each safety order is a distinct trade with its own approval request; a test that the guard still refuses `position_adjustment_enable: true`.

## Acceptance criteria
- The ADR has the owner's written decision.
- The M18 trace and the guard tests still pass.

## Definition of done
Global definition of done.

## Documentation updates
ADR, requirements mapping, decision register (C6 resolved).

## Pull request expectations
Branch `docs/<issue>-dca-decision`, then `research/<issue>-capped-dca` if B.

## Risks and rollback
Option B's risk profile differs from classic DCA; the owner must understand that before approving.
