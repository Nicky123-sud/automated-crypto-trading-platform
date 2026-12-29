# [S4-28] Give the permission gate its real inputs: the G2 pass, losses, regime, volatility, spread, depth, data age and edge

| Field | Value |
|---|---|
| ID | S4-28 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 27 Dec 2026. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #426 (filed 27 Dec 2026 on the owner's instruction to prepare for live trading) |
| Labels | `priority:critical`, `type:feature`, `area:risk`, `area:trading` |
| Depends on | S4-06 (#64), S4-23 (#328, DONE), S3-12 (#223), S3-15 (#324), S3-03 (DONE) |
| Requirements | ADR-008, ADR-011, NEW-4, FR-25 |

## Objective
Each of the gate's checks reads a real, fresh value from a source the risk service trusts.

## Business justification
Approving the thresholds (#64) is not enough: with no inputs the gate still refuses every entry.

## Background
VERIFIED at `2af61a9`: only `config_effective` is set, in `riskengine/configuration.py`. Every other field of `GateInputs` is unset, so its check answers `input_unavailable`. #64 covers the threshold values and the panel, not these sources.

## Detailed instructions
1. Write a short ADR that names one source per input and how old it may be. The dashboard's price stream is display-only and is not a source (TD-11).
2. Read the G2 verdict of exactly the approved strategy, version, candle size and parameters from the research record. A verdict for anything else does not count.
3. Take losses in a row and the loss on the allocation from the account's own books.
4. Take ATR from closed candles, and spread and depth from a fresh order book. Decide whether `depth_band_fraction` is used or dropped (#64, L-3).
5. Define the expected edge from out-of-sample results and compare it with the round-trip cost.
6. Take the regime from the rule the owner approves in #223.

## Progress
- **Step 1:** ADR-019 names one source and one age limit for each input.
- **Step 2:** volatility, spread, depth, data age and exchange health are measured for practice accounts (instruction 4; `depth_band_fraction` is used, not dropped).
- **Step 3 (branch):** the record of a passed strategy test, its approval by the owner, and the risk service that checks it and the running code at every request (instruction 3).
- **Open, each waiting for the owner (the eight questions of ADR-019, #223):** instructions 2, 3, 5 and 6, and every input of a testnet account.

## Implementation scope
**In:** the steps above for practice and testnet accounts, their tests and documentation.
**Out:** Threshold values (#64); the machine-learning drift reading (#81). Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
New ADR, `risk/src/riskengine/gate/`, `risk/src/riskengine/`, a migration if a grant is needed

## Dependencies
S4-06 (#64), S4-23 (#328, DONE), S3-12 (#223), S3-15 (#324), S3-03 (DONE)

## Security considerations
A strategy never supplies its own gate inputs. A missing or stale input refuses.

## Testing requirements
- Per input: fresh passes, stale, missing and malformed refuse.
- A G2 verdict for another version or candle size refuses.
- The practice end-to-end run enters a trade with no stubbed gate.

## Acceptance criteria
- [ ] The ADR is approved before code.
- [ ] No gate input is stubbed in the practice end-to-end run.
- [ ] Every refusal names its input.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
ADR, RISK_ENGINE_ARCHITECTURE, DATABASE_ARCHITECTURE.

## Deliverables
ADR, sources, tests.

## Pull request expectations
One draft PR from the template, every section filled. It waits for the owner's "merge N" (A47).

## Risks and rollback
A wrong source would open the gate wrongly; each source ships with its own refusal tests. Unset the input: the gate refuses.

## Owner approvals
The ADR and each critical part: the owner's "merge N". Filing this issue authorises nothing (A25).
