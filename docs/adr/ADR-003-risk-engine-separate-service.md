# ADR-003 Risk engine as a separate, fail-closed service

**Status:** Provisional, 2 Dec 2026. Register P5.

**Context.** The directive requires every order to be independently approved and no strategy or model to execute orders. The SDLC document hooks risk checks into Freqtrade callbacks inside the engine process.

**Decision.** The risk and capital engine runs as its own service with its own database role. Freqtrade's entry callbacks call it with a 1-second timeout, and no answer means no trade. Exits and stop-losses are never blocked, because they reduce risk. All money uses Decimal, and every order carries a deterministic client order ID.

**Rationale.** A separate service can be tested to 80%+ coverage in isolation. It cannot be changed by editing a strategy, and failing closed turns any outage into "no new trades" rather than "unchecked trades".

**Alternatives considered.**
- *In-process checks only (original design):* lower latency, but a strategy bug could skip them. Rejected.
- *Execution gateway holding the exchange key, with Freqtrade sending all orders through it:* the strongest isolation, but it means rewriting Freqtrade's exchange layer. Deferred; revisit if the watchdog ever finds an unapproved order.

**Consequences.** One extra network hop, well inside the 2-second budget. Strategy code still shares a process with the key, so the watchdog checks that every exchange order has a matching approval record.
