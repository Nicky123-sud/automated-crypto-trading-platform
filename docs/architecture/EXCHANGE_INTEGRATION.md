# Exchange integration

Development exchange: **Binance spot testnet and public data** (P1, Provisional). Final exchange: **Open** (O2: must serve Kenya, support sub-accounts and IP-locked keys; cancel-only preferred). Spot only (A17). Pairs BTC/USDT and ETH/USDT only (A13).

## 1. Endpoints in use

| Purpose | Host | Auth | Used by | State |
|---|---|---|---|---|
| Historical candles | `data.binance.vision` monthly kline archives plus `.CHECKSUM` | None | `engine/downloader` | **Built** (S1-08) |
| Order books and trades | `wss://data-stream.binance.vision` (`@depth@100ms`, `@aggTrade`) and one public REST depth snapshot per resync | None | `engine/recorder` | PR #26 (S1-09) |
| Key permission check (testnet) | `testnet.binance.vision` `/api/v3/account` | Owner's testnet key, environment only | `engine/keycheck` | **Built** (S1-10); owner run outstanding |
| Key permission check (production) | `/sapi/v1/account/apiRestrictions` | Production key: **never** used before Phase 8 | `tradecore.keycheck` adapter | Adapter built and tested on fixtures only |
| Stop order behaviour | testnet `/api/v3/exchangeInfo`, order endpoints | Owner's testnet key | `spikes/m19` | `info` and `probe` not yet run (HTTP 451 to CI; needs the owner's machine) |
| Live tickers | `wss://data-stream.binance.vision` `@bookTicker` (best bid and ask; **no event time**) and `@miniTicker` (last price and event time `E`), for BTC/USDT, ETH/USDT and BNB/USDT only | None | `engine/marketfeed` into Redis; `GET /api/v1/ws/prices` relays to signed-in browsers | **Built** (S2-07); compose profile `marketfeed` |
| Orders (testnet) | testnet REST | Owner's testnet key | Freqtrade; `engine/execution` | Planned (Phase 4) |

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
