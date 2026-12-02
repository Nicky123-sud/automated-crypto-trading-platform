# ADR-008 Cash is the default state
**Status:** Provisional (2 Dec 2026)
**Decision:** A trade-permission gate runs before sizing: validated strategy not in its own drawdown pause; validated regime; volatility, spread and depth within limits; fresh data; healthy exchange; no ML drift; expected edge >= 1.5x round-trip cost. Every refusal is logged with its reason.
**Consequences:** Fewer trades by design; the dashboard shows why the bot is idle.
