# ADR-017 The practice account keeps its own books

**Status:** **Approved.** Direction: A72, 24 Dec 2026, 16:51 UTC: a clearly defined, reliable equity and balance source that is not Freqtrade's database. Details: each part was Provisional until its pull request merged, and all four are merged: #341 (`2e81675`, 24 Dec 2026), #346 (`a85b0fa`), #367 (`63f78eb`) and #379 (`ce64b74`), all 25 Dec 2026. The testnet parts of S4-21 (#326) and S4-22 (#327) are not built and are not covered by this record.

**Context.** The risk service sizes entries and applies the 0.5%, 2%, 10%, 30% and 60% limits from equity, balances and open exposure. For a practice (dry-run) account nothing supplied them, so it could only refuse. Freqtrade keeps a simulated wallet in its own database, but ADR-011 R3 treats that database as a cache and forbids using it for risk decisions.

**Options.**

| Option | For | Against |
|---|---|---|
| (a) Read the bot's wallet through its API as "the exchange" | Little code | The component being checked supplies the figures that check it. Needs an exception to R3 |
| (b) **Our own books, fed by reported fills (chosen)** | The risk service owns its inputs; every figure can be recomputed; the same shape as testnet | The bot must report fills, and a missed report must stop entries |
| (c) No practice trading, testnet only | No simulation to maintain | Nothing can be rehearsed without order permission; refused by A72 |

