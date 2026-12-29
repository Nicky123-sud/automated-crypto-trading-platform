# ADR-019 One trusted source and one age limit for each input of the permission gate

**Status:** Provisional until the owner merges the pull request that carries this record (S4-28 step 1, #426). It is a document only: no code, no threshold, no migration. The next steps of S4-28 start after that.

**Context.** The permission gate (ADR-008) has eight checks. Today only one of their inputs has a source: whether the strategy, version and pair in a request are the ones in force (ADR-018). Every other input is empty, so its check answers `input_unavailable` and every entry is refused. Approving the thresholds (#64) would not change that.

What the code says today (VERIFIED on `main`, `969e72f`):

- `research_runs.verdict` holds a G2 result, but its `config_hash` is the hash of the test run's settings (grid, windows, balance). It is not the hash of an approved configuration, so the two cannot be matched. The risk service has no right to read the table.
- A walk-forward chooses parameters again in every window. Its verdict does not name one parameter set.
- The gate runs before sizing, so "depth compared with the order size" has no order size yet.
- `depth_band_fraction` is required, and no check uses it (#64, L-3).
- A recorded practice sale names no approval, so no strategy.
- The recorder keeps 20 levels of the order book by default. The dashboard's price stream is display-only and is never a source (TD-11).

**Rules for every input.**

1. **Who may supply it.** The risk service computes each input itself, from tables that only our own services can write. A strategy, the bot and Freqtrade's database never supply one (ADR-011 R3).
2. **Missing, unreadable, malformed, too old or from the future means unavailable, and that refuses.** There is no fallback to a second source or an older value.
3. **Age is judged at the moment of the decision,** against the time the data was asked for or the candle closed, never the time a row was written.
4. **Two limits, the stricter one wins.** The age limits below protect the source. The approved `max_data_age_seconds` (#64) can only shorten them.
5. **Exact numbers.** `Decimal` only. Private values (edge, calibration, parameters) are never logged. A refusal names the input, not its value (A32).

**Decision: one source per input.**

| Check | Input | The one source | Age limit |
|---|---|---|---|
| 1 Strategy | `config_effective` | The configuration in force (ADR-018), as built | Read at the decision |
| 1 Strategy | `g2_passed` | A new record of the G2 verdict, bound to exactly one approved configuration (below) | Open question 1 |
| 2 Pause | `consecutive_losses`, `allocation_loss_fraction` | The account's own books: recorded fills, their approvals and the starting capital. Never Freqtrade's profit figures | Read at the decision, and the books must be reconciled within 120 s (ADR-011 R4, as built) |
| 3 Regime | `regime` | The classifier the owner approves in #223, on closed daily candles from `candles`, kept current by S3-15 (#324) | The last complete UTC day must be there, and no day missing in the window |
| 4 Volatility | `atr_pct` | ATR over 14 closed candles of the strategy's approved size, divided by the last close, from `candles`. The same formula as the research | The candle that closed last must be there, and none missing in the window |
| 5 Liquidity | `spread_fraction`, `depth_multiple` | One public order book per pair, fetched by the feed that already fetches the prices for the books, each round (10 s) | 30 s, the limit already used for prices (S2-07) |
| 6 Data | `data_age_seconds` | The older of the price and the order book used in this decision | 30 s, as above |
| 6 Data | `exchange_healthy` | The feed's last round: every request answered and Binance's public `exchangeInfo` says the pair is `TRADING`. One failed round is unhealthy, so no number is needed for an "error burst" | 30 s, as above |
| 7 ML drift | `drift_detected` | None while no model ships: passes, as built (S5-08 adds it) | Not applicable |
| 8 Edge | `expected_edge` | The out-of-sample trades behind the same G2 record: average result per trade **before** costs, as a fraction of the amount bought | As the G2 record |
| 8 Edge | `round_trip_cost` | Computed at the decision: twice the fee, the spread now, and twice the slippage for the largest allowed order, with the owner's private calibration file | Fee: the table in use. Spread: 30 s. Calibration: open question 2 |

**The G2 record.** A new append-only record. It names:

- the account's configuration hash: strategy, pairs, allocation, parameters and candle size;
- one pair, because each pair passes G2 on its own (ADR-013);
- one SHA-256 over all the code that decides its trades (next paragraph);
- the run and the stored report it comes from, the verdict, the expected edge before costs, and the regimes its report supports.

The newest record for exactly that combination decides, so a later `fail` ends an earlier `pass`. A pass for another version, pair, candle size or parameter set does not count. `inconclusive` is not a pass. **Passing G2 is still not permission for paper or live trading.** This input only stops being a reason to refuse.

**Which code was tested.** The hash covers the strategy's file, all of `engine/strategy` (the shared base every strategy extends), all of `libs/tradecore`, and the digest of the pinned Freqtrade image, which brings the indicators. Whole folders, because a list of single files can miss one.
- *The research command* hashes the files it ran.
- *The risk service* hashes the deployed files itself. It gets the same folders of the reviewed checkout that the bot gets, mounted read-only, and the image digest from the same line of `compose.yaml`. It never asks the bot (rule 1).
- *The bot's launcher* also reports the hash of what it loaded. That report can only refuse: if it is missing or differs, the bot runs something other than what was tested, and `g2_passed` is unavailable until it is started again from the reviewed files.

A change to any of these files ends the pass, even a small one, and the walk-forward has to run again. A bot container that lies about its own hash is not detected here; it still gets only what the risk service approves.

**As built (migration 0051).** The record names the strategy, the candle size, a hash of the parameters, the code and one pair. The approval ties it to one configuration, so pairs and allocation are bound there: a configuration of another version, or with another allocation, needs its own approval. A later `fail` of the same strategy, candle size, pair and code ends a pass whichever parameters it chose, because the test judges the way they are chosen. "Later" compares when the two runs were stored, never when their records were added, so recording an old pass after a newer fail does not bring it back; with equal times the fail counts.

**The gate already asks both lists** (question 7). The present market type must be in the approved list and in the strategy's own tested list; each refuses with its own reason (`regime_not_validated...`, `regime_not_tested`), and a missing one is `regime_input_unavailable`. Nothing fills either today.

**Not in the record yet: the market types** (question 7). No approved rule names them until #223 is decided. A later migration then adds an empty column for them. Records written before stay as they are, because nobody may change one; an empty value means "not known", which refuses. A strategy tested before that needs a new run.

**How the owner approves it (API and page).** `POST /configs/{id}/approve` may carry `tests`: the id and hash of up to three records. They are part of what the security key signs. The database binds them in the transaction of the approval; if one does not count, nothing is approved, the answer is 409 `test_does_not_count`, and the refusal is audited. The page Strategies shows for each pair what its test says, names the passed tests in the confirmation, and never offers a failed one. A test that arrives after the approval needs the settings to be proposed and approved again.

**How the risk service decides (`riskengine/evidence.py`).** At every request it reads the record that the approval in force names for the pair, asks the database whether it still stands, and hashes the deployed files itself. The bot sends the hash of what its launcher started with each request.

| Situation | `g2_passed` |
|---|---|
| No record named, a later fail, or the deployed code is not the tested code | False: `strategy_no_g2_pass` |
| The deployed files cannot be read, or the bot names no hash or another one | Unknown: `strategy_approved_input_unavailable` |
| Everything agrees | True, and `expected_edge` comes from the same record |

So after a change to the code on disk the pass ends at the next request, and a bot that still runs the old files is refused until it is started again. Exits never depend on any of this.

**Who writes the G2 record.** A new database role for this alone, `verdict_app`. It may add a record through one function and change or delete nothing. The function takes a run's id and its stored report, whose SHA-256 must be the one in `research_runs`, and reads every value from that report. So the caller cannot type "pass" next to a failed run, nor an edge or a code hash. The API, the bot, the feed and `research_app` cannot write the record; `risk_app` may only read it.

A person who holds the research logins could still make up a run and its record. So a record on its own never counts: it needs the owner's approval with the security key, which names the record's id and hash (question 3). A `fail` needs no approval to count. The database owner can go round every table's rules, as everywhere in this system; the audit chain is what shows that.

**Order size and depth.** The gate stays before sizing. It uses the largest order the caps allow: the smaller of 30% of equity and the strategy's allocation. The real order is never larger, so this can only refuse more. The depth is the money offered within `depth_band_fraction` of the middle price, on the thinner side: a buyer needs the sellers now and the buyers later. So `depth_band_fraction` is **used**, not dropped. If the fetched book ends inside the band, only what was seen counts, which is again the cautious side.

**Edge before costs.** The check asks for an edge of a multiple of the round-trip cost. An edge from which costs were already taken would count them twice.

**Why the feed and not the recorder.** The recorder exists for research, stores 20 levels by default and may be switched off. A decision should not depend on it. The feed already serves the books, has its own database role and no key. Binance serves the order book, candles and `exchangeInfo` from the public host without a key.

**Request budget.** Binance allows 6,000 units a minute for each internet address, on all its services together (VERIFIED, 27 Dec 2026: its API documentation, and the answer of the public host).

| Per round of 10 s | Units |
|---|---|
| Order book, 1,000 levels, three pairs | 3 x 50 |
| `exchangeInfo` for three pairs | 20 |
| Best prices, as today | 4 |
| **A minute** | **1,044, about 17%** |

- The bot, the candle service (2 units a request) and the recorder share that address. Their use is NOT VERIFIED. Every answer says how much the address has used; step 2 records the peak of a full day before this is relied on.
- The market part is fetched once for everybody, never once for each account. Otherwise five accounts would use most of the limit. One shared row, `market_rounds`, holds whose turn it is and until when Binance asked for silence, so both hold for every feed and after a restart (added with step 2).
- Told to slow down (429) or banned (418), the feed asks for nothing until the time Binance names has passed. It writes no row meanwhile, so after 30 seconds the inputs are unavailable and entries are refused. It does not switch to another host or address.
- A ban would also reach the bot's exits, because they use the same address. That is why the feed gives way at the first 429.

**Alternatives considered.**
- *The bot sends the values with each request.* Simple, but the caller would then decide whether it may trade. Rejected.
- *The risk service fetches from Binance during a decision.* Freshest, but a slow answer would block a decision, and the service would need the internet. Rejected.
- *The dashboard's stream in Redis.* Display-only, and it carries no depth (TD-11). Rejected.
- *Match the research run by strategy name.* A pass of old parameters would open the gate for new ones. Rejected.
- *Leave G2 to a person's judgement at approval.* Then the gate cannot refuse when the strategy or its code changes later. Rejected as the only control.

**The owner's answers.** Merging this record approved the sources and rules above. The owner answered questions 3, 5, 6 and 7 (A78) and question 4 (A83) on 29 Dec 2026, each as recommended. Questions 1, 2 and 8 are open. Until one is answered, its input stays unavailable and entries stay refused.

| # | Question | Recommendation, or the decision |
|---|---|---|
| 1 | How long does a G2 pass stay valid? | A fixed period, chosen with the first real results. No number is proposed |
| 2 | How old may the slippage calibration be? | The same: decide with the first real calibration |
| 3 | Who makes a pass count? | **Decided (A78).** You do, in the step you already take: approving a configuration with the security key shows its G2 record, and the approval is bound to that record. No second key press |
| 4 | Which parameters does a walk-forward verdict stand for? | **Decided (A83).** The set chosen in the newest window. "Stable parameters" already means neighbouring windows agree. Any other set needs a new test |
| 5 | From when does the pause count losses, and what ends it? | **Decided (A78).** From the moment the configuration version took effect, with the open loss at the current bid included, measured against the approved share of the equity at that moment. Only a new approval ends it, never time alone |
| 6 | Is the average the right "expected edge"? | **Decided (A78).** Yes, it is what the 1.5 in P11 was meant for. A more cautious figure can replace it later |
| 7 | One list of allowed regimes, or one per strategy? | **Decided (A78).** Both: a strategy may trade only in the regimes of its own G2 record, and only if the approved list (#64) allows them |
| 8 | For a testnet account: the order book of the testnet or of the real market? | The book of the place the order goes to, and candles from the real market. Decided with S4-24 (#329), not here |

The threshold values stay with #64, and the sideways rule with #223.

**Consequences.**
- S4-28 needs a migration (critical): the G2 record with its own role, one row per pair for the newest order book and pair status, and read rights for the risk service. Row-level security applies to everything that names an account.
- S3-15 (#324) becomes a condition for real practice entries, because regime and volatility need complete candles. Until it runs, entries stay refused.
- Just after a candle closes, the entry is refused until that candle is stored. This is seconds, and is measured when it is built.
- A sale has to be tied to the strategy that opened the position. One bot runs one strategy per account (ADR-018), so the position's buys name it. If they name two, both inputs are unavailable.
- The regime rule, ATR and slippage formula exist only in the research package. The service needs the same code, not a copy, so they move to the shared library.
- The gate will refuse more often than a person might expect, for example during every short Binance outage. That is ADR-008's purpose.

**How it will be shown to work (S4-28).** For every input: fresh passes, and stale, missing, malformed and future-dated each refuse. A pass for another version, pair, candle size, parameter set or code hash refuses, and so does one the owner has not approved. No other role can write one. A 429 leads to refusals, not to more requests. The practice run enters a trade with nothing stubbed.
