# ADR-016 Exposure caps for practice and testnet accounts

**Status:** Direction **Approved** by the owner (A72, 24 Dec 2026, 16:51 UTC; testnet first in A68, PR #320). The details below are Provisional until the owner merges the pull request that carries this record. (ADR-015 is the capped-DCA record in PR #320.)

**Context.** Position sizing risks at most 0.5% of equity at the stop, but a tight stop makes that a large position: at a 1% stop the size is close to half of equity. Nothing limited how much of an account could sit in one coin, or in all coins together. S4-04 Part A built the check and refused every entry until the owner chose values.

**Decision.**
1. **Values.** At most **30% of equity in one trading pair** and **60% across all trading pairs**. Exposure is open positions plus pending entry orders, plus the new entry. Exactly at the cap is allowed; anything above is refused.
2. **Where.** Accounts whose capital row is labelled `simulated` (practice mode) or `testnet`. Any other account has no caps configured and is refused (`exposure_caps_not_configured`). A live account needs its own owner decision.
3. **Ceilings.** `tradecore.config` refuses a `config/risk.toml` above 0.30 or 0.60, as it does for the other limits. Lower values are allowed.
4. **On top, never instead.** 0.5% per trade (A3), 10% maximum drawdown (A4) and 2% daily loss (A5) are unchanged. Every control refuses on its own.
5. **Refused, not shrunk.** An entry that would pass a cap is refused. It is not reduced to fit.

**Rationale.** Two caps bound what one coin's gap, or a market-wide fall, can do to the account when stops do not fill at their price. Applying the same values in practice mode means practice shows what testnet will do.

**Alternatives considered.**
- *Shrink the entry to the cap.* More trades, but the platform would then place a size no check had computed as a whole. It can be proposed later as its own change.
- *Testnet only (A68).* Practice mode would refuse every entry, so nothing could be rehearsed. Superseded by A72.

**Consequences.**
- At 0.5% risk, a stop closer than about 1.67% of the entry price needs more than 30% of equity (slightly less with fees counted), so that entry is refused. Strategies with tight stops will trade rarely.
- With two pairs at 30%, a third entry is refused until one closes.
- The caps bound exposure, not loss. A gap can still lose more than 0.5% on a trade.
- Exposure that cannot be read refuses (`exposure_unknown`). Practice accounts get their exposure from ADR-017; testnet accounts stay refused until their feed exists (S4-21, #326).
