# ADR-004 Watchdog authority, per exchange

**Status:** Provisional, 2 Dec 2026. Register P6; final exchange choice is O2.

**Context.** You asked whether a key can cancel orders without being able to create them. I checked on 2 Dec 2026: Kraken lists "Create & Modify Orders" and "Cancel/Close Orders" as separate permissions ([Kraken](https://docs.kraken.com/exchange/guides/rest/api-keys.md)). Binance offers only "Enable reading" (GET only) or "Enable Spot & Margin Trading" ([Binance](https://www.binance.com/en/academy/articles/what-are-api-keys-and-security-types)). Bybit has one "SpotTrade" permission ([Bybit](https://bybit-exchange.github.io/docs/v5/user/modify-sub-apikey)), and OKX has Read, Trade and Withdraw ([OKX](https://www.okx.com/en-eu/help/api-faq)).

**Decision.** On Binance, Bybit or OKX the watchdog gets a read-only key and no exchange cancel authority. It halts through our own systems: the persistent halt flag, the engine's stop endpoint, and as a last resort a narrowly scoped AWS command that stops the engine containers. Then it alerts you to cancel in the exchange app. On Kraken it may hold a cancel-only key and cancel specific entry orders by ID.

**Rationale.** You asked that restricted authority be real, not assumed. A read-only key is the only restriction those three exchanges enforce.

**Alternatives considered.**
- *Watchdog with a full trading key and cancel-only code:* the restriction would exist only in our code. Rejected.
- *Kraken's dead man's switch, CancelAllOrdersAfter* ([docs](https://docs.kraken.com/api/docs/rest-api/cancel-all-orders-after)): it cancels every order, including our resting stop-losses, so a dead engine would leave positions unprotected. Rejected while stops rest on the exchange.
- *Choosing Kraken for this reason alone:* attractive, but its availability to Kenyan users and its sub-account support are not verified. Left to O2.

**Consequences.** On Binance, the watchdog stops new risk but cannot remove resting orders itself. Exchange-side stops stay in place, which is the safe default.
