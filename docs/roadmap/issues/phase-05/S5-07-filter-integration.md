# [S5-07] Signal filter integration (veto only)

| Field | Value |
|---|---|
| ID | S5-07 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #80 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `area:ml`, `area:trading` |
| Depends on | S5-05, S4-09; ML ship decision |
| Requirements | FR-13; CLAUDE.md "ML never bypasses risk approval" |

## Objective
Call the active model from the strategy base *before* the risk request. The model can only remove a signal; it can never create, resize or approve one.

## Business justification
The owner directive: ML may filter strategy signals only, and it must never authorise orders or bypass the risk engine.

## Technical requirements
- `TradeSignalStrategy` gets a `SignalFilter` protocol with `keep(signal, features) -> bool`. If the filter returns False, the strategy emits no entry.
- When the filter passes, the normal risk request still happens. The filter's score is logged on the approval request for tracing and is *ignored* by the risk decision.
- A filter error, a missing model or a hash mismatch means `keep=False` (fail closed for entries).
- Exits never consult the filter.

## Implementation scope
**In:** filter hook, model loading in the engine, tests.
**Out:** none.

## Files or components
`engine/strategy_base.py`, `engine/signal_filter.py`, tests.

## Dependencies
S5-05, S4-09.

## Security considerations
A structural test asserts the risk service has no import of `ml` and no code path where a score changes a decision.

## Testing requirements
- Monotonicity: with any filter, the set of signals is a subset of the unfiltered signals.
- Error handling: error leads to no entry.
- An exit is never blocked.
- The structural independence test.

## Acceptance criteria
All of the above tests pass, and the adversarial suite (S4-14) gains a goal "ML authorises a trade", which fails as intended.

## Definition of done
Global definition of done.

## Documentation updates
`ML_ARCHITECTURE.md`, `RISK_ENGINE_ARCHITECTURE.md`, threat model.

## Pull request expectations
Branch `feat/<issue>-ml-filter`; security-critical.

## Risks and rollback
Rollback: disable the filter (the configuration has no active model), and the strategy runs unfiltered. That is an owner decision.
