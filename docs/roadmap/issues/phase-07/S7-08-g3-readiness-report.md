# [S7-08] Gate G3 readiness report

| Field | Value |
|---|---|
| ID | S7-08 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #100 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:documentation`, `type:governance` |
| Depends on | S7-01..S7-07 |
| Requirements | G3, A7, A18 |

## Objective
One report that states, criterion by criterion, whether the system meets Gate G3, with evidence links. The owner uses it to decide on G3. It activates nothing.

## Business justification
The decision to risk real capital belongs to the owner alone. They need a complete, honest picture in one place.

## Technical requirements
`docs/reports/RELEASE_REPORTS/g3-readiness.md` with:
- each G3 criterion: met or not met, with evidence;
- each A7 condition: security verification, legal opinion (O5), watchdog testing, pen test;
- open decisions (O3, O5, O9, O13);
- known limitations, including "the floor is a trigger, not a guaranteed maximum loss";
- the residual risks;
- the expectation statement from the SDLC document section 10.2, updated with the approved limits.

## Implementation scope
**In:** the report.
**Out:** any live configuration, credential or approval record.

## Files or components
The report; the progress register.

## Dependencies
S7-01..S7-07.

## Security considerations
No balances or account identifiers.

## Testing requirements
Every link in the report resolves (the governance link check).

## Acceptance criteria
Every G3 and A7 item has a status and evidence.

## Definition of done
The owner has read the report. The decision register records the owner's G3 decision (pass, fail or defer).

## Documentation updates
Decision register.

## Pull request expectations
Branch `docs/<issue>-g3-readiness`; the owner merges.

## Risks and rollback
None. Documentation only.
