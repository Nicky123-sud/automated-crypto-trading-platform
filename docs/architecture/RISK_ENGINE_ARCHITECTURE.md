# Risk engine architecture

Status: math core **Built** (Phase 1); service **Planned** (Phase 4). Decisions: ADR-003 (separate fail-closed service), ADR-007 (staged kill switch), ADR-008 (permission gate), ADR-009 (entry paths). Approved limits: 0.5% / 10% / 2% (A3–A5).

## 1. What exists today (Phase 1)

| Piece | Where | Guarantees |
|---|---|---|
| Risk limits | `config/risk.toml` | Quoted decimal strings: `risk_per_trade = "0.005"`, `max_drawdown = "0.10"`, `daily_loss_limit = "0.02"`, `max_pair_exposure = "0.30"`, `max_total_exposure = "0.60"` (A72) |
| Ceiling guard | `tradecore.config.load_risk_config` | Refuses values above the approved ceilings, floats, non-positive values, unknown keys and missing keys. Raising a ceiling needs an ADR and owner approval. |
| Money | `tradecore.money` | `to_decimal` refuses float, bool, NaN and infinity. Tick, step and minimum notional enforced. Quantities always round **down**. |
| Sizing | `tradecore.sizing` | size = equity × risk ÷ per-unit loss including fees; capped at what equity can buy; rejects below the exchange minimum. Property-tested: risk at stop ≤ budget. Known answer: 10,000 USDT equity, entry 60,000, stop 58,800 gives 0.04166 BTC and 49.992 USDT at risk. |
| No-float lint | `tradecore.nofloat` | AST check in pre-commit and CI over `libs/tradecore/src`, `engine/strategy/risk_client.py` and `engine/strategy/guards.py` (S3-01) |
| Halt state | migration 0001 | Seeded halted; `trading_app` can set but not clear (trigger) |
| Entry-path guard | `engine/guard` | `force_entry_enable` and `position_adjustment_enable` must be false (ADR-009) |
| Strategy base (S3-01) | `engine/strategy/base.py` | Every strategy inherits `TradeSignalStrategy` and only emits signals plus a `stop_price`. Final `custom_stake_amount` sizes through the risk client (0 on any error); final `confirm_trade_entry` approves the exact amount (False on any error or anything but an approved `RiskDecision`); the approved stop is stored on fill and enforced by `custom_stoploss` (backstop -10%). Runs inside the pinned Freqtrade image; tested there |
| Risk client contract (S3-01) | `engine/strategy/risk_client.py` | `EntryRequest`, `RiskDecision`, `RiskClient`. `RefuseAllRiskClient` everywhere except backtest and hyperopt; `BacktestRiskClient` sizes with `tradecore.sizing` at the `config/risk.toml` ceiling and approves only up to the sized quantity. Decimal only, no-float scanned. S4-09 replaces the implementation with the risk-service client, not the contract |
| Strategy guards (S3-01) | `engine/strategy/guards.py` | A strategy defining a base-owned callback or helper, or setting `can_short`, `position_adjustment_enable` or `use_custom_stoploss` to a risky value, fails at import. An AST import guard refuses network, process and exchange-side imports in strategy code |
| Risk service skeleton (S4-02) | `risk/` (package `riskengine`), compose service `risk` (internal network, no published port), migration 0011 | Contract v1 (`riskengine.contracts`): `POST /v1/approvals` with `account_id` (ADR-012) and Decimal strings only (a JSON number is refused). **Refuses everything** (`not_implemented`) until S4-03 to S4-06. Every invalid body, unknown symbol, sell side and pipeline error is a refusal; a decision that cannot be recorded answers 503 with a refusal body. A caller treats anything but HTTP 200 with `approve` as a refusal (S4-09). Every identified request is recorded in `risk_approvals` (RLS per account); a repeated request returns its first decision. Latency logged per decision with a millisecond histogram. Connects as `risk_login` (member of `risk_app`): no access to the ledger, users, sessions or keys; may set a halt, never clear one |
| Caller authentication (TD-17) | `risk/src/riskengine/auth.py`, `RISK_SERVICE_KEY` | Every `POST /v1/approvals` carries `X-Risk-Timestamp` (Unix seconds, within 30 s either way) and `X-Risk-Signature` (hex HMAC-SHA-256 over `METHOD\nPATH\nTIMESTAMP\n` + the exact body, keyed by `RISK_SERVICE_KEY`). Missing, malformed, wrong or stale is HTTP 401 with a `refuse` body (`unauthenticated`), counted and logged by reason only, and nothing is recorded. A replay inside the window returns the first decision; the same `request_id` with a different body is refused with `request_id_reuse` and recorded once. The service does not start without a key of at least 32 characters. `/health` and `/ready` stay open. Network position is no longer the only control. **TD-33 (#261):** with a key map (`RISK_SERVICE_KEYS_FILE`), every request also carries `X-Risk-Key-Id`, covered by the signature (`METHOD\nPATH\nTIMESTAMP\nKEY_ID\n` + body); the service maps the key id to exactly one account from its own configuration and refuses a body for another account with 403 `account_mismatch` on both endpoints; a key whose account is disabled is refused with 403 `account_disabled` (status read on every request through `risk_account_active`, 0022; unreadable is 503), in addition to the halt; answers are signed with the key of the caller, except a 401 (or 413), which the service cannot attribute and signs with the shared key, so the bot logs it as `unverified` (still no entry); rotation is per key; no fallback to the shared key. Key rotation pauses the entries of that account until both sides hold the new key (N2). SECRETS_MANAGEMENT 6.2 |
| Persistent halt, without order cancel (S4-07a) | `risk/src/riskengine/halt.py`, `api/src/tradeapi/halt/`, migration 0013 | The pipeline checks the halt **first**: an account or platform halt refuses every entry (`account_halt:L1..L3`, `platform_halt:L2`); a halt that cannot be read refuses (`halt_unknown`), never "not halted". Every change to `halt_state` goes through one internal function (`halt_apply`) that only raises a halt (L1 < L2 < L3; a repeat writes nothing) and writes `halt_state`, `risk_events` and `audit_log` in one transaction, the audit row last. `risk_app` may call `risk_halt_set` (L1 or L2, its session account only); the API calls `account_emergency_stop` (account owner, own account), `platform_emergency_stop` and `platform_clear_halt` (platform owner, incident report of 20 to 4000 characters), each behind a hardware-key step-up bound to the payload. The clear runs as the role that owns `halt_state`; `trading_app`, `risk_app` and `api_app` cannot clear. S4-12 Part A records every reconciliation run (`reconciliation_runs`, migration 0019); the risk service refuses entries until the account has a fresh successful one (section 3, step 1a). Cancelling open entry orders on L2 is S4-07b (`engine/execution/halt_cancel.py`): when the account or the platform is halted at L2 or L3, every live buy entry of that account is cancelled through the S4-10 client (lookup first; a protective stop, an order list or an unknown type is refused with no DELETE); exits (sells) are never touched; each cancelled order takes its new state from the exchange answer, so a second pass sends nothing; a failed cancel, or an order still open afterwards, leaves the halt in force with a critical `risk_events` row; an order done on the exchange but not recordable now is a warning, retried by the next pass; one order's failure never stops the pass; one `audit_log` row per pass with the counts and the source label. The halt watcher that calls it on each L2 is wired with S4-12 Part B. Exits are not refused by the halt (contract v1 has no sell side yet) |
| Equity, start-of-day snapshot and capital floor (S4-03) | `risk/src/riskengine/{equity,capital,snapshots}.py`, `api/src/tradeapi/capital/`, migration 0015 | Equity = free + locked USDT + held base quantity x the **best bid**, Decimal only; a missing, stale (> 30 s), future or non-positive mark makes equity unknown. `take_snapshot` records a `periodic` row and, the first time each UTC day (A44: reset 00:00 UTC; naive times refused), the `start_of_day` row; unknown equity records nothing. C0 per account is set **once** by the platform owner (`step_up("capital.starting.set")`, audited); the floor starts at C0 x 0.90 and **never decreases** (code and the `capital_floor_guard` trigger). The ratchet (A45) is off by default; the platform owner enables it (`step_up("capital.ratchet.set")`, 0 < fraction <= 0.10, audited); `capital_observe` then raises the floor to high water x (1 - fraction), never down. After the halt, the pipeline refuses `capital_unknown`, `no_starting_capital`, `equity_unknown` (no periodic snapshot in the last 90 s) or `capital_floor_breached` (equity at or below the effective floor); everything else is still `not_implemented` until S4-04. Balances come from a read-only testnet key on the owner's machine, never in CI: the balance reader is not built yet (tests use fixtures), so in practice equity is unknown and every entry is refused |
| Daily loss limit and L1 pause (S4-05) | `risk/src/riskengine/daily_loss.py`, migration 0016 | Right after the halt check. `daily_loss = (start-of-day equity − equity) / start-of-day equity`, Decimal; at ≥ 2% (`DAILY_LOSS_LIMIT`, tested equal to the approved ceiling) the account pauses new entries for the rest of the UTC day (`daily_loss_pauses`, one row per account and day, written only by `daily_loss_pause_set` with a critical `risk_events` row and an audit row). Unknown equity counts as breached and pauses too (ticket decision 2); an unreadable state refuses without a pause. The pause ends by itself at the next 00:00 UTC (A44); the next decision records that it ended (`daily_loss_pause_expire`, database clock, so the service can never end today's pause; info event and audit row). It survives a restart (it is read from the database on every decision). **Start of day:** the loss is computed only from a start-of-day snapshot taken within `START_OF_DAY_TOLERANCE` (Provisional: 5 minutes) after 00:00 UTC; missing or later refuses every entry with `start_of_day_unknown` until the next day's valid snapshot; the lateness is stored with the snapshot (`equity_snapshots.lateness`). The pause never touches `halt_state`, and exits do not ask for an approval (contract v1), so exits stay possible |

## 2. Request flow (Phase 4)

```mermaid
sequenceDiagram
  participant S as Strategy (signal)
  participant B as Strategy base (confirm_trade_entry)
  participant R as Risk service
  participant F as Freqtrade
  participant X as Exchange (testnet)
  S->>B: entry signal + stop
  B->>B: halt? ML veto? (fail closed)
  B->>R: ApprovalRequest (1 s timeout)
  R->>R: halt → gate → stop check → sizing → caps → filters → client ID
  R-->>B: approve(qty, client_order_id) | refuse(reasons)
  B-->>F: True / False (any error → False)
  F->>X: order with client_order_id
  X-->>F: fill
  F->>X: stop_loss_limit (exchange-side)
  Note over R,X: reconciler: start, every 60 s, every fill
```

Which record wins is decided in [ADR-011](../adr/ADR-011-source-of-truth.md) (Provisional, A41): the exchange is authoritative per account (R1); `orders`, `fills` and `capital_ledger` record intent and reconcile to it (R2); Freqtrade's database is never read for risk, ledger or kill-switch decisions (R3); an unexplained difference is L2 for that account only, and an unreachable exchange is stale data (L1), never "no difference" (R5).

### 2.0 The reconciler (S4-12 Part A, #70)

`engine/reconcile/`: per account (R1), on start, every 60 seconds and at once on a fill event (`Schedule`, R4). Under the S4-10 account lock it first applies each live order's exchange state (`engine.execution.follow.reconcile`, moved unchanged out of `lifecycle` so the reconciler never imports the one placing module, A0/ADR-014), then reads open orders, trades, balances and `LOT_SIZE` step sizes (read-only calls) and classifies (`engine.reconcile.classify`, Decimal only):

| Difference | Explained (recorded) | Unexplained (L2 for that account) |
|---|---|---|
| Open exchange order | ours | a client order id we never issued (`unknown_order`) |
| Our live order not open on the exchange | younger than 10 s (`in_flight_order`) | 10 s or older (`missing_order`) |
| Exchange trade | recorded, or ours and younger than 10 s (`in_flight_fill`) | of an order we do not know (`fill_without_order`); ours, unrecorded, 10 s or older (`unrecorded_fill`) |
| Balance (BTC, ETH, BNB, USDT) against the previous confirmed balance plus recorded fills | within one `stepSize` (base) or `10^-8` (USDT) (`balance_rounding`); larger while a trade touching the asset is in flight (`balance_in_flight`) | anything larger (`balance_difference`) |

A run that cannot read the exchange is `stale` (R5c). The first run confirms balances and compares none.

**Fills during a run (#309 review R-1).** The exchange is read balances first, then each pair's open orders and trades, so a fill after the balance read shows in the trade lists as in flight. Each run records `fills_through`, the highest `fills.id` it counted; the next run counts fills by id after it, never by time, and takes its baseline only from a run with no in-flight (or unconfirmed) difference. An order missing from the open list that has a trade in this run's list is in flight. A pass that finds an unexplained difference waits out the 10 s in-flight window and reads everything again under the same account lock; only a difference present in both passes is recorded unexplained (L2); one that appeared during the wait is recorded `unconfirmed_<kind>` (explained) and checked by the next run. Nothing starts the `Schedule` or calls `on_fill()` yet: S4-12 Part B wires it (with the owner-authorised induced-difference testnet run); until then every entry stays `reconciliation_pending` (fail closed). A deposit, withdrawal or a testnet balance reset outside the platform is therefore unexplained and halts the account (the safe failure, ADR-011). Freqtrade's database is never read (R3, tested). Records carry kinds, pairs or assets and Decimal strings only, never an order or key identifier. `v_order_trace` traces an order to its approval, signal, strategy configuration version and model version (NULL); it is `security_invoker` (the reader's rights and row-level security apply), never outputs `client_order_id`, `source_id`, `exchange_order_id` or `trade_id`, and is granted to no application role yet (its join on `client_order_id` would need that column granted to the reader).

### 2.1 The engine side (S4-09, #67; TD-21, #217)

- `custom_stake_amount` (dry-run, with `TRADEPLAT_RISK_URL`, `RISK_SERVICE_KEY`, `TRADEPLAT_ACCOUNT_ID` and `TRADEPLAT_CONFIG_VERSION` set) sends one signed `POST /v1/approvals` through `engine/strategy/risk_http.HttpRiskClient` (standard library only, 1 s timeout). Only a 200 `approve` with a positive Decimal-string quantity, a canonical `approval_id` and a Binance-safe `client_order_id` is an approval; the stake is `quantity x entry price x 0.9999`. Prices are sent at 8 places, the entry rounded up and the stop down, so rounding can only shrink the size. Anything missing keeps `RefuseAllRiskClient`.
- `confirm_trade_entry` uses that approval **once**, within `APPROVAL_TTL_SECONDS` (Provisional 10 s; may only be lowered), for an amount no larger than its quantity, and then, as its last step, reads the halt through the signed `POST /v1/halt-check` (A1.3 option A, approved by the owner, 14 Dec 2026 13:11 UTC, with seven requirements: reuse `read_halt`; never modify halt state; verify authenticity and freshness; an unavailable, invalid or unverifiable answer rejects the entry; the late check in `confirm_trade_entry`; no duplicate approval rows; the risk service stays the only halt authority. Options B and C were rejected). Only a verified 200 `{"halted": false, "reasons": []}` lets the entry go.
- Refusal words the engine logs (`entry_refused stage=... reason=...`): `no_signal_time`, `invalid_price`, `risk_unreachable`, `risk_status_not_200`, `risk_answer_malformed`, `risk_refused`, `risk_answer_unverified`, `approval_incomplete`, `approval_missing`, `approval_stale`, `above_approved_quantity`, `halted_before_send`, `halt_unknown`.
- **Answer authentication (F1; contract v1, additive header).** Every answer of `/v1/approvals` and `/v1/halt-check`, refusals and errors included, carries `X-Risk-Response-Signature`: hex HMAC-SHA-256 with the service's **current** key over `"RESPONSE\n" + PATH + "\n" + <the request's X-Risk-Signature as received, empty if absent> + "\n" + body`. The request signature covers the timestamp and the body (an approval carries a fresh `request_id`), so an answer is bound to one request: the client compares with `hmac.compare_digest` and refuses an answer that is unsigned, signed with another key, changed, taken from another request or path (`risk_answer_unverified` for an approval, `halt_unknown` for the halt check). Callers that ignore the header see no change. Two halt checks for the same account in the same second have the same request signature, so an answer can be replayed only within that second. During a TD-20 rotation, a caller still on the previous key cannot verify answers (signed with the current key) and refuses every entry until it moves to the new key: fail closed.
- **Transport (F2).** The client's opener is `urllib.request.build_opener(ProxyHandler({}), _NoRedirect)`: `HTTP_PROXY`, `HTTPS_PROXY` and `ALL_PROXY` are ignored and a redirect is refused, so a request reaches the configured `TRADEPLAT_RISK_URL` or nothing.
- **Import boundary (G1).** `engine/strategy/base.py` imports `risk_http` only inside `_http_risk_client`, never at module level, and the S3-01 import guard lets a strategy import from `engine.strategy.base` only its public names (`TradeSignalStrategy`, `DEFAULT_FEE_RATE`, `EXIT_STOP_MISSING`, `RISK_CONFIG_ENV`).
- **Compose (dry-run only).** The `freqtrade` service gets `RISK_SERVICE_KEY`, `TRADEPLAT_RISK_URL=http://risk:8100`, `TRADEPLAT_ACCOUNT_ID` and `TRADEPLAT_CONFIG_VERSION`; the key goes to `risk` and `freqtrade` only (a CI stack step checks every service, profiles included). Any of them empty keeps `RefuseAllRiskClient`. One shared key is acceptable only while one account trades: TD-33 (#261) brings per-account keys before a second account or any deployment.
- `order_filled` stores `approval_id` and `client_order_id` on the trade (NFR-06). Exits and stops never call the service.
- `POST /v1/halt-check`: body `{"account_id": "<canonical uuid>", "request_id": "<canonical non-nil uuid>"}` (TD-36, #267: a fresh uuid4 per check; any other shape, the old `{"account_id"}` alone included, is `invalid_request` / `malformed_body`; every 200 answer echoes `request_id` inside the signed body, and the bot refuses an answer that does not echo its own id as `halt_unknown`; the service stores nothing), signed like an approval (TD-17 headers and window; the TD-18 body limit before the signature). 200 `{"halted": false, "reasons": []}`; 200 `{"halted": true, "reasons": ["platform_halt:L2", "account_halt:L1"]}` (fixed words and the level only); 503 `{"halted": true, "reasons": ["halt_unknown"]}` when unreadable; 401 `unauthenticated`, 400 `invalid_request`, 413 `body_too_large`, each `halted: true`. Read-only: it records nothing and never approves.
- Until the S4-06 thresholds are approved, the real service still refuses every entry (each gate check's own reason), so no dry-run entry is made.

### 2.2 The practice account's books (S4-21, ADR-017)
For an account labelled `simulated`, `riskengine.practice` supplies balances, exposure and prices. The bot reports each fill to `POST /v1/practice/fills` and its complete list of open orders to `POST /v1/practice/orders` (S4-22), and each exit order that closed unfilled to `POST /v1/practice/closed-orders` (TD-51); `engine/practicefeed` writes prices, equity snapshots and a reconciliation run. Nothing here reads Freqtrade's database. Run the whole loop with `risk/e2e/practice_run.py`.

The strategy base rounds a stop down to the pair's price tick before it asks. Without that, the exchange-filter check refused almost every computed stop as `price_off_tick`.

## 3. Pipeline order inside the risk service

Each step can only refuse. The first refusal ends the request, and the reason is recorded.

1. **Halt.** Any persistent halt (L2 or L3) or L1 pause refuses.
1a. **Reconciliation (S4-12 Part A, ADR-011 R4, R5c).** Right after the halt: refused unless the account has a successful reconciliation (`clean` or `explained`) since its latest start run (`reconciliation_pending`), no more than 120 seconds old by the database clock (`reconciliation_stale`), and a latest run that is not `unexplained` (`reconciliation_unexplained`; its L2 halt normally refuses first). State that cannot be read refuses (`reconciliation_unknown`). `decide_safely` requires the state as an argument; it only adds refusals.
2. **Trade-permission gate** (ADR-008), 8 conditions: validated strategy with an approved config; strategy not in its own pause; regime validated; volatility in band; spread and depth; fresh data and healthy exchange; no ML drift; edge ≥ 1.5 × round-trip cost.
3. **Stop validation.** The stop is present, below entry, and its distance is within the allowed band.
4. **Sizing** at `risk_per_trade` (≤ 0.5%) of current equity.
5. **Exposure caps**: 30% of equity per pair, 60% in total (A72, ADR-016). Refused, never shrunk to fit.
6. **Exchange filters.**
7. **Deterministic client order ID**, persisted with the approval.

**As built (S4-04 Part A, #62).** Inside the service the order is halt (S4-07a), the day (S4-05), capital (S4-03), then steps 2 to 7 (`riskengine/checks/`). The gate runs after S4-05 and S4-03 so their refusals stay visible; because each step only refuses, the order decides which reason is reported, never whether a request passes. Every step reads typed `Decimal` inputs (`riskengine.checks.PreTrade`); a missing input refuses at the first step that needs it. Refusal strings, exactly:

| Step | Refusal | When |
|---|---|---|
| 2 Gate | Every failing reason of the eight checks, for example `strategy_pause_not_configured`, `regime_not_validated_rule_proposed`, `spread_too_wide`, `<check>_input_unavailable`, `<check>_error`, `permission_gate_config_unreadable` | S4-06 Part A (`riskengine.gate`): each check independent; an exception refuses with `<check>_error`. **No threshold is set**: `config/permission_gate.toml` lists the keys, unapproved and empty, so every check needing one refuses `<check>_not_configured`; no market input is wired yet (`<check>_input_unavailable`); ML drift passes while no model ships. Every gate refusal is recorded in `risk_events` (info: strategy, pair, every reason) and served by `GET /api/v1/not-trading-because`. The test flag `gate_stub_pass` (tests only; production never sets it) skips the gate so tests reach the later checks |
| 3 Stop | `stop_not_below_entry`, `stop_bounds_not_configured`, `stop_too_close`, `stop_too_far` | Stop at or above entry; no bounds; distance `(entry − stop) / entry` below the minimum or above the maximum (inclusive bounds) |
| 4 Sizing | `risk_config_unknown`, `exchange_filters_unknown`, `size_zero_after_rounding`, `below_exchange_minimum` | `tradecore.sizing` at `risk_per_trade` (≤ 0.005, refused above at construction) with fees (never below the 0.001 floor); risk at the stop includes fees |
| 5 Exposure | `exposure_caps_not_configured`, `exposure_unknown`, `exposure_cap_pair`, `exposure_cap_total` | S4-04 Part B (A72, ADR-016): 30% of equity per pair, 60% in total, for `simulated` and `testnet` accounts only (`riskengine.limits`, from `config/risk.toml`); any other account has no caps and is refused. Open notional (positions plus pending entries) plus the new notional against `cap × equity` |
| 6 Filters | `price_off_tick`, `quantity_off_step`, `below_exchange_minimum` | Entry or stop off the tick; quantity off the step; below the minimum quantity or notional (never rounded up) |
| 7 Client id | none | `base32(sha256("approval\|<account>\|<request>"))[:32]`, the S4-10 scheme |

Production builds `PreTrade` from `config/risk.toml` (risk per trade and, for simulated and testnet accounts, the caps); a missing or invalid file configures nothing. The service still refuses every entry at the gate with each check's reason (S4-06 Part A). Property tests (10,000 examples each) show approved risk ≤ 0.005 × equity including fees, and no approval when equity is unknown, the floor or the day refuses, or caps are not configured.

## 4. Limits and responses (ADR-007)

| Level | Trigger | Response | Clear |
|---|---|---|---|
| L1 | Daily loss ≥ 2% of start-of-day equity; data older than 30 s; exchange error burst; gate fails | No new entries; exits and stops continue | Automatic when the condition clears (daily: next reset, O12) |
| L2 | Emergency stop; watchdog anomaly; engine silent 2 min; unexplained order or balance | Persistent halt; cancel open entry orders; keep stops | Owner with hardware key, plus an incident report |
| L3 | Equity ≤ floor (C0 × 0.90) or Owner Flatten | Persistent halt plus the exit ladder, then the O4 rule (testnet default A) | Owner only, after an incident report |

**The floor is a trigger, not a guaranteed maximum loss.** A fast market, a gap or an exchange outage can produce a larger loss.

## 5. Fail-closed rules
- Risk service unreachable, slow (> 1 s), erroring or returning malformed data: the entry is refused (S4-09).
- Equity unknown (stale marks, exchange unreachable): entries refused, daily limit treated as breached.
- Not reconciled (S4-12): no successful run since the latest start, none within 120 seconds, or the latest run unexplained: entries refused. An exchange the reconciler cannot read is a **stale** run (no balance confirmed, a `risk_events` warning, entries paused; never "no difference" and never L2 on silence alone). An unexplained difference raises L2 for that account only, in the same transaction as the run's record.
- C0 not configured: everything refused.
- Profit-split ratio unset (O1): no sweep instruction.
- ML unavailable or drifted: the entry is vetoed or the gate fails.
- **Exits are never blocked** by any of the above.

**Caller contract (TD-17; S4-09 implements it).** The caller signs every approval request with `RISK_SERVICE_KEY` (`riskengine.auth.signed_headers`) and sends the exact bytes it signed. Only HTTP 200 with `"decision": "approve"` and a valid `approval_id` counts as an approval. Everything else is a refusal: 401 (`unauthenticated`), 413 (`body_too_large`, TD-18: the body is refused before it is read past 16 KiB, ahead of the signature check), 503, any other status, a malformed body, `request_id_reuse`, or a timeout. **A refusal never carries an `approval_id`** (TD-19): only an `approve` answer does, so a caller can never act on an id from a refusal. During a key rotation the service also accepts the previous key (TD-20). A retry reuses the same `request_id` with the same body and gets the first decision; a new decision needs a new `request_id`. Every answer carries `X-Risk-Response-Signature` (S4-09 F1, section 2.1); a caller refuses an answer whose signature does not verify.

**Accepted notations (TD-30, #245).** The request is accepted only in its documented forms. Everything else is answered `invalid_request` with the field's `invalid:<name>` reason, before any check runs:
- **Money** (`entry_price`, `stop_price`): a plain ASCII decimal (`0` or a non-zero digit first, at most 20 integer and 18 fractional digits) greater than zero, such as `0.5` or `3100.050`. No sign, exponent, whitespace, non-ASCII digit or superfluous leading zero.
- **`signal_ts`**: an ISO-8601 string `YYYY-MM-DDTHH:MM:SS[.ffffff]` ending in `Z` or `±HH:MM`. A JSON number or a numeric string is refused.
- **`request_id`, `account_id`**: canonical lower-case hyphenated UUID strings, never the nil UUID. An id in another notation names no row, so such a refusal is not recorded.
- **Duplicate keys**: a body with a repeated key at any depth is `malformed_body`.

**Accepted notations (TD-30, #245).** The request is accepted only in its documented forms. Everything else is answered `invalid_request` with the field's `invalid:<name>` reason, before any check runs:
- **Money** (`entry_price`, `stop_price`): a plain ASCII decimal (`0` or a non-zero digit first, at most 20 integer and 18 fractional digits) greater than zero, such as `0.5` or `3100.050`. No sign, exponent, whitespace, non-ASCII digit or superfluous leading zero.
- **`signal_ts`**: an ISO-8601 string `YYYY-MM-DDTHH:MM:SS[.ffffff]` ending in `Z` or `±HH:MM`. A JSON number or a numeric string is refused.
- **`request_id`, `account_id`**: canonical lower-case hyphenated UUID strings, never the nil UUID. An id in another notation names no row, so such a refusal is not recorded.
- **Duplicate keys**: a body with a repeated key at any depth is `malformed_body`.

## 6. Independence
- Separate process and database role (`risk_app`). It holds no trade key.
- Strategies cannot override the callback (enforced at class creation) and cannot import network or exchange modules (test).
- ML can only veto a signal before the request. Its score is logged but never read by the decision (S5-07 structural test).
- The watchdog independently checks that every exchange order has an approval record (S6-06).
- Residual risk (ADR-003): strategy code shares a process with the trade key. Mitigations: code review, the import guard, and the watchdog check.

## 7. Coverage
At least 80% on risk code, with a 95% target on financial calculations. `tradecore` is gated at 95% in CI today.
