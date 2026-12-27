# Exchange integration

Development exchange: **Binance spot testnet and public data** (P1, Provisional). Final exchange: **Open** (O2: must serve Kenya, support sub-accounts and IP-locked keys; cancel-only preferred). Spot only (A17). Pairs BTC/USDT and ETH/USDT only (A13).

## 1. Endpoints in use

| Purpose | Host | Auth | Used by | State |
|---|---|---|---|---|
| Historical candles | `data.binance.vision` monthly kline archives plus `.CHECKSUM` | None | `engine/downloader` | **Built** (S1-08) |
| Order books and trades | `wss://data-stream.binance.vision` (`@depth@100ms`, `@aggTrade`) and one public REST depth snapshot per resync | None | `engine/recorder` | PR #26 (S1-09) |
| Closed candles, kept current | `https://data-api.binance.vision` `/api/v3/klines` and `/api/v3/time` (the exchange's clock decides what is closed) | None | `engine/marketdata` | **Built** (S3-15); compose profile `marketdata`, off by default |
| Key permission check (testnet) | `testnet.binance.vision` `/api/v3/account` | Owner's testnet key, environment only | `engine/keycheck` | **Built** (S1-10); owner run outstanding |
| Key permission check (production) | `/sapi/v1/account/apiRestrictions` | Production key: **never** used before Phase 8 | `tradecore.keycheck` adapter | Adapter built and tested on fixtures only |
| Stop order behaviour | testnet `/api/v3/exchangeInfo`, order endpoints | Owner's testnet key | `spikes/m19` | `info` and `probe` not yet run (HTTP 451 to CI; needs the owner's machine) |
| Live tickers | `wss://data-stream.binance.vision` `@bookTicker` (best bid and ask; **no event time**) and `@miniTicker` (last price and event time `E`), for BTC/USDT, ETH/USDT and BNB/USDT only | None | `engine/marketfeed` into Redis; `GET /api/v1/ws/prices` relays to signed-in browsers | **Built** (S2-07); compose profile `marketfeed` |
| Orders (testnet) | `testnet.binance.vision` `/api/v3/order` (GET by `origClientOrderId`, POST, DELETE), `/api/v3/order/amend/keepPriority`, `/api/v3/myTrades` | Owner's testnet key, environment only, keycheck first | `engine/execution` (our own orders); Freqtrade (observed) | **Built** (S4-10, PR to follow); testnet runs need the owner's authorisation (A21) |

**Geo-restriction.** The Binance spot testnet answered HTTP 451 to a GitHub-hosted runner (run 47005494689). Every testnet step runs on the owner's machine. Exchange keys are never stored in GitHub Actions secrets.

## 2. Key permission policy (`tradecore.keycheck`)
Accept only **read plus spot trade**. Refuse:
- withdrawal;
- internal or universal transfer;
- margin, futures, options and portfolio margin;
- any missing or non-boolean field.

Production keys must also be IP-restricted. All 1,024 flag combinations are tested.

## 3. Orders and idempotency (Phase 4)
- Deterministic `client_order_id` (≤ 36 characters, Binance character set), derived from the source event and attempt scope.
- Before any retry: look up by `origClientOrderId`; re-send only if confirmed absent.
- Partial fills are tracked per fill. Cancels are idempotent.
- Rate limits: honour weight headers and `Retry-After`; exponential backoff with jitter; a circuit breaker raises L1.
- The production host is refused by config validation until Phase 8.

