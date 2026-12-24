# [S4-05] Daily loss limit and L1 pause

| Field | Value |
|---|---|
| ID | S4-05 |
| Phase | 4: Risk and execution |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt |
| GitHub | #63 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk` |
| Depends on | S4-03 (stack on it while unmerged); O12 decided (A44). S4-04 is no longer a prerequisite: the check is added to S4-02's pipeline right after the halt check, and the pipeline still refuses everything S4-04 has not yet approved |
| Requirements | FR-22 (2%, A5), ADR-007 L1 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/63-daily-loss`, stacked on S4-03 while it is unmerged |
| Owner approvals | Before merging: **critical** (risk engine): the owner's "merge N" |
| New dependencies | None |
| Migration | Yes if the L1 pause needs a table: the next free revision, with `account_id`, RLS and a cross-account test |

### Decisions (refinement)
1. Reset at 00:00 UTC (A44); the pause clears automatically at the next 00:00 UTC and the clear is logged and audited.
2. At 2.00% (inclusive) the account pauses (L1, per account); unknown equity counts as breached. The limit is read through the ceiling guard; no API raises it.
3. Exits are never refused because of L1 (test).
4. The pause survives a risk-service restart (test).

### Test commands
```sh
uv run pytest -q risk/tests --cov=riskengine --cov-fail-under=80
```

### Acceptance criteria
As below.

### Rollback
Revert the PR.

## Objective
When the loss since the start-of-day snapshot reaches 2% of start-of-day equity, pause new entries (L1) until the next reset. Exits continue.

## Business justification
The approved daily loss limit (A5) is a primary capital control.

## Technical requirements
- `daily_loss = (sod_equity − current_equity) / sod_equity`, Decimal. At ≥ `daily_loss_limit` (0.02, ceiling-guarded): write a `risk_events` critical event, set L1 (a pause flag, not the persistent L2 halt), and refuse every entry with reason `daily_loss_limit`.
- Automatic clear at the next reset time (O12; default 00:00 UTC). The clear is logged.
- Unknown equity counts as breached (fail closed).

## Implementation scope
**In:** computation, L1 state, auto-clear, events.
**Out:** alert delivery (S6-04); events are written now.

## Files or components
`risk/src/riskengine/limits/daily_loss.py`, tests.

## Dependencies
S4-03 (stack on it while unmerged); O12 decided (A44). S4-04 is not a prerequisite: the check sits in S4-02's pipeline right after the halt check, and the pipeline still refuses everything S4-04 has not yet approved.

## Security considerations
The limit is read through the ceiling guard; there is no API to raise it.

## Testing requirements
- Boundary tests at 1.99%, 2.00% and 2.01% (2.00% triggers).
- The reset boundary with a frozen clock.
- Unknown equity triggers the pause.
- An exit request is never refused because of L1.

## Acceptance criteria
The boundary tests pass, and the pause persists across a risk-service restart until the reset.

**Start of day (owner, batch 8b, 10 Dec 2026):** if the day's start-of-day equity snapshot is missing, or was taken later than the allowed tolerance after 00:00 UTC, every new entry is refused (`start_of_day_unknown`) until a valid start-of-day snapshot exists. It fails closed: the daily loss is never computed from an unreliable starting balance. The tolerance is a constant (Provisional: 5 minutes, at most), and the snapshot's lateness is recorded. Tests: snapshot missing, on time, exactly at the tolerance, one second past it, service down over midnight, and the next day's valid snapshot restoring entries. Exits stay possible throughout.

## Definition of done
Global definition of done.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-daily-loss`; security-critical.

## Risks and rollback
Intraday gaps can make a loss exceed 2% before the check; this is documented as a known limitation. Rollback: revert.
