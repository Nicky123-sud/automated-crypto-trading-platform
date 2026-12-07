# [S4-01] ADR-011: exchange as source of truth; reconciliation model

| Field | Value |
|---|---|
| ID | S4-01 |
| Phase | 4: Risk and execution |
| State | **DONE** (PR #151, `399e6ef`, 7 Dec 2026). ADR-011 and A41 stay **Provisional** until the owner approves them in writing |
| GitHub | #59 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:documentation`, `area:risk`, `area:trading` |
| Depends on | Owner approval of Phase 4 |
| Requirements | FR-19, FR-09, NFR-06; Phase 0 report section C1 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `17b0320`. Phase 4 development is authorised (A37), so the "NOT AUTHORISED" state above is superseded. Not READY until the owner or Claude Web names it READY.

| Item | Value |
|---|---|
| Branch | `docs/59-adr-011` |
| Prerequisites | None open. ADR-011 is a free number (`docs/adr/` holds 001-010, 012, 013) |
| Owner approvals | Before merging: **critical** because it adds a decision-register row (governance document, #125): the owner's "merge N". The ADR is **Provisional**; it becomes Approved only when the owner says so in writing, and S4-02 onward cite it either way |
| Register row | Next free `A` number after the S2-05 PR's A39 and A40 (check `main` at the time; do not reuse a number), status Provisional |
| Files | New `docs/adr/ADR-011-source-of-truth.md`; `docs/adr/README.md`; `docs/decision-register.md`; `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`; `docs/progress-register.md` |

### Content the ADR must decide (each rule testable and numbered so S4-12 can cite it)
1. Exchange is authoritative for balances, open orders and fills, **per account** (ADR-012): reconciliation never mixes accounts.
2. Our `orders`, `fills`, `capital_ledger` are the record of intent (signal, approval id, deterministic client order id) and reconcile to the exchange.
3. Freqtrade's database is a cache, never read for risk, ledger or kill-switch decisions.
4. Triggers: on start (entries blocked until the first reconcile succeeds), every 60 s, on every fill event.
5. Difference classes with numeric tolerances stated as Decimal rules: explainable (in-flight order younger than a stated age; fee rounding within one step size) versus unexplained. Unexplained raises L2 for that account only; a reconcile that cannot reach the exchange counts as stale data (L1), never as "no difference".
6. Kill switch reads the exchange free balance only (ADR-007).
7. Testnet and simulated reconciliation follow the same rules, with the source label carried through (A40).
Also: a diagram (Mermaid), alternatives considered (our DB authoritative; Freqtrade authoritative), and consequences.

### Acceptance criteria (in addition to those below)
- Six ADR parts present; status Provisional; each rule numbered; register row added; governance checks pass.

### Test commands
```sh
python .github/scripts/governance_check.py
```

### Rollback
Revert the PR.

## Objective
Write ADR-011, deciding which of the three records of trading state wins and how the others reconcile to it: the exchange, Freqtrade's trade database, and our `orders`/`fills`/`capital_ledger`.

## Business justification
Three records that disagree cause the worst failures: a ledger showing money that isn't there, or a kill switch selling a balance that doesn't exist. Every Phase 4 component depends on this decision.

## Technical requirements
The ADR states:
- **Exchange authoritative** for balances, open orders and fills.
- Our tables are the system of record for *intent* (signal, approval, client order ID) and are reconciled to the exchange.
- Freqtrade's database is a cache: never used for risk or ledger decisions.
- Reconciliation triggers: on start, every 60 s, on every fill event.
- Classification of differences (explainable: in-flight order or fee rounding; unexplained: anything else). An unexplained difference triggers L2.
- What the kill switch reads: exchange free balance only (ADR-007).

## Implementation scope
**In:** the ADR, its diagram and the decision register row (Provisional).
**Out:** code (S4-12).

## Files or components
`docs/adr/ADR-011-source-of-truth.md`, `docs/adr/README.md`, `docs/decision-register.md`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`.

## Dependencies
Phase 4 approval.

## Security considerations
Defines the trigger for the "unexplained balance" L2 halt (ADR-007).

## Testing requirements
None (ADR). Each rule must be testable, and S4-12 cites it.

## Acceptance criteria
The ADR has all six parts (status, context, decision, rationale, alternatives, consequences) and is marked Provisional.

## Definition of done
Merged; the owner informed; Approved only when the owner says so.

## Documentation updates
As listed.

## Pull request expectations
Branch `docs/<issue>-adr-011`.

## Risks and rollback
None. Documentation only.
