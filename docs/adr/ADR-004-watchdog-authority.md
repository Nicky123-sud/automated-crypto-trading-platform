# ADR-004 Watchdog authority, per exchange
**Status:** Provisional (2 Dec 2026)
**Context:** The owner asked whether a key can cancel orders without being able to create them. Checked 2 Dec 2026:
- Kraken: "Create & Modify Orders" and "Cancel/Close Orders" are separate permissions -> cancel-only is enforceable.
- Binance: "Enable reading" (GET only) or "Enable Spot & Margin Trading" (any spot operation) -> not enforceable.
- Bybit: single "SpotTrade" permission or read-only key -> not enforceable.
- OKX: Read / Trade / Withdraw -> not enforceable.
**Decision:** On Binance, Bybit or OKX the watchdog gets a read-only key and no exchange cancel authority. It halts via the persistent halt flag, the engine stop endpoint and, as a last resort, a narrowly scoped AWS command that stops the engine containers; then it alerts the owner to cancel in the exchange app. On Kraken it may hold a cancel-only key and cancel specific entry orders by ID.
**Consequences:** No "cancel-only service" wrapping a full trade key (that restriction would exist only in our code). Kraken's CancelAllOrdersAfter dead man's switch cancels every order including resting stop-losses, so it is not enabled while stops rest on the exchange. Kraken's Kenya availability and sub-account support are unverified (feeds O2).
