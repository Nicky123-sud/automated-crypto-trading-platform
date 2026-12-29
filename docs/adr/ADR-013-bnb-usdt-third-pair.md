# ADR-013 BNB/USDT as a third trading pair

**Status:** Approved in direction by the owner on 5 Dec 2026, 12:20 UTC ("Add also BNB"), answering O23 raised by the project alignment audit. Register A30, which amends A13. The details below are Provisional until the owner merges the PR that adds this record.

**Context.**
- A13 (Approved) limited v1 to BTC/USDT and ETH/USDT. The engine guard, the candle downloader and the order-book recorder enforced that set in code.
- The owner's alignment directive of 5 Dec 2026 lists Binance Spot with BTC/USDT, ETH/USDT and BNB/USDT. The audit reported the difference (O23); the owner then approved adding BNB.

**Decision.**
1. The approved pairs are BTC/USDT, ETH/USDT and BNB/USDT. Spot only; no leverage, margin or futures (unchanged).
2. The three code allowlists (`engine/guard/validate_config.py`, `engine/downloader/__main__.py`, `engine/recorder/session.py`) list exactly these pairs, and a test keeps them identical.
3. The dry-run Freqtrade whitelist includes BNB/USDT. The placeholder strategy still never signals, so this adds monitoring only.
4. Nothing else changes: risk limits (0.5% / 10% / 2%), dry-run only, no live trading.

**Rationale.** The owner's product definition names three pairs. BNB/USDT is a liquid Binance spot pair with public archive data on `data.binance.vision`, so the existing data path covers it with no new tooling.

**Alternatives considered.**
- Keep two pairs and add BNB only after it passes G1/G2 on its own (the audit's recommendation). Not chosen by the owner.
- Not in v1. Not chosen.

**Consequences.**
- Every Phase 3 backtest and gate (G1, G2) is run and reported per pair. A pair that fails its gate is not traded, even though it is allowed: an allowed pair is not a validated pair. A pair passes only if its own trades meet every criterion and the whole run passes too (the owner's choice, A84).
- BNB is Binance's own exchange token; its price is exposed to exchange-specific events. Exposure caps (S4-04) must count it as a separate asset, and the correlation of the three pairs must be considered when several positions are open together.
- Holding BNB on Binance can be used to pay fees at a discount. The platform must not enable "pay fees with BNB" implicitly: fee assumptions in the cost model (S3-03) stay in the quote asset unless the owner decides otherwise.
- The recorder now subscribes to three symbols, so storage per day grows by about half.
- Rollback: remove the pair from the three allowlists and the whitelist in one PR, with the owner's approval.
