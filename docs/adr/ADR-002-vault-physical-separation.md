# ADR-002 Physical separation of protected profits

**Status:** Provisional, 2 Dec 2026. Register P4; the split ratio itself stays Open (O1).

**Context.** In the SDLC document the vault is a row in `capital_ledger`. The trading key could still trade that USDT, so a bug, a bad strategy or a stolen key could spend protected profit.

**Decision.** The bot trades from a dedicated exchange sub-account. Its key has read and spot-trade permission only, with no transfer or withdrawal, and is IP-locked. The vault is the master account or a hardware wallet. You sweep profits by hand using an amount the system calculates from realised, free USDT, never from equity tied up in open positions.

**Rationale.** Separation enforced by the exchange beats separation enforced by our code. On Binance only the master account can move funds between master and sub-accounts ([Binance FAQ](https://www.binance.com/au/support/faq/360020632811)), so the bot's key physically cannot reach the vault.

**Alternatives considered.**
- *Ledger-only vault (original design):* simplest, but protects nothing against a compromised key. Rejected.
- *Automated sweep with a master transfer key:* removes the weekly manual step, but that key could also move vault funds back into trading. Rejected for v1; possible later in a separate AWS account.
- *Automatic withdrawal to a hardware wallet:* strongest protection, but needs a withdrawal-enabled key, which the directive forbids. Rejected.

**Consequences.** A stolen bot key cannot reach the vault. You perform a weekly manual action, and the ledger reconciles the sweep against the sub-account balance.

**Implementation note (S4-13 Part A, #71, 23 Dec 2026; this ADR stays Provisional).** `engine/ledger` posts realised P&L and fees from the recorded fills, compares the ledger with the exchange balance inside a reconciliation pass (a difference is an L2 halt for that account) and computes `min(realised profit since the last confirmed sweep x ratio, free USDT)`, rounded down to 0.01. The ratio (O1) is undecided: there is no default, so the job warns "O1 undecided" and produces **no instruction**. The owner moves the money by hand and confirms the amount with a hardware-key step-up (`POST /api/v1/capital/sweeps/confirm`); the confirmation records and moves nothing. Average cost is used as set out in [05-accounting-and-profit-allocation.md](../product/afrikafx/05-accounting-and-profit-allocation.md) section 5.3 (approved by the owner on 24 Dec 2026, A71).
