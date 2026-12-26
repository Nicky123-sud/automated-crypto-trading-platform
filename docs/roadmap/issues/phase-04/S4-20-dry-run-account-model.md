# [S4-20] ADR: how equity, reconciliation and order records work for a dry-run account

| Field | Value |
|---|---|
| ID | S4-20 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #325 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:critical`, `type:research`, `area:risk` |
| Depends on | S4-01 (ADR-011), S4-09 (#67), S4-12 (#70) |
| Requirements | ADR-011 R3 and R7, ADR-014, FR-18 |

## Objective
One approved answer to where a dry-run account's balances, orders and fills come from, so the risk service can decide on them.

## Business justification
Without it the bot cannot trade even in practice mode, and paper trading (S6-09) cannot start.

## Background
VERIFIED at `c2bd319`: Freqtrade holds the dry-run wallet and trades in its own database. The reconciler reads the exchange through `TestnetClient`. ADR-011 R3 forbids reading Freqtrade's database for equity or risk decisions, while R7 says a simulated account reconciles against its simulated exchange state. No component provides that state.

## Detailed instructions
1. Compare at least: (a) a narrow R3 exception for dry-run only, reading the bot through its API as the simulated exchange; (b) our own simulated exchange ledger fed by reported fills; (c) no dry-run trading, testnet only.
2. For each: fail-closed behaviour, restart, daily loss and floor inputs, labels, and what G3 evidence is worth.
3. Recommend one, and state the exact interface S4-21 and S4-22 implement.
4. State that no option can apply to a testnet or live account.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Implementation; any change to ADR-011 for testnet or live accounts. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`docs/adr/ADR-0xx-dry-run-account-model.md`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`

## Dependencies
S4-01 (ADR-011), S4-09 (#67), S4-12 (#70)

## Security considerations
A dry-run answer must never be accepted for a testnet or live account; the label travels with every row (A40).

## Testing requirements
- The ADR lists the tests S4-21 and S4-22 must pass, a mode mix-up among them.

## Acceptance criteria
- [ ] Options, evidence and one recommendation.
- [ ] Every ADR-011 rule R1 to R7 is addressed.
- [ ] The owner's written decision is recorded before any implementation.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
ADR index, decision register.

## Deliverables
The ADR.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
None: documentation only.

## Owner approvals
Owner decision required before S4-21 and S4-22 for dry-run accounts. Filing this issue authorises nothing (A25).
