# [CO-8a] M19 Binance Spot Testnet order probe: authorisation package

| Field | Value |
|---|---|
| ID | CO-8a (authorisation package for CO-8, ADR-010 evidence item 3) |
| GitHub | Issue #12 (stays open). Unblocks S4-11 (#69) |
| State | **AWAITING OWNER AUTHORISATION. Nothing in this document may run until the owner authorises named cases in writing.** A46 authorises testnet order work in general; A59 item 4 (10 Dec 2026) requires the owner's approval of the specific test cases. The owner asked for this package on 10 Dec 2026 (11 points, answered in sections 1 to 11) |
| Prepared | 10 Dec 2026, against `main` at `14058f8` |
| Runs where | The owner's Windows laptop only, with the owner's spot testnet key. Never in CI, a cloud session or GitHub Actions |

## 0. Summary for the decision
- **What:** buy 20 USDT of BTC on the Binance Spot Testnet, prove that a stop order is refused when it would trigger at once, rest a `STOP_LOSS_LIMIT` sell stop below the market, query it, cancel it, and sell the BTC back.
- **Size:** 20 USDT of virtual testnet funds; at most 20 USDT held at any moment; about two minutes.
- **Before it can run:** a separate script-hardening PR (section 12) must merge on the owner's "merge N". The current `spikes/m19/stop_orders.py probe` must **not** be run as it is.
- **What the owner authorises:** the case IDs in section 6 (minimum set T1, T4, T2, T3, T6, T7). The wording is in section 14.

## 1. Test objective and acceptance criteria
**Objective.** Produce observed evidence for ADR-010 (exchange-side stop on every entry, FR-20): that the Spot Testnet accepts, reports, locks funds for and cancels a `STOP_LOSS_LIMIT` sell, refuses a stop that would trigger immediately, and leaves no open order or position afterwards. S4-11 is built on this evidence.

**Acceptance criteria** (all must hold; any failure is recorded, not hidden):
| # | Criterion | Checked by |
|---|---|---|
| AC1 | Preconditions P0 to P2 pass before any order | Section 13 output |
| AC2 | T1 market buy ends `FILLED`; the fee and fee asset are recorded | T1 response |
| AC3 | T4 is refused with HTTP 400 and no order is created | T4 response, then `openOrders` |
| AC4 | T2 rests with `status=NEW`, `type=STOP_LOSS_LIMIT`, and echoes `stopPrice` and `price` | T2 response |
| AC5 | T3 query shows the stop `NEW`, and the account shows the stop quantity as `locked` BTC | T3 responses |
| AC6 | T6 cancel answers `CANCELED`; a repeat cancel answers "unknown order"; BTC returns to `free` | T6 responses |
| AC7 | After T7 and the final check, `openOrders` is `[]` and free BTC is back to its P2 value within one `stepSize` | Section 8 checks |
| AC8 | The raw output stays on the owner's machine; only the per-case evidence table is committed (no order IDs, no balances beyond deltas, no key) | Docs PR review |
| AC9 | ADR-010 evidence item 3 is updated in a docs PR and its decision confirmed or amended for the owner | PR |

## 2. Trading pair and order types
- **Pair:** BTCUSDT only (hard-coded in the script; any other symbol is refused).
- **Order types used:** `MARKET` (buy T1, sell T7), `STOP_LOSS_LIMIT` with `timeInForce=GTC` (T2, T4, optional T5/T8/T9). Optional T5 uses `POST /api/v3/order/cancelReplace`. No other type, no OCO, no margin or futures parameter.

## 3. Exact quantity, price and notional
`last` = `GET /api/v3/ticker/price?symbol=BTCUSDT`, read immediately before each case. Prices are rounded **down** to `PRICE_FILTER.tickSize`; quantities **down** to `LOT_SIZE.stepSize`. `Q` = the BTC actually received in T1, measured as the free-BTC increase between P2 and after T1 (so a fee taken in BTC is already deducted), rounded down to `stepSize`.

