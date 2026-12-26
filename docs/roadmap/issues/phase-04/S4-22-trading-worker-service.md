# [S4-22] Trading worker: run the reconciler, order recording, halt cancel and weekly ledger

| Field | Value |
|---|---|
| ID | S4-22 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #327 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:critical`, `type:feature`, `area:trading`, `area:devops` |
| Depends on | S4-12 (#70), S4-07b (#235), TD-39 (#319), S4-10 (#68), S4-20 (#325), S4-21 (#326) |
| Requirements | FR-09, FR-19, ADR-007, ADR-011 R4, ADR-014 |

## Objective
One supervised process per account runs the finished engine parts on their triggers.

## Business justification
The reconciler, the halt cancel and the weekly ledger are built and tested, but nothing starts them.

## Background
VERIFIED at `c2bd319`: `engine.reconcile.runner.Schedule`, `cancel_entries_on_halt` and the weekly ledger job have no caller outside tests; there is no service entry point. The register assigns the wiring to S4-12 Part B, whose ticket does not describe it. Freqtrade's own orders are never written to `orders`, although the table accepts the source `freqtrade`. With halts off, a running risk service answered `reconciliation_pending`.

## Detailed instructions
1. Add an entry point and a compose service: reconcile on start, every 60 seconds and on each fill; watch halts; run the weekly job once per ISO week.
2. Record each order the bot places, matched to its approval, before the reconciler can see it as unknown. Establish by test how Freqtrade's exchange order id and client id map to our approval (INFERRED to differ today), because an unmatched order raises an L2 halt.
3. Use the account lock so two workers for one account cannot run together.
4. On shutdown finish or roll back the current step; on start reconcile before anything else.
5. Publish a heartbeat for S6-16 and S2-17 (#290).
6. The halt watcher runs `cancel_entries_on_halt` again more than 5 seconds after a pass that counted `not_sent`: it means "not there at that moment", and an order on its way could arrive after it (review of PR #354).

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Placing or amending orders (ADR-014), the L3 ladder (#66), stop checks (#69), profit instructions while O1 is unset. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
New `engine/worker/` (hypothesis), `engine/reconcile/`, `engine/execution/`, `engine/ledger/`, `infra/compose/compose.yaml`

## Dependencies
S4-12 (#70), S4-07b (#235), TD-39 (#319), S4-10 (#68), S4-20 (#325), S4-21 (#326)

## Security considerations
The import-boundary test must prove the worker cannot reach `place` or `amend`. It holds only its own account's key.

## Testing requirements
- Kill at each step: exactly one record per order and fill.
- Halt raised while an entry is open: entry cancelled, stop kept, exit untouched (mocked exchange).
- Two workers at once; exchange down for more than 120 seconds; duplicate and out-of-order fills.

## Acceptance criteria
- [ ] In the running stack reconciliation succeeds after start and the risk service passes that check.
- [ ] A bot order appears once in `orders` with its approval and fills.
- [ ] A halt cancels open entries without a manual step.
- [ ] No test sends an order to a real venue.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
RUNBOOK, SYSTEM_ARCHITECTURE, S4-12 Part B scope.

## Deliverables
Worker, service, tests, evidence.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
False L2 halts, which are safe but stop trading. Stop the service: entries are refused after 120 seconds.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". Any testnet run needs its own written authorisation. Filing this issue authorises nothing (A25).
