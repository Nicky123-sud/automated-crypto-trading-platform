# ADR-001 Freqtrade as the execution engine
**Status:** Provisional (2 Dec 2026)
**Context:** The SDLC document chose Freqtrade for tested exchange connectors, dry-run and backtesting.
**Decision:** Use a pinned Freqtrade release in dry-run only. Disable force-entry. Strategies emit signals only.
**Consequences:** Mature exchange code. Limits: one open entry and one open exit order per trade (freqtrade issue 10074); candle-only backtester (see ADR-005). GPL-3.0 has no obligations for private personal use.
