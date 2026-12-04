# [S4-08] L3 kill switch exit ladder (ADR-007, O4)

| Field | Value |
|---|---|
| ID | S4-08 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #66 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk`, `area:trading`, `needs:owner-decision` |
| Depends on | S4-07, S4-10, S4-11; O4 (testnet default option A, Provisional); **explicit owner authorisation for the order-generating testnet runs (A21)** |
| Requirements | FR-23 (A4), ADR-007, P9 |

## Objective
When equity ≤ floor, or the Owner sends Flatten: set an L3 persistent halt, cancel entries, and exit every position with the staged ladder, then apply the O4 rule. Testnet only.

## Business justification
The floor (C0 × 0.90) is the approved maximum-drawdown control (A4). In a fast fall, a naive market dump or an unfilled limit can both be costly; the ladder balances them, then applies the owner's chosen rule.

## Technical requirements
Follow ADR-007 exactly:
- t=0: L3 halt written; entries cancelled.
- t≤5 s: per position, cancel its exchange stop, then place a sell limit at best bid − 0.2%. The quantity is the **exchange free balance**.
- Every 10 s, up to 6 rounds: read fills, cancel and re-price the remainder, widening 0.3% per round, never beyond a 2% collar.
- After 60 s or a collar break: option A (market sell in 4 slices over 20 s) or option B (re-place the exchange stop and stop trading it), from config `killswitch.o4_rule`. Default A until O4 is decided.
- Client IDs derived from `(kill_event_id, position, round, slice)`; never two live sells against one balance; reconcile after every round; if the exchange is unresponsive, back off and **leave or restore the exchange stop**.
- Each round is recorded in `kill_events`; escalation events are emitted for S6-04.

## Implementation scope
**In:** ladder state machine, both O4 options, simulation harness, testnet runs.
**Out:** alert delivery (S6-04).

## Files or components
`risk/src/riskengine/killswitch/{ladder,o4,simulate}.py`, tests.

## Dependencies
S4-07, S4-10, S4-11.

## Security considerations
Only reduces positions; a test proves no buy order can be produced. Flatten requires Owner step-up.

## Testing requirements
- Simulated exchange: instant fill, partial fills, never fills, collar break, exchange timeout (stop restored), duplicate-ID retry (no duplicate order).
- Testnet run of each scenario that the testnet supports.

## Acceptance criteria
- Timing within the ADR-007 budgets in simulation.
- No duplicate orders.
- No buy order generated.
- The O4 option is configurable, with A as the testnet default.

## Definition of done
Global definition of done; drill in S4-15.

## Documentation updates
ADR-007 implementation notes; [ACCEPTANCE_CRITERIA.md](../../../project/ACCEPTANCE_CRITERIA.md) drill section if timings change.

## Pull request expectations
Branch `feat/<issue>-l3-ladder`; security-critical; the PR states that O4 is still Open.

## Risks and rollback
The floor is a trigger, not a guaranteed maximum loss (ADR-007); say so in every report. Rollback: revert, leaving L2 behaviour only.