| Case | Side / type | Quantity | Stop price | Limit price | Notional |
|---|---|---|---|---|---|
| T1 | BUY MARKET | `quoteOrderQty=20` (USDT) | n/a | n/a | 20 USDT |
| T4 | SELL STOP_LOSS_LIMIT | Q | last × 1.005 | last × 1.004 | ≈ 20 USDT (should be refused) |
| T2 | SELL STOP_LOSS_LIMIT | Q | last × 0.995 | last × 0.994 | ≈ 20 USDT |
| T5 (opt.) | cancel-replace T2 | Q | last × 0.990 | last × 0.989 | ≈ 20 USDT |
| T8 (opt.) | repeat T2 (same client ID) | Q | as T2 | as T2 | refused |
| T7 | SELL MARKET | free-BTC delta, rounded down | n/a | n/a | ≈ 20 USDT |
| T9 (opt.) | BUY MARKET 20 USDT, then SELL STOP_LOSS_LIMIT | Q₂ | last × 0.999 | last × 0.998 | ≈ 20 USDT |

The 0.1% gap between stop and limit is ADR-010's provisional design. P0 confirms that 20 USDT is above the pair's `NOTIONAL.minNotional` and that the prices fit `PERCENT_PRICE_BY_SIDE`; if not, the run stops and the owner is asked for new figures (nothing is changed silently).

