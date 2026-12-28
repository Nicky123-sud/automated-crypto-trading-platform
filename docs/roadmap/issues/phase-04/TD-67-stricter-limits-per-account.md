# [TD-67] An account can choose stricter risk limits than the platform

| Field | Value |
|---|---|
| ID | TD-67 |
| Phase | 4: Risk and execution |
| State | **SPEC**, refined against the code of `main` at `80eb80b` on 28 Dec 2026. Not READY: the owner answers the two choices below, then Claude Web marks it READY |
| GitHub | #447 |
| Labels | `priority:high`, `type:feature`, `area:risk`, `area:backend`, `area:frontend` |
| Depends on | S4-03 to S4-05 (DONE), S4-17 (#297, closed) |
| Requirements | ADR-012 point 5, FR-21, FR-22, FR-23, A3, A4, A5, A27 |

## Objective
An account owner can lower their own risk per trade, daily loss and drawdown. The platform's 0.5%, 2% and 10% stay the most that is ever allowed.

## Business justification
ADR-012 promises this to every user ("A user may set stricter values, never looser ones"), and it is the simplest way to start more carefully.

## Background (each statement checked in the code)
- No table, route or check holds a limit per account. `GET /accounts/{id}/risk` always answers `account_value: null` (`api/src/tradeapi/risk_read/routes.py`, `_limits`), and the risk page then says "No stricter value is set".
- **Risk per trade** comes from `config/risk.toml` through `riskengine/limits.py`, is refused above 0.5%, and sets the size of an entry (`checks/steps.py`, `size`). A stricter value makes the entry smaller; it refuses it only when it falls below the exchange's minimum.
- **Daily loss** does not come from the file. The service uses the constant `DAILY_LOSS_LIMIT` (2%) in `daily_loss.py`, for the decision (`pipeline.py`) and for the pause it records. The table `daily_loss_pauses` already accepts any limit above 0 and up to 2%.
- **Drawdown** does not come from the file either. `capital.py` can work out a stricter floor (`effective_floor(state, max_drawdown)`), but nothing passes it a value, so 10% always applies. The stored floor never goes down (a database trigger, 0015).
- **So the page can be wrong today, if the file is ever changed.** The API calls the file's values "in force". For daily loss and drawdown the service would still use 2% and 10%. The file holds exactly these values now, so what is shown is right today.
- The strategy screens already refuse these names as strategy parameters (`strategies/classify.py`), so nothing can be slipped in there.
- The 24-hour wait is the rule for strategy configurations that raise risk (FR-11, S3-09, ADR-018). A15 itself says only that the owner approves changes. This ticket uses the same wait for limits.

## Detailed instructions
1. **Migration** (Claude Web gives the number). `account_risk_limits`: one row per change with the three values, who, when, `effective_at` and the step-up's hash. Rows are never changed or deleted, except that a waiting change can be cancelled. Forced row-level security. Checks in the database: each value above 0 and at most 0.005, 0.02 and 0.10. `api_app` writes only through a `SECURITY DEFINER` function that checks the account owner; `risk_app` may only read.
2. **Every account always has a row**: existing accounts and each new one (a trigger, as for `halt_state`) start with the platform's values. A missing row then means "unreadable", never "no limit chosen". Otherwise a read in the wrong scope, which row-level security answers with nothing, would quietly give the looser platform values.
3. One database function returns the values in force at a given moment, by the database clock. The risk service and the API both use it.
4. **Risk service**: for every decision, the stricter of the platform's value and the account's, for all three. Pass the value to `pre_trade`, to the daily check and to `effective_floor`, and record the limit that was used in the pause and in the refusal's details. If the limits cannot be read, refuse the entry with a reason of its own (`account_limits_unknown`). Exits ask the service for no approval, so they stay possible.
5. Take daily loss and drawdown from `config/risk.toml` too, still refused above the approved ceilings, so that "in force" is true for all three.
6. **Changing.** Each of the three values is compared with the one in force. Stricter counts at once. If any value is looser than now, the whole change waits 24 hours, is refused while the account or the platform is halted, and can be cancelled while it waits. A newer change replaces a waiting one. Every change needs the account owner's security key, bound to the account and the three values, and is written to the audit log.
7. **The floor.** A stricter drawdown is worked out when the decision is made: starting capital x (1 - drawdown). It is never written into the stored floor. The floor in use is always the highest of this, the stored floor and the ratchet's (A45), so going back never lowers it below what the platform requires. Today a floor that is reached only refuses new entries. The automatic selling of ADR-007 (L3) is not built; whether an account's own floor may ever start it is decided when L3 is built, not here.
8. A pause of the day that was already set stays until 00:00 UTC, whatever is changed.
9. **Risk page**: the platform's maximum, the account's own value, the value in force, and a waiting change with its time and a Cancel button. The floor shown is the floor in use. A viewer sees the values and cannot change them.

## Scope
**In:** the three limits, for practice and testnet accounts.
**Out:** any change to 0.5%, 2%, 10% or to the 30% and 60% caps; looser values; live accounts; limits per account in backtests; any live mode, production credential or host, real money or cloud spend.

## Files or components
A migration; `risk/src/riskengine/` (`limits.py`, `pipeline.py`, `daily_loss.py`, `capital.py`, `app.py`); `api/src/tradeapi/risk_read/` and a new route for the change; `api/src/tradeapi/owner/stepup.py` (the new action); `web/src/features/risk/`; `risk/e2e/practice_run.py`.

## Dependencies
All merged. Best after #443 and #444, which change `practice_run.py`.

## Security considerations
Row-level security with a cross-account test. The database, not only the API, refuses a looser value. A stolen session without the security key can change nothing. Every change is audited.

## Testing requirements
- Stricter, equal and looser values at each exact edge, zero and negative, in the API and in the database directly.
- Property test: the value used is never above the platform's, for every order of changes, waits and cancellations.
- A missing row, a read in another account's scope and a failing read each refuse the entry.
- Daily loss: just below, at and above the account's own limit. Drawdown: the same at the floor, and with the ratchet on.
- Going back: one second before and after 24 hours by the database clock; cancelled; replaced; while halted.
- Another account's limits are never read or changed.

## Acceptance criteria
- [ ] No path stores or uses a value looser than the platform's.
- [ ] In the practice run: a stricter risk per trade makes the approved size smaller; a stricter daily loss, and a stricter drawdown, each refuse an entry that the platform's value would allow.
- [ ] Unreadable limits refuse entries, and exits stay possible.
- [ ] A stricter value counts for the next decision; a looser one only after 24 hours and a security key.
- [ ] The risk page shows for each limit what is really in force.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
RISK_ENGINE_ARCHITECTURE, FINANCIAL_SAFETY_SPEC (its rows still say "not built" for the daily loss and drawdown checks), DATABASE_ARCHITECTURE, THREAT_MODEL, a note in ADR-012, a decision register row with the owner's two answers.

## Deliverables
The change, its tests and the documents above. Two pull requests are easier to review: Part A the database and the risk service, Part B the route and the page.

## Pull request requirements
Small draft PRs from the template, every section filled.

## Risks and rollback
High: it is part of every decision. Accounts start with the platform's values, so nothing changes until someone chooses a stricter one. To roll back, revert the code first and the migration after it; the platform's values then apply to everyone again.

## Two choices for the owner
**1. Can an account go back from a stricter drawdown?** Until now the capital floor never goes down.
- **Yes, with a security key and after 24 hours (recommended).** The floor returns to the platform's 10%, never lower, and never below a floor that the profit ratchet has raised. A person can then try a careful value without being bound by it for ever.
- No, a stricter drawdown is final for that account.

**2. What happens if someone chooses a drawdown or daily loss that the account has already passed?** An account that is down 4% and chooses 3% could open no new trade from that moment.
- **Accept it, after a clear warning on the page (recommended).** Being more careful must never be refused. Open positions and their stop-losses stay, and the way back takes a security key and 24 hours.
- Refuse it, and show the strictest value that is possible now.

## Owner approvals
Critical: risk engine and access policy. Individual review and the owner's "merge N" for each part. This refined ticket goes to the owner before any code. Filing or refining it authorises nothing (A25).
