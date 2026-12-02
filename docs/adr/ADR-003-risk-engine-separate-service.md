# ADR-003 Risk engine as a separate, fail-closed service
**Status:** Provisional (2 Dec 2026)
**Decision:** The risk and capital engine is its own service with its own database role. Freqtrade entry callbacks call it with a 1-second timeout; no answer means no trade. Exits and stops are never blocked. Decimal-only money; deterministic client order IDs.
**Consequences:** One extra network hop, inside the 2-second budget. Strategy code shares a process with the exchange key, so the watchdog verifies every exchange order has a matching approval record.