**Decision.**
1. **Books.** `practice_fills` is append-only. Cash and coins are always recomputed from starting capital plus fills. The fee is ours (0.1% of each fill), not the bot's.
2. **Who writes.** The bot reports each filled order to `POST /v1/practice/fills`, signed like every risk request. The database function records it once per fill reference. It refuses, and raises an L2 halt, for a buy without our approval, a quantity above the approval, a price more than 0.1% above it, more cash or coins than the books hold, a time in the future or outside the 15 minutes its approval was counted as exposure, a reference reused with other content, or a price far from the latest stored bid (point 9).
3. **Unreported fills stop entries.** The strategy base repeats a report until it is accepted. Until then, and after every start until all trades are checked, it refuses entries. Exits are never held back.
4. **Equity.** `engine.practicefeed` values the books at the best bid every 10 seconds. It asks Binance's public market-data host itself: the dashboard's price stream is display-only by an earlier owner rule, and a test keeps it out of risk code. A held coin with no bid newer than 30 seconds means no equity is written; the risk service treats equity older than 90 seconds as unknown. It then refuses the next entry **and pauses entries until 00:00 UTC** (S4-05), so a price outage longer than 90 seconds can end the practice day.
5. **Exposure.** Holdings at the bid, plus approved entries that have not filled, for 15 minutes or until their order is known to have closed. The decision is taken again under the account's lock when the approval is recorded, so simultaneous requests cannot share the same room.
6. **Orders (S4-22).** The bot reports the complete list of its open orders to `POST /v1/practice/orders` whenever it changes. `practice_orders` keeps each order once. The list carries the bot's time: one that is not newer than the last changes nothing, and it closes only orders placed before it. An order missing from the list has closed: filled if the books hold its whole quantity, else cancelled. An entry order without its own approval halts the account at once, before it can fill. A cancelled entry gives its room to others, so a fill for one is booked and halts the account, and one listed as open again counts again and halts it. An exit order that closed without a fill is also reported by itself, to `POST /v1/practice/closed-orders`, because a stop placed and replaced within one loop is on no list (TD-51). Each fill or closed-order report carries the bot's time too, and a list made before it changes nothing. A list the books ignored is sent again on the next loop (TD-45). A separate table keeps simulated orders out of `orders`, which accepts the testnet venue only (A46).
7. **A halt cancels a waiting entry (S4-22).** The bot asks for the halt on every loop while an entry is unfilled, and cancels it if the account is halted or the halt cannot be read. Exits and stops stay.
8. **Practice only.** Every function and route requires the account's capital row to be labelled `simulated`. A testnet or live account is refused.
9. **Price check (TD-42, merged with #379).** A fill's price must lie between half and twice the latest stored bid. If the bid and the fill are more than 60 seconds apart, the limits are a tenth and ten times. Why so wide: a bot that was off overnight fills an open stop at the stop's own price, so a real exit can be far from today's bid, and refusing one leaves coins in the books that the bot no longer holds. The check stops impossible prices, not optimistic ones. With no bid stored, the other checks decide alone.
10. **The feed's own role (TD-42).** `engine.practicefeed` connects as `feed_login` (`feed_app`). It writes bids and equity snapshots and runs the reconciliation. It cannot read or write an approval, an order or a fill, and `risk_app` no longer writes bids.

11. **An approval the bot will not use (TD-75, #462).** An approval holds its room for 15 minutes. If its answer arrives too late, or the bot drops the entry, no order will follow, and the pair would be refused for that time. The bot first forgets the approval, then reports the request to `POST /v1/practice/unused-approvals` at the start of its next loop, and again on every loop until the answer arrives. The approval then no longer counts as exposure. If the report arrives before the request, the request is refused when it comes, so nothing is left behind. An approval with an order or a fill is never given back (409, `in_use`). If an order or a fill arrives for one that was given back, it is booked, counts again and halts the account at L2 (`used_after_return`), as for a cancelled entry in point 6: refusing it would hide coins the bot holds. Without a report nothing changes: the approval counts for its 15 minutes. That is also the case after a restart of the bot, and when Freqtrade fails to place an order that the bot had already confirmed.

**How ADR-011's rules are met.** R1: for a practice account the simulated exchange state is these books. R2, R4: reconciled at start, every minute and with every fill. R3: Freqtrade's database is never read by a platform process. R5, R6: a difference raises L2 and stays until the owner clears it. R7: every row is labelled `simulated`.

**Consequences.**
- Approvals and their fills are tied together, so a fill whose approval is lost is unapproved, and the account halts. Since TD-42 the bot saves the approval and the stop in its own database before it places the order, and places none if it cannot, so a restart at any moment keeps them. If a fill is refused for another reason, **clearing the halt does not help**: the bot repeats the refused report on its next loop and the account halts again. The only way back is a new practice account and an empty `freqtrade-state` volume.
- There is no correction entry. Books that are wrong need a new practice account.
- Practice results stay optimistic. Freqtrade fills a stop-limit at its limit price even when the market has gapped past it, and assumes at most 5% slippage. Practice results are not evidence of live performance.
- Reported prices come from the bot's simulator. The approval bounds a buy's price from above; the price check only stops impossible ones.
- Testnet accounts need their own feed from the exchange's balances (the rest of S4-21, #326).

**Evidence.** `risk/tests/test_practice_db.py` (each limit at its boundary, on a real database) and `risk/e2e/practice_run.py` (the pinned Freqtrade, the risk service, the feed and PostgreSQL together, in CI as `practice end-to-end`).

## Tests that S4-21 and S4-22 must pass (#325)

These apply to practice accounts. Every test named here is on `main` and runs in CI.

| What must hold | Proved by |
|---|---|
| **Mode mix-up:** a testnet account has no practice books: a fill report is 403 `not_a_practice_account`, and the read and reconcile functions refuse it | `risk/tests/test_practice_db.py::test_a_testnet_account_has_no_practice_books` |
| **Mode mix-up:** a testnet account cannot report practice orders | `risk/tests/test_practice_orders_db.py::test_a_testnet_account_has_no_practice_orders` |
| **Mode mix-up:** the feed refuses an account that is not a practice account | `test_practice_db.py::test_the_feed_refuses_an_account_that_is_not_a_practice_account` |
| **Mode mix-up:** no capital row can be labelled `live` | `db/tests/test_equity_capital.py` (the check of migration 0015) |
| One account never reads or writes another's books or orders | `test_one_account_never_reads_or_writes_anothers_books`, `test_one_account_never_reads_or_closes_anothers_orders` |
| Loss at 1.99%, 2.00% and 2.01%, and the 10% floor, through the running service | `test_the_daily_loss_at_1_99_2_00_and_2_01_percent`, `test_the_10_percent_floor_refuses_on_a_day_that_lost_nothing` |
| A stale or missing price, or no feed, refuses | `test_a_stale_price_or_a_missing_feed_refuses`, `test_the_feed_records_nothing_when_a_held_coin_has_no_fresh_price` |
| Entries wait for the first check after a start | `test_entries_wait_for_the_first_check_after_a_start` |
| One record per fill and per order; reused references conflict | `test_a_repeated_report_changes_nothing`, `test_the_same_fill_with_other_values_is_a_conflict`, `test_an_order_is_recorded_once_and_filled_by_its_fill` |
| Late and out-of-order lists change nothing | `test_a_late_list_changes_nothing`, `test_a_list_from_before_an_order_closed_never_opens_it_again` |
| A halt cancels an unfilled entry and nothing else; a restart keeps the approval and the stop | `engine/strategy/container_tests/test_risk_service_in_freqtrade.py` |
| The parts work together and place no exchange order | `risk/e2e/practice_run.py` (CI job `practice end-to-end`, with a simulated market) |

**Not tested yet** (no test found on 26 Dec 2026):
- A testnet account calling `POST /v1/practice/closed-orders`. The route's own tests use practice accounts only.
- The opposite mix-up: a practice account given to the testnet reconciler (`engine/reconcile`).
- The feed process restarted across 00:00 UTC, and two feed processes for one account at once. The daily-loss rule itself is tested for a missing start-of-day value (`risk/tests/test_daily_loss.py`).
- The practice loop against real market prices. The end-to-end run uses a simulated market.
- Everything for testnet accounts in #326 and #327, which is not built.