**Built (S4-10, `engine/execution`).**
- **Ids:** `client_order_id = base32(sha256(namespace|source_id|attempt_scope))[:32]` (`order_ids.py`). The parts may not contain `|`, so the joined text is unambiguous.
- **Place at most once (TD-50, #364):** `TestnetClient.place` looks the client id up first and sends only when the exchange confirms the order is absent (`-2013`). One call sends **at most once**: after a send without a definitive answer it only looks the order up, and if that does not find it, the outcome is unknown and is left to reconcile. `lifecycle.submit` sends only an order it recorded itself in that same call: asked again for one still `new` it raises `OutcomeUnknownError`, and for one in any other state it returns the stored id and sends nothing.
- **Lifecycle:** `lifecycle.submit` records the order as `new` and commits **before** the send. `lifecycle.reconcile` runs at start and on schedule. An order found on the exchange has its state and fills applied. **`reconcile` never places an order** (R1, #219). One still `new`, confirmed absent and old enough (see TD-50 below) moves to `expired` ("not placed before restart; not re-sent"); the caller decides again through the risk service, so an old intent can never bypass a halt set during an outage. One that was submitted and is now absent is reported, never re-sent.
- **No false "rejected" (R2):** once a send went out without a definitive answer, a later definitive refusal (other than "does not exist" on the lookup) raises `OutcomeUnknownError`, so the row stays `new` for reconcile.
- **No redirects (R3):** `engine/execution` and `engine/keycheck` use an opener without redirect-following; a 3xx is a definitive refusal, and the key header never reaches another host.
- **Breaker (R4):** an open breaker raises `OutcomeUnknownError` from place, lookup, amend and fills, which submit and reconcile handle (reconcile rolls back and goes on to the next order). A cancel bypasses the cool-down, because it reduces exposure.
- **submit and reconcile never race (R5):** both hold one session-level PostgreSQL advisory lock per account (`lifecycle.account_lock`; keys `(5410, first 32 bits of SHA-256 of the account id)`). `submit` holds it from before the insert until after its last commit, `reconcile` for its whole pass. A reconcile that starts while a send is in progress therefore waits, then finds the order that send placed; it can never expire a `new` row that is still being sent. The lock belongs to the database session, so a crashed process releases it when its connection closes; if a session's transaction has failed, the connection is invalidated, which also releases it. Two submits for one account run one after the other. Tested with two committed sessions and a send held open (`db/tests/test_order_lifecycle.py`, `test_r5_*`).
- **A0 boundary (ADR-014, A60; #219):** Freqtrade is the only order placer. `engine/tests/test_order_boundary.py` scans the import graph of every first-party module and fails if anything under `risk/`, `api/`, `engine/strategy`, `engine/marketfeed`, `engine/recorder`, `engine/user_data`, `engine/guard`, or any service entry point (`__main__` modules, the API and risk-service apps) can reach a module that calls `place` or `amend_quantity` or names the order endpoint itself. The only such module outside the tests is `engine.execution.lifecycle`, and only tests import it. `TestnetClient.cancel` is for entry orders: it looks the order up first and sends a DELETE only for a plain `LIMIT`, `LIMIT_MAKER` or `MARKET` order outside any order list. A protective stop (`STOP_LOSS`, `STOP_LOSS_LIMIT`), an order-list (OCO) leg, an unknown or missing type, an absent order or an unanswered lookup is refused with no DELETE.
- **Absent does not mean never sent (TD-50):** a lookup right after a timed-out send can answer "does not exist" (`-2013`) while the order is still on its way. So nothing is sent again, and `reconcile` moves a `new` row to `expired` only when it is older than `follow.UNPLACED_AFTER` (120 s: no send starts later than 60 s after the call began, and the exchange refuses a request older than its receive window). A younger one counts as `unknown` and is looked up again. That the exchange honours the window is INFERRED from its documentation, not yet tested against the testnet.
- **States and fills:** `states.py` and migration 0017 enforce the same machine. A fill is recorded once per trade id.
- **Rate limits:** `Retry-After` is honoured (capped at 5 minutes). At 80% of the 6,000 request weight a minute, the client waits for the next minute. Backoff is exponential with full jitter. After 5 failures in a row, the circuit breaker emits one L1 `exchange_errors` event and refuses calls for 30 s, then lets one trial call through.
- **Transport:** the standard library `urllib`, like `engine/keycheck`. There is no CCXT and no new dependency: five endpoints are needed, and owning the transport keeps the retry rules exact and testable. The host allowlist holds `testnet.binance.vision` alone; it is checked on every request and in config validation, with no flag to change it. Errors carry only the exception type or the exchange's code and message, never the signed URL.

## 4. Exchange-side stops (ADR-010)
- Binance spot supports only `stop_loss_limit` for Freqtrade's `stoploss_on_exchange`. A resting stop locks the coins it would sell (`stoploss_blocks_assets`).
- The limit is set below the stop by a configured gap. A gap through the limit can leave the stop unfilled; the watchdog and the daily limit are the mitigations.
- OCO is not supported in Freqtrade 2026.11 for Binance.

## 5. Freqtrade entry paths (ADR-009)
Entry orders are created only in `FreqtradeBot.execute_entry`. Of its four callers:
- the strategy signal runs `confirm_trade_entry`;
- force entry for a new trade runs it, but force entry is disabled;
- force entry on an open trade does not, and is disabled;
- position adjustment does not, and is disabled;
- entry order replacement does not, and is not allowed in our strategy base (S3-01).

Freqtrade **fails open** when the callback raises, so our callback catches every exception (S4-09). The CI `stack` job re-runs the trace on every PR.

**Entry path with the risk service (S4-09).** Signal, then `custom_stake_amount` (a signed approval; the stake comes only from its quantity), then `confirm_trade_entry` (the approval used once, within its TTL, then the halt re-check) and only then Freqtrade's own order call. Freqtrade stays the only order placer (ADR-014); the engine never sends an entry itself. Exits never wait on the risk service.

## 6. Precision and fees
- Tick size, step size and minimum notional come from `exchangeInfo` and are applied by `tradecore.money` (quantities round down).
- Backtest fills (S3-02) use the same `SymbolRules`: quantities down to the step; buy prices up and sell prices down to the tick (against the trader); intents below the minimum quantity or notional are rejected and reported.
- Fees come from a versioned tier table (`backtest/fees/binance_spot_v1.toml`, S3-03): Binance public spot base tier, maker 0.1% and taker 0.1% of notional (source and date checked in the file), no BNB discount and no VIP tier. They are Provisional until O2. The table is read with `parse_float=Decimal`; an unknown version is refused.

## 7. Reconnection and stale data
- Recorder and feed: capped exponential backoff, every reconnect logged, a forced resync on a sequence gap or crossed book.
- Prices older than 30 s are stale and trigger L1 (Phase 4).
- Live prices (S2-07): `exchange_ts` is the latest miniTicker `E` (verified on recorded frames: bookTicker carries no event time). The API relay, not the publisher, sets `stale: true` when `now - exchange_ts > 30 s`, and sends a heartbeat per pair every 5 s from `prices:last:<SYMBOL>`, so a dead feed shows stale within 31 s rather than silence. Redis unreachable: the relay sends `unavailable`, never an old price without its flag. Prices stay the exchange's strings (no-float check covers `engine/marketfeed` and `tradeapi/market`). Reconnects: 1 s to 60 s, jittered, logged with a reason class only (no host or address). CI uses recorded frames (`engine/tests/fixtures/marketfeed_frames.jsonl`); a 24-hour run is local evidence on the owner's machine.
