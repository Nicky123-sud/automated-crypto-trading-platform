# [S4-28] Give the permission gate its real inputs: the G2 pass, losses, regime, volatility, spread, depth, data age and edge

| Field | Value |
|---|---|
| ID | S4-28 |
| Phase | 4: Risk and execution |
| State | Filed 27 Dec 2026. The inputs that A78, A83 and A84 answer are on `main`; the others wait for their questions |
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
- **The owner's answers (A78, 29 Dec 2026):** questions 3, 5, 6 and 7 of ADR-019. Each was its own critical PR, approved by the owner.
- **Losses (question 5):** on `main` (PR #484), for one strategy per account until TD-78.
- **Expected profit and what was tested (question 6):** both strategy tests record them, with a verdict for each pair, before any judged run. On `main` (PR #482).
- **A passed test that counts (question 3):** on `main`: the record (PR #486), the approval that names it (PR #489), and the risk service's own check of the record and the running code (PR #497).
- **Market types (question 7):** the gate asks both lists (PR #501). What fills them waits for #223.
- **Not built yet:** the cost of a round trip (question 2).
- **Settings (question 4, A83, 29 Dec 2026):** a passed test stands for the settings of its newest window.
- **Pairs (A84, 29 Dec 2026):** a pair passes only if its own trades and the whole run pass.
- **Open, waiting for the owner:** questions 1, 2 and 8, the thresholds (#64), the sideways rule (#223), and every input of a testnet account.

## The owner's choices, as questions (29 Dec 2026)
**Answered on 29 Dec 2026 (A78): option A for numbers 1 to 4, and for number 5 the same day (A83).** They are questions 3, 5, 6, 7 and 4 of [ADR-019](../../../adr/ADR-019-permission-gate-inputs.md), as they were put to the owner. An answer allows building that input. It approves no threshold and no strategy, and it opens no trade by itself: the thresholds (#64), the stop-distance limits (#425) and the sideways rule (#223) still refuse every entry.

### 1. Who makes a passed strategy test count for trading? (question 3, ask first)
**Refused until answered:** every entry. No test result can count, however good it is.

| Option | What it means for you |
|---|---|
| **A. You, when you approve the strategy (recommended)** | The approval page shows the test result, and your security key approves both together; a changed strategy or changed code needs a new test and a new approval |
| B. You, in a step of its own | You press the security key twice, once for the test result and once for the strategy, and may accept a result without approving the strategy yet |
| C. Nobody; a recorded pass counts at once | You press nothing, but anyone holding the research login could record a pass that you never saw |

**Why A:** a person sees every result before it counts, and the step exists already. B is as safe but adds a step in which nothing new is shown. C lets one stolen login get past this check.

### 2. From when do a strategy's losses count, and who ends a pause? (question 5)
**Refused until answered:** every entry, because the check that pauses a losing strategy has no reading.

| Option | What it means for you |
|---|---|
| **A. From your approval; only a new approval ends the pause (recommended)** | Losses since you approved this version count, open ones included; after a pause nothing trades until you look and approve again |
| B. From your approval; the pause ends by itself | Trading resumes after a waiting time without you; that time has no approved value and no measurement yet, so you would have to set it |
| C. From your approval; a "resume" button ends it | You resume the same version with your security key and the count starts again; this needs a new button and its own record |

**Why A:** a strategy that lost too much should not return because time passed. C is close to A, but makes it easier to resume without asking what went wrong. How many losses, or how large a loss, is not asked here: P11 (2% or 5 in a row) is provisional and belongs to #64.

### 3. Which result should stand for a strategy's expected profit per trade? (question 6)
**Refused until answered:** every entry, because the check that compares the expected profit with the costs has no reading.

| Option | What it means for you |
|---|---|
| **A. The average of the test trades (recommended)** | The plain average per trade before costs, from data the strategy was not tuned on; a few lucky trades can lift it |
| B. A cautious figure below the average | Fewer strategies get through; you would also choose how cautious, and no approved value for that exists |
| C. Decide after the first real results | You see real numbers first; every entry stays refused until then |

**Why A:** the 1.5 times costs of P11 was written for the average, and that margin is the caution. Moving to B later only makes the check stricter.

### 4. Should one list of market types apply to all strategies, or one each? (question 7)
A market type is, for example, "trend" or "sideways". **Refused until answered:** every entry, because the check of the market type has no list. It also needs the sideways rule (#223).

| Option | What it means for you |
|---|---|
| **A. Both must allow it (recommended)** | A strategy trades only in market types its own test supports, and only if your general list has them too |
| B. Only each strategy's own list | The test result alone decides; you have no general switch for a type of market |
| C. Only one general list | Simplest, but a strategy could trade in a type of market in which it was never tested |

**Why A:** it can only refuse more than B or C, and you keep one switch for all strategies.

### 5. Which settings may a strategy trade with after it passes its test? (question 4)
The test tunes the strategy again for each of its windows, so one passed test holds several sets of settings. This has to be fixed before the first judged result of #424 is read, so that nobody picks the set that looks best afterwards. **Refused until answered:** every entry, because a passed test does not yet name one approved version.

| Option | What it means for you |
|---|---|
| **A. Those chosen in the newest window (recommended)** | The strategy trades with the settings the test itself arrived at last; you approve exactly that set, and any other needs a new test |
| B. Those chosen in most windows | A set that often won, but maybe years ago; if no set wins more often than the others, there is no answer and nothing trades |
| C. A new tuning on all data up to today | The freshest settings, but no test has ever judged that set, so your approval would rest on trust |

**Why A:** it is the only choice that is always one set, needs no decision after the results are seen, and was itself tested on later data it was not tuned on. The test already fails if the settings jump by more than one step between two windows.

### Not asked now

| Question of ADR-019 | Why not | When |
|---|---|---|
| 1. How long a pass stays valid | The answer is a period, and nothing measured says how fast a result ages | With the first real walk-forward result |
| 2. How old the slippage calibration may be | No real calibration exists yet | With the first one, after the 24-hour recording |
| 8. Whose order book a testnet account uses | Testnet mode is not designed yet | With the ADR of #329 |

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
