# ADR-003 Risk engine as a separate, fail-closed service

**Status:** Provisional, 2 Dec 2026. Register P5.

**Context.** The directive requires every order to be independently approved and no strategy or model to execute orders. The SDLC document hooks risk checks into Freqtrade callbacks inside the engine process.

**Decision.** The risk and capital engine runs as its own service with its own database role. Freqtrade's entry callbacks call it with a 1-second timeout, and no answer means no trade. Exits and stop-losses are never blocked, because they reduce risk. All money uses Decimal, and every order carries a deterministic client order ID.

**Rationale.** A separate service can be tested to 80%+ coverage in isolation. It cannot be changed by editing a strategy, and failing closed turns any outage into "no new trades" rather than "unchecked trades".

**Alternatives considered.**
- *In-process checks only (original design):* lower latency, but a strategy bug could skip them. Rejected.
- *Execution gateway holding the exchange key, with Freqtrade sending all orders through it:* the strongest isolation, but it means rewriting Freqtrade's exchange layer. Deferred; revisit if the watchdog ever finds an unapproved order.

**Consequences.** One extra network hop, well inside the 2-second budget. Strategy code still shares a process with the key, so the watchdog checks that every exchange order has a matching approval record.

**Notes.**
- *S4-09 (#67), 14 Dec 2026: answer authentication.* The approval contract stays v1; one header is added. Every answer of `/v1/approvals` and `/v1/halt-check` carries `X-Risk-Response-Signature`, an HMAC-SHA-256 with the service's current key over `RESPONSE`, the path, the request's own `X-Risk-Signature` and the answer body. The engine refuses an answer it cannot verify, so a forged, changed or replayed answer gives no trade, which keeps this ADR's fail-closed rule for answers as well as for outages. The halt re-check before send (A1.3 option A, approved by the owner 14 Dec 2026 13:11 UTC) uses the same path. Per-account caller keys follow in TD-33 (#261).

## Implementation note: per-account caller keys (TD-33, #261; 16 Dec 2026)
The service authenticates each caller by its own key (`X-Risk-Key-Id`, signed) and maps the key to exactly one account from its own configuration, so a bot holding one account's key can never ask for another account's approvals or halt answers (ADR-012). Details: SECRETS_MANAGEMENT section 6.2.

