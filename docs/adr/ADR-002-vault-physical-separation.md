# ADR-002 Physical separation of protected profits
**Status:** Provisional (2 Dec 2026)
**Context:** A ledger-only vault can still be traded by the bot's key.
**Decision:** The bot trades from a dedicated sub-account. Its key has read and spot-trade permission only (no transfer, no withdrawal) and is IP-locked. Profits are swept by the owner by hand, using an amount computed from realised, free USDT (never equity tied up in positions).
**Consequences:** A stolen bot key cannot reach the vault. Weekly human action needed. Split ratio stays Open (O1). On Binance only the master account can move funds between master and sub-accounts.
