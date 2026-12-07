# ADR-011 Exchange as source of truth; the reconciliation model

**Status:** Provisional, 7 Dec 2026 (S4-01, #59; register A41). It becomes Approved only when the owner says so in writing. S4-02 onward cite it either way, by rule number (R1 to R7).

**Context.** Three records describe one account's trading state, and they can disagree:

1. the **exchange** (balances, open orders, fills), which holds the real money;
2. **Freqtrade's trade database**, which the bot keeps for its own bookkeeping;
3. **our tables** (`orders`, `fills`, `capital_ledger`, from S4-10 and S4-13), which record why each order exists: the signal, the risk approval and the deterministic client order ID.

When they disagree, the worst failures follow: a ledger that shows money that is not there, a risk check sized on a balance that does not exist, or a kill switch that tries to sell coins the account no longer holds. Every Phase 4 component (risk service, order lifecycle, reconciler, kill switch) needs one rule for which record wins. The platform is multi-user and non-custodial (ADR-012): each user trades their own exchange account, so every rule here is per account.

**Decision.** Seven rules. Each is testable, and the reconciler (S4-12) cites them by number.

- **R1. The exchange is authoritative, per account.** For balances, open orders and fills, the exchange's answer for that account is the truth. Reconciliation compares one account's exchange state with that account's rows only; it never reads, sums or compares across accounts.
- **R2. Our tables record intent and reconcile to the exchange.** `orders`, `fills` and `capital_ledger` hold the signal, the approval ID and the deterministic client order ID. They are corrected towards the exchange, never the other way round: reconciliation never places, modifies or cancels an order to make the exchange match our rows. Every correction is an appended row (a reconciliation entry with its reason), never an update that hides the earlier value (FR-31).
- **R3. Freqtrade's database is a cache.** It is never read for a risk decision, a ledger entry, equity, the daily-loss figure or a kill-switch action. It may be read for display or diagnostics only, labelled as such.
- **R4. Triggers.** Reconciliation runs (a) on start, and entries stay blocked (L1) until the first reconcile for that account succeeds; (b) every 60 seconds; (c) on every fill event. A run that has not succeeded for 120 seconds counts as stale (R5c).
- **R5. Differences are classified with exact (Decimal) rules.**
  - **(a) Explainable, and recorded without a halt:**
    - an order of ours that the exchange does not yet show, younger than 10 seconds (in flight);
    - an exchange fill not yet in our rows, younger than 10 seconds;
    - a balance difference per asset no larger than that asset's step size (`LOT_SIZE.stepSize`) for quantities, or `10^-8` of the quote asset for fees (fee rounding).

    All comparisons use `Decimal` built from the exchange's strings; no float takes part.
  - **(b) Unexplained:** anything else. Examples:
    - an exchange order with a client order ID we did not issue;
    - one of our orders missing for 10 seconds or more;
    - a fill we have no order for;
    - a balance difference above the tolerance.

    An unexplained difference raises **L2 for that account only** (ADR-007): a persistent halt, open entry orders cancelled, stops kept. It never touches another account.
  - **(c) Stale, never "no difference":** if the exchange cannot be reached, answers with an error, or answers incompletely, the run fails. This is stale data and raises **L1** for that account (no new entries). It is never treated as a clean result.
- **R6. The kill switch reads the exchange's free balance only** (ADR-007). It never sizes an exit from our ledger or from Freqtrade's database. If the balance cannot be read, the exit ladder works from the last confirmed exchange balance and records that it did so.
- **R7. Testnet and simulated accounts follow the same rules.** The source label (`live`, `testnet`, `simulated`, `unavailable`; A40) is carried through every reconciliation record, difference and alert. A simulated (dry-run) account reconciles against its simulated exchange state and is never presented as live.

```mermaid
flowchart LR
  subgraph account["One account (ADR-012)"]
    X[(Exchange: balances, open orders, fills)]
    O[(orders / fills / capital_ledger: intent)]
    F[(Freqtrade DB: cache)]
  end
  T{{Triggers R4: start, 60 s, every fill}} --> REC[Reconciler S4-12]
  X -- authoritative R1 --> REC
  O -- compared R2 --> REC
  F -. never read for decisions R3 .-> REC
  REC -->|explainable R5a| LOG[Append reconciliation row]
  REC -->|unexplained R5b| L2[L2 halt for this account]
  REC -->|exchange unreachable R5c| L1[L1: stale, no entries]
  KS[Kill switch ADR-007] -- free balance only R6 --> X
```

**Rationale.**
- The exchange holds the money. Any other record can drift through a missed websocket event, a crash between sending an order and storing it, or a bug. Only the exchange cannot be wrong about what the account holds.
- Keeping intent in our tables (R2) keeps the audit trail: why an order exists, and which approval allowed it. That is what an incident review needs, and what the exchange cannot tell us.
- Treating Freqtrade's database as a cache removes a third opinion from every decision. ADR-009 already shows that Freqtrade can act without our risk callback.
- Halting only the affected account (R5b) follows ADR-012. One user's anomaly must not stop another user's trading, or hide in a total.
- Calling an unreachable exchange stale, rather than clean (R5c), is the fail-closed choice. Silence must never look like agreement.

**Alternatives considered.**
- *Our database authoritative:* simpler queries, and the ledger always "balances". But it would hide real differences (a fill we missed, an order placed outside the bot) until they become losses. It would also invite "fixing" the exchange to match our rows, which means placing orders automatically. Rejected.
- *Freqtrade's database authoritative:* it is already there and tracks trades. But it is not per account in our model, it has no record of risk approvals, and ADR-009 shows paths that bypass our callback. Rejected.
- *No periodic reconciliation, only on fills:* fewer exchange calls. But a missed fill event would never be noticed, and start-up would trust stale state. Rejected in favour of R4.

**Consequences.**
- The reconciler (S4-12) needs read access to each account's exchange state through that account's own key, and nothing more. Read-only exchange calls are enough; it never places orders.
- Entries are blocked after every start until the first reconcile succeeds (R4a). A start without the exchange means no trading, which is intended.
- Exchange outages raise L1 often during incidents (R5c). That is the expected cost of not trading blind.
- Tolerances (10 seconds in flight, one step size, `10^-8` for fees) are platform values. Changing them is a change to this ADR and needs the owner's approval.
- New per-account tables (orders, fills, balances) join the RBAC probes and the cross-account database test in the PR that creates them (TD-08).
- S4-12's tests must include, per rule:
  - a cross-account case (R1);
  - an "exchange unreachable" case (R5c);
  - a "Freqtrade DB disagrees and is ignored" case (R3);
  - an in-flight order younger and older than 10 seconds (R5a, R5b);
  - a fee-rounding difference at and above the tolerance (R5a, R5b).
