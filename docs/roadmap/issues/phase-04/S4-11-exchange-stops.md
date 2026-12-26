# [S4-11] Exchange-side stop on every entry

| Field | Value |
|---|---|
| ID | S4-11 |
| Phase | 4: Risk and execution |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt |
| GitHub | #69 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | S4-10 (stack on it while unmerged); the M19 probe (`spikes/m19/stop_orders.py probe`) run on the owner's machine under A46; the reconciler wiring is finished in S4-12 |
| Requirements | FR-20, ADR-010 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/69-exchange-stops`, stacked on S4-10 while it is unmerged |
| Owner approvals | Before merging: **critical** (order paths): the owner's "merge N". ADR-010 moves to "evidenced" with the probe's result, and stays Provisional until the owner approves it |
| New dependencies | None |
| Migration | None |

### Decisions (refinement)
1. First run the M19 probe on testnet (A46) and record the outcome (no identifiers) in ADR-010 and the progress register.
2. The guard requires `stoploss_on_exchange: true` and a limit stop; the ratio comes from the probe evidence.
3. The stop presence check is a function with tests here; S4-12 calls it every reconcile cycle.
4. Testnet host only, as S4-10.

### Acceptance criteria
As below: on testnet every entry has a resting stop within 10 s (evidence logs, no identifiers).

### Rollback
Revert the PR.

## Objective
Every filled entry gets a resting `stop_loss_limit` on the exchange within seconds. An entry without one is detected and alerted.

## Business justification
Exchange-side stops keep protecting positions when our own systems are down; they are the last working protection in ADR-007's failure cases.

## Technical requirements
- Freqtrade config: `stoploss_on_exchange: true`, `order_types.stoploss: "limit"`, and the limit gap below the stop (`stoploss_on_exchange_limit_ratio`) set from ADR-010's evidence.
- The guard (S1-04) is extended to *require* these settings and refuse the configuration otherwise.
- The reconciler (S4-12) checks that every open position has a resting stop order on the exchange; a missing stop for more than 10 s is a critical event and an L2 candidate.
- `stoploss_blocks_assets` is handled: the free balance the kill switch uses excludes the locked quantity until the stop is cancelled (ADR-007 step 2).

## Implementation scope
**In:** config, guard rule, stop presence check, tests.
**Out:** OCO orders (unsupported, ADR-010).

## Files or components
`engine/config/config.dry-run.json`, `engine/guard/validate_config.py`, `risk/src/riskengine/reconciler/stops.py`, tests.

## Dependencies
The M19 probe (owner), S4-10.

## Security considerations
A stop that cannot be placed is surfaced, never ignored.

## Testing requirements
- Guard tests: missing or false `stoploss_on_exchange` is refused.
- Reconciler test: a position without a stop raises the event.
- Testnet: an entry gets its stop, the stop shows on the exchange, and cancel-and-replace during L3 works.

## Acceptance criteria
On testnet, every entry has a resting stop within 10 s (evidence logs). ADR-010 moves to "evidenced".

- **Environment unverified (S2-16, #277):** while the environment is `unverified` (`riskengine.environment`), placing or restoring a protective stop stays allowed; no code path cancels a confirmed stop because of the environment, and replacing one never leaves the position without a stop unless it is escalated; every action is recorded with the environment and its reasons. Tested.

## Definition of done
Global definition of done.

## Documentation updates
ADR-010 status, `EXCHANGE_INTEGRATION.md`.

## Pull request expectations
Branch `feat/<issue>-exchange-stops`.

## Risks and rollback
A gap through the limit price leaves the stop unfilled (ADR-010). Mitigated by the watchdog and the daily limit. Rollback: revert the guard rule only with owner approval.
