# [TD-37] Refuse an entry whose confirm rate is above the approved entry price

| Field | Value |
|---|---|
| ID | TD-37 |
| Phase | 4: Risk and execution (Claude Web critical review of PR #264, S4-09, finding N3, 14 Dec 2026) |
| State | FILED (14 Dec 2026, spec only; critical: financial control on the entry path). Do not implement until Claude Web marks it READY. Held until A61 is in effect (its recording PR merged on the owner's "merge N"; batch 14 step 9). Must be DONE before the first approved dry-run entry (S4-04 Part B) |
| GitHub | #268 (published 14 Dec 2026; created through the REST API because `gh issue create` is unavailable in the reviewer's session, same title, body, labels and milestone as `publish_phase_issues.sh 4 --apply`) |
| Labels | `priority:high`, `type:security`, `area:risk` |
| Depends on | S4-09 (#67, PR #264), S4-04 |
| Requirements | Approved risk limits (0.5% per trade), ADR-003, Decimal-only sizing |

## Finding (by class)
Financial correctness. In `confirm_trade_entry`, the risk client caps the order amount at the approved quantity but does not compare Freqtrade's confirm `rate` with the entry price the approval was sized for. If the confirm rate is higher than the sizing price, the distance to the stop is larger than approved, so the loss at the stop can exceed the 0.5% per-trade budget (bounded by the price move within the 10 s approval TTL). A lower rate is already refused (the amount would exceed the approved quantity). Unreachable today because the service refuses every entry.

## Scope
1. The approval answer already carries (or S4-04 Part B adds) the entry price it was sized with. The client refuses the entry when `Decimal(rate) > approved_entry_price` for a buy (no tolerance unless the owner approves one; any tolerance would be a risk-limit decision).
2. Refusal is logged with a fixed reason (`rate_above_approved_price`) and no entry is placed; exits are unaffected.
3. `Decimal` only; no float in the comparison (the no-float CI check covers the file).
4. No change to risk limits, the pipeline's sizing or the approvals contract beyond exposing the sized price if it is not already present.

## Acceptance criteria
- Confirm rate equal to the approved price: entry allowed (subject to every other check).
- Confirm rate one tick above: refused with `rate_above_approved_price` (test; fails without the change).
- Missing or unparseable approved price: refused (fail closed).
- Container tests in the pinned Freqtrade image green; CI 11/11; the owner's explicit "merge N".

## Rollback
Revert; entries return to amount-cap only (still dry-run, still risk-approved).