## 4. Endpoint and credentials belong only to the Binance Spot Testnet
- **Host:** `https://testnet.binance.vision` only, the REST base URL Binance publishes for the Spot Test Network ([Binance Spot Testnet general info](https://developers.binance.com/docs/binance-spot-api-docs/testnet/general-info)). It is a constant in the script, checked against an allowlist of exactly `{"testnet.binance.vision"}` before every request (the same rule as `api/src/tradeapi/keys/check.py`, `ALLOWED_HOSTS`).
- **Key:** the owner's Spot Testnet HMAC key, created at testnet.binance.vision, read from `BINANCE_TESTNET_API_KEY` / `BINANCE_TESTNET_API_SECRET` for the length of one PowerShell session, never written to a file, never printed or logged, never in Git, CI or Actions secrets (A46).
- **Proof the key is a testnet key:** P1 runs `python -m engine.keycheck`, which signs `GET /api/v3/account` on the testnet host. A production key is rejected by the testnet itself (Binance error -2014/-2015), so the check fails closed.

## 5. No production credentials or live endpoints can be used
| Control | Where | Status |
|---|---|---|
| Host constant plus allowlist check before every call; anything else (including `api.binance.com`, `api1..4.binance.com`, `fapi`, `dapi`) raises before a socket opens | Hardened script (section 12, fix 6) | To build; unit-tested |
| **Redirects never followed** (a 3xx answer stops the run; `Location` is not read) | Hardened script, fix 7 (the current script uses urllib's default opener, which follows redirects) | To build; unit-tested |
| Path allowlist: only the six `/api/v3/...` paths in section 11 | Hardened script, fix 8 | To build; unit-tested |
| Only variables named `BINANCE_TESTNET_*` are read; no production variable name exists in the script | Current script and hardened script | VERIFIED in current code |
| The testnet rejects production keys | Binance | External behaviour |
| Run only on the owner's laptop; the testnet answers HTTP 451 to cloud runners anyway | Procedure, A46 | — |
| `grep -rniE "sapi|withdraw|margin|futures|fapi|transfer|api\.binance\.com" spikes/m19` returns nothing | Current code, 10 Dec 2026 (exit 1, no match) | VERIFIED; repeated in the hardening PR's CI |

## 6. Test cases, expected responses and order lifecycle
Client order IDs are `m19-<run>-<case>`, `<run>` = UTC `YYYYMMDDHHMMSS` plus 4 random hex characters (≤ 36 characters, Binance's limit). Cases run in this order. T4 runs **before** T2 so its refusal cannot be confused with an insufficient-balance error caused by T2 locking the coins.

| Order | Case | Request | Expected response | Lifecycle |
|---|---|---|---|---|
| 1 | **T1** buy | `POST /api/v3/order symbol=BTCUSDT side=BUY type=MARKET quoteOrderQty=20 newClientOrderId=m19-<run>-T1` | HTTP 200, `status=FILLED`, `executedQty>0`, `cummulativeQuoteQty≈20`, `fills[]` with `price`, `qty`, `commission`, `commissionAsset` | NEW → FILLED (immediate) |
| 2 | **T4** refusal | `POST /api/v3/order … side=SELL type=STOP_LOSS_LIMIT timeInForce=GTC quantity=Q stopPrice=last×1.005 price=last×1.004 newClientOrderId=m19-<run>-T4` | HTTP 400, `code=-2010`, `msg="Order would trigger immediately."` or `msg="Stop price would trigger immediately."` (per Binance error docs; NOT VERIFIED on testnet) | No order created |
| 3 | **T2** rest | as T4 with `stopPrice=last×0.995 price=last×0.994`, client ID `…-T2` | HTTP 200, `status=NEW`, `type=STOP_LOSS_LIMIT`, echoes `stopPrice` and `price` | NEW (resting, not triggered) |
| 4 | **T3** query (read-only) | `GET /api/v3/order?symbol=BTCUSDT&origClientOrderId=m19-<run>-T2`; `GET /api/v3/account` | Order `status=NEW`; BTC `locked` = Q, `free` ≈ P2 value | NEW |
| 5 | T8 (opt.) duplicate | Repeat T2 exactly | HTTP 400, `code=-2010`, "Duplicate order sent."; still one open stop | unchanged |
| 6 | T5 (opt.) amend | `POST /api/v3/order/cancelReplace cancelReplaceMode=STOP_ON_FAILURE cancelOrigClientOrderId=…-T2 newClientOrderId=…-T5`, new prices per section 3 | `cancelResult=SUCCESS`, `newOrderResult=SUCCESS` | T2 CANCELED; T5 NEW |
| 7 | **T6** cancel | `DELETE /api/v3/order?symbol=BTCUSDT&origClientOrderId=<open stop>`, then the same call once more | First: `status=CANCELED`. Second: HTTP 400, `code=-2011`, "Unknown order sent." | NEW → CANCELED |
| 8 | **T7** sell back | `POST /api/v3/order … side=SELL type=MARKET quantity=<free-BTC delta rounded down> newClientOrderId=…-T7` | `status=FILLED`; leftover BTC < one `stepSize` | NEW → FILLED |
| 9 | T9 (opt.) trigger watch | After T7: buy 20 USDT (as T1, `…-T9b`), rest a stop `…-T9s` at last×0.999 / ×0.998, poll `GET /api/v3/order` every 30 s for ≤ 15 min, cancel if still open, sell back (`…-T9x`) | Either `FILLED` / `PARTIALLY_FILLED` after a trigger (record fill price vs limit), or still `NEW` ("not triggered") | NEW → (trigger) → FILLED, or NEW → CANCELED |

**Minimum set:** T1, T4, T2, T3, T6, T7 = 4 order placements, 2 cancel calls, 3 read calls. With T5, T8 and T9 added: 8 placements, 1 cancel-replace, up to 3 cancels.

## 7. Cancellation procedure and proof that no test order remains
1. T6 cancels the open stop by `origClientOrderId` (never by `orderId`, which is not kept).
2. The script then calls `GET /api/v3/openOrders?symbol=BTCUSDT` and fails the run (exit 2, `CLEANUP REQUIRED`) unless the answer is `[]` or holds only orders whose client IDs do not start with `m19-`.
3. The `finally` block repeats steps 1 and 2 for every `m19-<run>-*` ID on any exit path, including Ctrl+C and exceptions.
4. **Owner's independent check:** after the script exits, run `uv run python spikes/m19/stop_orders.py check` (read-only: `openOrders` and the BTC/USDT free and locked deltas against P2), and look at the testnet web UI's open orders. Both must show nothing open.

## 8. Cleanup and reconciliation
| Step | Action | Pass |
|---|---|---|
| R1 | Cancel any open `m19-<run>-*` order (section 7) | `openOrders` = `[]` |
| R2 | Sell the free-BTC delta versus P2, rounded down to `stepSize`, if it is above the notional minimum | `FILLED` |
| R3 | Reconcile: free BTC within one `stepSize` of P2; locked BTC = P2 locked; USDT change = −(fees + spread), recorded | All three hold |
| R4 | If any step fails: exit code 2 and a `CLEANUP REQUIRED` line listing the client IDs. The owner cancels and sells in the testnet UI and confirms in the thread. No retry loop |
| R5 | Clear the key from the session: `Remove-Item Env:BINANCE_TESTNET_API_KEY, Env:BINANCE_TESTNET_API_SECRET` | Variables gone |

Rollback is the same as cleanup: the testnet funds are virtual, nothing in the platform's database or configuration is touched, and no platform code path calls the script.

## 9. Maximum exposure and testnet balance constraints
- **Maximum held at any moment: 20 USDT of testnet BTC** (T9's second buy happens only after T7 has sold). Maximum orders per run: 8 placements (hard cap in code).
- **Funds are virtual** and "can not be transferred in/out of the Spot Test Network"; the network is reset to a blank state about once a month without notice, which clears orders and balances ([Binance testnet general info](https://developers.binance.com/docs/binance-spot-api-docs/testnet/general-info)). A reset during the run shows as a failed case and is recorded.
- **Required balance:** at least 30 USDT free and no open BTCUSDT orders (P2).
- **Not tested, by design:** platform risk limits (0.5% / 2% / 10%) do not apply to this fixed-size spike, and the probe never passes through, alters or bypasses the risk service, the persistent halt or the capital floor. It is not on the trading path and must never be wired into it.

## 10. Failure handling
| Situation | Behaviour |
|---|---|
| **Timeout or connection error on a placement** | Never re-send. Query `GET /api/v3/order?origClientOrderId=…` up to 3 times over 10 s. Found: continue with the reported status. Still "Order does not exist" (`-2013`) after 10 s: treat as not placed, record, stop the run and clean up |
| **HTTP 5xx or "execution status unknown"** | Same as a timeout: status is uncertain until the query answers; never assume success or failure |
| **Duplicate submission** | Each case has one fixed client ID per run, so a duplicate is refused by the venue (T8 proves it). The script never creates a second ID for the same intent |
| **Partial fill of T1** (market order `EXPIRED` or `PARTIALLY_FILLED`) | Use the actual free-BTC delta as Q; if Q is below the notional minimum, skip to cleanup and record |
| **T2 stop triggers during the run** (market falls 0.5% within minutes) | T6 cancel then returns `PARTIALLY_FILLED`/`FILLED` or `-2011`; query the order, record the fill, sell only the remaining free delta |
| **T4 accepted (unexpected)** | Cancel it at once; record a **finding**: ADR-010 must state that our own pre-trade validation (S4-04) is the only guard |
| **T2 refused** | Skip T3, T5, T6, T8; run T7; record the error; ADR-010 is amended |
| **Clock skew** (`-1021`) | Stop before any order; fix the laptop clock; rerun from P0 |
| **Rate limit** (HTTP 429/418) | Stop; clean up; no retry inside the run |
| **Ctrl+C or crash** | `finally` runs R1 and R2; if the process dies, the owner runs `check` and cleans up in the UI |
| **Any other unexpected error** | Stop further cases; run cleanup; exit non-zero |

## 11. Evidence that the probe cannot withdraw, transfer or use margin or leverage
1. **The venue cannot do it:** Binance states that "only the `/api` endpoints are available on the Spot Test Network" (no `/sapi` wallet, withdrawal, transfer or margin endpoints) and that testnet funds "can not be transferred in/out" ([source](https://developers.binance.com/docs/binance-spot-api-docs/testnet/general-info)). Futures and margin use other hosts, which the allowlist refuses.
2. **The script cannot ask for it:** the hardened script allows only these method and path pairs, checked before every request and unit-tested: `GET /api/v3/exchangeInfo`, `GET /api/v3/ticker/price`, `GET /api/v3/account`, `GET /api/v3/openOrders`, `GET|POST|DELETE /api/v3/order`, `POST /api/v3/order/cancelReplace`. Order parameters are allowlisted per type; margin parameters such as `sideEffectType` or `isIsolated` are refused.
3. **The current code has none of it:** `grep -rniE "sapi|withdraw|margin|futures|fapi|transfer|api\.binance\.com" spikes/m19` returned no match on 10 Dec 2026 (VERIFIED). The hardening PR adds this grep as a test.
4. **The key cannot do it:** P1's key check (`tradecore.keycheck`) refuses any key that reports withdrawal, transfer, margin, futures or options permission (S1-10, PR #22).
5. **Spot only:** BTCUSDT spot, no leverage parameter exists on spot `/api/v3/order`.

## 12. Script hardening PR (prerequisite; critical, owner merges)
The current `probe` must not run. Required changes, each unit-tested with a mocked transport (no network in CI):
1. Unique client IDs `m19-<run>-<case>` (current: fixed `m19-buy`, `m19-stop-below`, which collide on a second run).
2. Sell back the free-BTC delta, not `executedQty` (current code fails if the fee is taken in BTC).
3. `finally` cleanup and `openOrders` verification (CO-8 says the script cleans up; the current code does not).
4. Stop on any unexpected error. The only tolerated refusals are the ones section 6 documents, each matched on HTTP 400, code **and** message: T4 (`-2010`, "Order would trigger immediately." or "Stop price would trigger immediately."), the repeat cancel in T6 (`-2011`, "Unknown order sent.") and optional T8 (`-2010`, "Duplicate order sent."). The same code with another message (for example insufficient balance), a 429, a 5xx or any other answer is not tolerated. A refused T2 follows its row in section 10.
5. `probe --case T1,T4,T2,T3,T6,T7`: unknown IDs refused; dependent cases refuse to run without T1; a `check` subcommand (read-only).
6. Host constant asserted against the allowlist; production hosts refused.
7. No redirects followed.
8. Method and path allowlist (section 11.2) and per-type parameter allowlist.
9. Caps: `quoteOrderQty` constant 20, BTCUSDT only, ≤ 8 placements.
10. Redacted output: status, type, side, prices, quantities, commission, error code and message, client IDs; never `orderId`, other account fields or the key. Uncertain-status rule from section 10.
11. The grep in section 11.3 as a test.

## 13. Exact procedure (owner's laptop, PowerShell, repository root, `main` up to date after the hardening PR merges)
```powershell
git switch main; git pull --ff-only
uv sync

# P0: public filters, no key in the environment
Remove-Item Env:BINANCE_TESTNET_API_KEY, Env:BINANCE_TESTNET_API_SECRET -ErrorAction SilentlyContinue
uv run python spikes/m19/stop_orders.py info > $env:TEMP\m19-info.json

# Key for this session only (typed, not saved in history or files)
$env:BINANCE_TESTNET_API_KEY = Read-Host "Testnet API key"
$env:BINANCE_TESTNET_API_SECRET = Read-Host "Testnet API secret" -MaskInput   # PowerShell 7; Windows PowerShell 5.1 has no -MaskInput

# P1: key check. Must print ACCEPTED and exit 0, otherwise stop here
uv run python -m engine.keycheck

# P2: balances and open orders (read-only)
uv run python spikes/m19/stop_orders.py check

# Approved cases only (example: the minimum set)
uv run python spikes/m19/stop_orders.py probe --case T1,T4,T2,T3,T6,T7 > $env:TEMP\m19-probe.json

# Independent final check, then clear the key
uv run python spikes/m19/stop_orders.py check
Remove-Item Env:BINANCE_TESTNET_API_KEY, Env:BINANCE_TESTNET_API_SECRET
```
Expected: `info` lists `STOP_LOSS_LIMIT` for BTCUSDT; `keycheck` prints `ACCEPTED: testnet key can read and trade spot only`; the first `check` shows ≥ 30 USDT free and no open orders; `probe` exits 0 with the section 6 results; the final `check` shows no open orders and BTC back within one `stepSize`. Exit 2 means `CLEANUP REQUIRED` (section 8, R4). The two scratch files stay in `%TEMP%` and are not committed; the owner shares the per-case table (or the redacted file) in the thread for the ADR-010 docs PR.

## 14. What the owner is asked to authorise
Reply in the thread, for example:

> **"I authorise M19 cases T1, T4, T2, T3, T6, T7 on the Binance Spot Testnet, BTCUSDT, 20 USDT, as in CO-8a, after the script-hardening PR merges."**

Add T5, T8 or T9 if wanted, or change figures. The authorisation is recorded as a decision in the register before the run. It does not authorise any other testnet experiment, the S4-10 or S4-11 order tests, live mode, production keys or real money.
