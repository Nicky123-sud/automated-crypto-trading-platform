# [TD-61] a random request ID must not look like a card number to the ZAP check

| Field | Value |
|---|---|
| ID | TD-61 |
| Phase | 2: Backend and owner dashboard |
| State | **IN REVIEW** (26 Dec 2026). **READY** (Claude Web, 26 Dec 2026), security lane, own PR. The ID keeps all its random bits; no run of digits in it can be 12 or longer (the shortest card number the scan knows). The scan rule and the gate stay as they are. Owner's "merge N" |
| GitHub | #417 |
| Labels | `priority:medium`, `type:bug`, `area:backend` |
| Depends on | None |
| Requirements | NFR-03, A43 |

## Objective
The `dast` check fails only for a real finding, never because of a random request ID.

## Business justification
A chance failure stops a merge for a full second run of the check, and it teaches people to repeat a red security check without reading it.

## Background
VERIFIED on 26 Dec 2026, PR #407: the signed-in ZAP scan reported "PII Disclosure" (High) once, on `GET /api` with the answer 404. That rule looks for card numbers. The answer holds only an error code, a message and `request_id`, which is `uuid4().hex`: 32 hexadecimal characters without a break.

INFERRED: the random ID held a run of 13 or more digits that passes the card-number test. In a local trial with common card patterns this happened for 1,339 of 2,000,000 random IDs, and one scan sees several IDs. The stored report was not opened.

## Detailed instructions
1. Generate the ID in groups of at most 8 characters, with every random bit kept, so that 12 digits in a row cannot occur (the shortest card number ZAP looks for). A plain UUID with dashes ends in a group of 12, so it is not enough. The accepted form for an ID sent by a caller (`[A-Za-z0-9-]`, 1 to 64) already allows the dashes.
2. Check every place that generates or reads a request ID.
3. Do not add an exception for the ZAP rule, and do not weaken `zap_gate.py`.

## Scope
**In:** the generated ID and its tests. **Out:** the ZAP rules, the gate, and IDs that a caller sends.

## Files or components
`api/src/tradeapi/errors.py`, its tests.

## Security considerations
The rule stays on, so a real card number or other personal data still fails the check. The ID stays random (122 bits).

## Testing requirements
- A test that a generated ID has no run of 12 or more digits, proved by its form and not by samples.
- An ID that a caller sends is still accepted.
- The existing request-ID tests pass.

## Acceptance criteria
- [ ] No generated request ID can hold 12 digits in a row.
- [ ] The ZAP rule and the gate are unchanged.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`.

## Documentation updates
Backlog, progress register.

## Deliverables
The change and its test.

## Pull request requirements
Its own small PR from the template.

## Risks and rollback
Low: a log search that expects 32 characters without dashes would miss the new form. Revert the change to roll back.
