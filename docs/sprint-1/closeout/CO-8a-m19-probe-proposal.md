# [CO-8a] M19 testnet probe: exact proposal for the owner's approval

| Field | Value |
|---|---|
| ID | CO-8a (proposal for CO-8, ADR-010 evidence item 3) |
| GitHub | Issue #12 (stays open). Unblocks S4-11 (#69) |
| State | **PROPOSED. Nothing in this document is authorised to run.** A46 authorises testnet order work in general; the owner said on 10 Dec 2026 (A59 item 4) that no order-placing probe runs until the owner approves the specific test case. Each case below has an ID so the owner can approve, change or refuse it one by one |
| Prepared | 10 Dec 2026, against `main` at `14058f8` |
| Runs where | The owner's machine only, with the owner's spot testnet key. Never in CI, a cloud session or GitHub Actions (the testnet host answers HTTP 451 to cloud runners, and A46 keeps the key on the owner's machine) |
| Venue | Binance Spot Testnet, `https://testnet.binance.vision` only. No production host, key or funds |

## 1. Why this probe exists
ADR-010 chose `stop_loss_limit` as the exchange-side stop for every entry (FR-20). The choice rests on Freqtrade's source only. S4-11 cannot be built on it until the testnet confirms that a resting stop is accepted, locks the coins, can be queried, amended and cancelled, and that an invalid stop is refused. This probe produces that evidence and nothing else.

## 2. What the probe is not
- It is not the platform's trading path. It does not go through the strategy, the risk service or Freqtrade, and it must never be wired into them. It is a fixed, scripted experiment on fake testnet funds with a hard size cap, so no platform risk limit is bypassed or changed: the risk engine, the persistent halt and the capital floor are untouched.
- The size is a fixed 20 USDT, not derived from equity. The 0.5% / 2% / 10% limits do not apply to testnet balances and are not tested here.
- It does not test a triggered stop filling under a fast move (the gap risk in ADR-010). Case T9 only observes passively whether a near stop triggers; a forced trigger is not possible without moving the market.

## 3. Preconditions (no orders; already allowed)
| ID | Step | Command | Pass condition |
|---|---|---|---|
| P0 | Public filters (CO-4) | `uv run python spikes/m19/stop_orders.py info` with the key variables unset | BTCUSDT lists `STOP_LOSS_LIMIT` in `orderTypes`; PRICE_FILTER, LOT_SIZE, NOTIONAL and PERCENT_PRICE_BY_SIDE present. If 20 USDT is below the NOTIONAL minimum, stop and report |
| P1 | Key check (CO-3) | `uv run python -m engine.keycheck` | Exit 0, `ACCEPTED: testnet key can read and trade spot only`. Any other verdict stops the probe |
| P2 | Balance read | `GET /api/v3/account` (read-only) | At least 30 USDT free; no open BTCUSDT orders. Record only the free BTC and USDT values in the scratch log |
| P3 | Script hardening merged | Section 5 changes in their own PR, merged on the owner's "merge N" | The probe script has `--case`, unique client IDs, cleanup and redaction |

## 4. Test cases (each needs the owner's approval by ID)
All cases use BTCUSDT, side SELL for stops, `timeInForce=GTC`, prices rounded down to `tickSize` and quantities down to `stepSize`. `last` is the ticker price read immediately before the case. `Q` is the BTC actually received in T1 after any commission, read from the account delta (not `executedQty`), rounded down to `stepSize`. Client order IDs are `m19-<run>-<case>`, where `<run>` is a UTC timestamp plus 4 random hex characters.

Cases run in this order. The refusal test (T4) runs before the resting stop so the refusal cannot be confused with an insufficient-balance error caused by the stop locking the coins.

| Case | Action | Exact request | Expected result | Evidence for |
|---|---|---|---|---|
| **T1** | Market buy | `POST /api/v3/order` `type=MARKET side=BUY quoteOrderQty=20` | `status=FILLED`; `fills[]` show price, commission and `commissionAsset`; free BTC rises by about 20/`last` | Fill shape; whether the fee is taken from the base asset (affects stop quantity in S4-11) |
| **T4** | Stop that would trigger at once | `STOP_LOSS_LIMIT quantity=Q stopPrice=last×1.005 price=last×1.004` | HTTP 400, code `-2010`, message "Stop price would trigger immediately." No order created | Our own pre-trade stop validation (S4-04) must still refuse this before it reaches the venue |
| **T2** | Resting stop | `STOP_LOSS_LIMIT quantity=Q stopPrice=last×0.995 price=last×0.994` | `status=NEW`; response echoes `stopPrice`, `price`, `type` | ADR-010 decision (limit gap 0.1% below the stop) |
| **T3** | Query and lock (read-only) | `GET /api/v3/order?origClientOrderId=…`, then `GET /api/v3/account` | Order `NEW`, `type=STOP_LOSS_LIMIT`; BTC `locked` = Q, `free` ≈ 0 | `stoploss_blocks_assets`; reconciliation fields for S4-10 |
| T8 *(optional)* | Duplicate client ID | Re-send T2 with the same `newClientOrderId` | Refused (`-2010` "Duplicate order sent."); still one open stop | Idempotent order IDs (engineering rule: retries look up first) |
| T5 *(optional)* | Amend the stop | `POST /api/v3/order/cancelReplace` `cancelReplaceMode=STOP_ON_FAILURE`, cancel T2, new stop `stopPrice=last×0.990 price=last×0.989`, new client ID `…-T5` | `cancelResult=SUCCESS`, `newOrderResult=SUCCESS`; one open stop at the new price | Stop moves in S4-11/S4-15 (A46 covers amendment) |
| **T6** | Cancel | `DELETE /api/v3/order?origClientOrderId=<open stop>`; repeat once | First: `status=CANCELED`, BTC returns to `free`. Second: code `-2011` "Unknown order sent." | Cancel path and safe cancel retries |
| **T7** | Sell back | `POST /api/v3/order` `type=MARKET side=SELL quantity=<free BTC delta, rounded down>` | `status=FILLED`; leftover BTC below one `stepSize` | Clean exit; dust handling |
| T9 *(optional)* | Passive trigger watch | After T7, buy 20 USDT again (T1 rules), rest a stop at `last×0.999 / last×0.998`, poll `GET /api/v3/order` every 30 s for at most 15 minutes, then cancel if still open and sell back | Either `FILLED` after a trigger (record the fill price against the limit) or still `NEW` (record "not triggered") | Whether testnet triggers and fills limit stops at all. Adds 1 buy, 1 stop, 1 cancel or fill, 1 sell |

**Minimum set the owner is asked to approve:** T1, T4, T2, T3, T6, T7. That is 4 order placements and 2 cancel calls, at most 20 USDT of testnet BTC held at any moment, for about two minutes. T5, T8 and T9 are optional; with all three the total is 8 placements, 1 cancel-replace and up to 3 cancels, and exposure never exceeds 20 USDT.

## 5. Script changes required before any run (separate PR; critical, owner merges)
The current `spikes/m19/stop_orders.py probe` must not be run as it is:
1. **Fixed client IDs** (`m19-buy`, `m19-stop-below`): a second run can collide. Use `m19-<run>-<case>` (Binance limit: 36 characters, `[a-zA-Z0-9-_]`).
2. **Sell-back uses `executedQty`**: if the fee is paid in BTC the sell exceeds the balance and fails, leaving BTC behind. Use the free-balance delta from `GET /api/v3/account`.
3. **No cleanup on failure** (CO-8 says the script cancels and sells back; the code does not). Add a `finally` block: cancel every open order whose client ID starts with `m19-<run>`, then sell the free BTC delta; if anything remains, print `CLEANUP REQUIRED` with the client IDs and exit non-zero.
4. **No abort rule**: any unexpected error (other than the expected T4 refusal) stops further cases and runs cleanup.
5. **No case selection**: add `probe --case T1,T4,T2,T3,T6,T7`; unknown or unapproved IDs are refused; T2 to T8 refuse to run without T1 in the same run.
6. **Hard caps in code**: `quoteOrderQty` is a constant 20, symbol fixed to BTCUSDT, at most 8 placements per run; the host constant is asserted equal to `https://testnet.binance.vision` and anything containing `api.binance.com` is refused.
7. **Output redaction**: print status, type, side, prices, quantities, commission, error code and message, and client IDs; omit `orderId`, `orderListId`, account fields other than the BTC/USDT deltas, and never the key. No retries: on a network error, look the order up by client ID before deciding anything.
8. Unit tests with a mocked transport for the order of calls, cleanup on each failure point, the caps and the redaction. No network in CI.

## 6. Abort and cleanup
| Situation | Action |
|---|---|
| P0, P1 or P2 fails | Stop. No order placed |
| T1 not `FILLED` | Cleanup (cancel any open, sell any delta), stop |
| T4 accepted (unexpected) | Cancel it at once; record as a **finding**: ADR-010 must say our own validation is the only guard |
| T2 refused | Skip T3, T5, T6, T8; run T7; record the error; ADR-010 is amended |
| Any cleanup step fails | Exit non-zero with `CLEANUP REQUIRED`; the owner cancels and sells in the testnet UI and confirms in the thread |
| After the run | `GET /api/v3/openOrders?symbol=BTCUSDT` returns `[]`; BTC free back to its P2 value within one `stepSize` |

## 7. Evidence and records
- Raw output stays in a scratch file on the owner's machine; it is not committed (A46: no order or account identifiers in Git).
- A docs PR updates ADR-010 evidence item 3 with a per-case table: case, request shape, status or error code and message, fee asset, and the date and command. ADR-010 moves to Approved only on the owner's approval of that PR.
- A progress-register entry, and S4-11's prerequisite row in BACKLOG.md marked met.

## 8. What the owner is asked to decide
Reply in the thread, for example: **"Approve M19 cases T1, T4, T2, T3, T6, T7 on BTCUSDT testnet, 20 USDT, after the script PR merges."** Add T5, T8 or T9 if wanted, or change sizes and prices. The approval is recorded as a new decision in the register before the run. It does not authorise any other testnet experiment, S4-10/S4-11 order tests, live mode or production keys.
