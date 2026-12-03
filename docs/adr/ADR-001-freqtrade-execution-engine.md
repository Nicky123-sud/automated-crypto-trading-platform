# ADR-001 Freqtrade as the execution engine

**Status:** Provisional, 2 Dec 2026. Decision register P3.

**Context.** The SDLC document (1 Nov 2026) chose Freqtrade for exchange connectivity, order handling, dry-run and backtesting. Our strategies are candle-based, and NFR-02 allows 2 seconds from signal to order.

**Decision.** Use one pinned Freqtrade release, in dry-run only until Gate G3. Disable force-entry. Strategies only emit signals; every entry passes the risk engine (ADR-003).

**Rationale.** It is mature, open-source and supports our exchanges through CCXT, with dry-run, backtesting, Telegram control and FreqAI built in. Writing our own exchange layer would add the riskiest code to the project for no benefit at our trading speed.

**Alternatives considered.**
- *Own engine on CCXT:* full control, but months of fragile order-handling code. Rejected for v1.
- *Hummingbot:* strong for market making and multiple resting orders, heavier than we need, and weaker backtesting for candle strategies. Kept as the option for a later grid strategy.
- *NautilusTrader:* realistic order-book backtesting and live trading in one engine, but a steeper learning curve and a larger rewrite. Kept as the upgrade path (ADR-005).

**Consequences.** Fast start with tested exchange code. Freqtrade supports one open entry and one open exit order per trade ([issue 10074](https://github.com/freqtrade/freqtrade/issues/10074)), and its backtester sees only candles. GPL-3.0 places no obligation on private personal use. Sprint 1 spike M18 must confirm that every entry path reaches the risk callback.
