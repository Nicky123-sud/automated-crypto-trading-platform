# ADR-012 Multiple users, each trading their own exchange account (non-custodial)

**Status:** Approved in direction by the owner on 3 Dec 2026, 22:17 UTC: on the decision card "How should the platform support more users?", the owner chose "Many users from Sprint 2". Register A27, which supersedes A10 for the user model; O21 is now decided. The details below are Provisional until the owner merges the PR that adds this record.

**Context.**
- A10 and the SDLC document (section 3.4) described one owner trading their own funds, and put "a public multi-user product" and "managing other people's money" out of scope for v1.
- On 3 Dec 2026 the owner said the platform should serve more users, then chose to build multi-user support from Sprint 2.
- They did not choose pooled funds. That option was offered and noted as needing a licence.
- The SDLC document's legal section calls the setup where each person runs their own exchange account the "lower-risk setup". It calls trading other people's money the "higher-risk setup", which "may need a licence".

**Decision.**
1. **Non-custodial only.**
   - Each user connects their own exchange account with their own API key.
   - The platform never holds, pools, transfers or withdraws anyone's money.
   - No user's order ever uses another user's key or balance.
   - Pooled or managed funds stay out of scope. Adding them would need a new ADR, a licence assessment and the owner's written approval.
2. **Tenancy unit: the trading account.**
   - Every row that belongs to a user carries `account_id`. This covers keys, ledger, risk configuration, halt, orders, trades, audit entries and alerts.
   - Market data (candles, order books, public trades, prices) is shared and has no `account_id`.
3. **Isolation in the database, not only in code.**
   - PostgreSQL row-level security (RLS) is enabled on every per-account table. The API sets `app.account_id` for each transaction.
   - The application database role cannot bypass RLS.
   - Cross-account tests are mandatory: for every per-account endpoint and table, user A gets no data from, and no effect on, user B.
4. **Roles.**

   | Role | Scope | Can do |
   |---|---|---|
   | Platform owner | Platform | Everything below, plus invite and disable users, set platform-wide limits and trigger the **platform-wide halt**. Can never read a user's exchange secret |
   | Platform admin | Platform | Operations: health, logs without secrets, user status. Reads no balances, orders or keys of any account |
   | Account owner | Their own account | Manage their own key, strategy enablement, risk settings (only stricter than the platform caps) and halt; approve their own actions with step-up |
   | Viewer | One account | Read-only view of that account, if the account owner grants it |

   Deny by default; every route declares its role *and* its scope (platform or account).
5. **Risk limits per account, capped by the platform.**
   - Each account has its own risk engine evaluation, equity, capital floor, daily loss counter, persistent halt and kill switch.
   - The approved limits (0.5% per trade, 10% maximum drawdown, 2% daily loss) are platform **maximums**. A user may set stricter values, never looser ones.
   - Changing a platform maximum still needs the owner's written approval.
   - Implementation note (TD-67, A76, 28 Dec 2026): a stricter value counts at once. Going back to a looser one, never above the maximum, needs the account owner's security key and takes effect after 24 hours.
   - A halt on one account never affects another. The platform-wide halt stops every account.
6. **Exchange keys per user.**
   - Stored encrypted with envelope encryption: a per-account data key, wrapped by a key-encryption key from the environment now and from AWS KMS later.
   - Decrypted only inside the execution path, never by the API's read paths, never returned by any endpoint, never logged.
   - On submission, every key goes through the existing permission checker (`engine.keycheck`). Withdrawal, transfer, margin, futures or options permission is refused. That rule is unchanged and applies to every user.
   - Until live trading is separately approved, only testnet keys are accepted.
7. **Onboarding is invite-only.**
   - The platform owner invites each user. There is no public sign-up in v1.
   - Amended by [ADR-021](ADR-021-public-applications.md) (A86, 29 Dec 2026): anyone may apply and the platform owner approves each person. Off by default; until it is switched on, the line above is what happens.
   - Each user gets their own login with password, TOTP and a hardware key for account-owner actions.
   - Implementation note (S2-05, A39, 7 Dec 2026): hardware keys are per user (several, primary and backup); every account-owner or platform-owner action carries its own WebAuthn assertion bound to the user, the session, the account and the action's payload hash, plus a typed confirmation. There is no long-lived Owner session. Physical keys are verified before production deployment (S6-02).
8. **Real money for any user other than the owner** needs all of the following, in addition to the existing gates (G3, the external security review and the pentest):
   - the legal opinion (S8-01) covering a platform used by third parties;
   - the data-protection steps for users' personal data (O22);
   - the owner's written approval for each user's live start.

**Rationale.**
- Building tenancy in from the first schema migration is far cheaper and safer than retrofitting it after the ledger, risk and execution code exist.
- Non-custodial accounts keep the project on the lower-risk legal path the SDLC document recommends.
- Row-level security gives a second, independent barrier against one user seeing or affecting another, which is the main new risk.

**Alternatives considered.**
- *Single owner (A10):* rejected by the owner.
- *Design per-user now, open to users after v1 (Claude's recommendation):* the owner chose to build it from Sprint 2 instead.
- *Pooled funds managed by the platform:* not chosen. It likely needs a licence, and it changes custody, accounting and liability.
- *Application-level filtering without RLS:* rejected as the only control, because one missed `WHERE` clause leaks data.

**Consequences.**
- Phase 2 grows. S2-02, S2-03, S2-04, S2-05, S2-06, S2-08 and S2-10 gain multi-user requirements, and two tickets are added:
  - S2-13: invitations and user administration;
  - S2-14: per-user exchange key storage (⚠ high risk).
- Later phases are refined with these rules when their phase is approved:
  - Phase 3: backtests and strategy enablement per account; results never shared across accounts.
  - Phase 4: risk service, ledger, reconciler and execution client per account; a platform-wide halt; cross-account adversarial tests. S4-01 (ADR-011) covers reconciliation per account.
  - Phase 5: ML models are shared and trained on public market data only; no user's trades train another user's model without consent.
  - Phase 6: paper trading per account; alerts routed to each account's own channels.
  - Phase 7: tenant-isolation tests in the security review and pentest scope.
  - Phase 8: live start per user, each with its own approval record.
  - Phase 9: capital changes per account, never automatic.
- The threat model gains tenant-isolation threats (cross-account access, key exposure between users, noisy-neighbour rate limits on the exchange).
- Personal data of other people is now processed (emails, TOTP secrets, exchange keys). The public repository must never contain any of it, including in fixtures and logs.
- The SDLC document's out-of-scope line "a public multi-user product" is replaced for v1 by "an invite-only, non-custodial multi-user platform". It stays out of scope to offer the platform to the public or to manage anyone's money.
