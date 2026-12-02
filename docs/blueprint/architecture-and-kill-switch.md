# Architecture and kill switch

## Updated architecture (Provisional)

The architecture now has three trust zones instead of one server. The trading engine and its key cannot reach the vault, the watchdog runs in a separate AWS account with a read-only key, and only the capital owner can approve live trading or move profits.

&#91;embedded content: updated architecture · 3 trust zones, 2 human roles\]

The watchdog halts through the API's persistent halt flag, not through the exchange (ADR-004). You hold both human roles shown, as separate login contexts. In the Admin role you and Claude Code deploy to the platform account, but that role cannot read the exchange key, approve live trading or restart after a halt. In the Owner role, with a hardware key, you sweep profits from the sub-account to the vault in the exchange app; no automated path exists.

## Kill switch and escalation (Provisional, ADR-007)

A floor breach always ends in a persistent halt, but it cannot guarantee a loss of exactly 10%. In a fast fall a protected limit exit can sit unfilled while the price drops past it, so the design caps how long we chase, then applies one rule the capital owner chooses in advance (O4). The floor is a trigger, not a guaranteed maximum loss, and the expectation statement must say so.

### Three response levels

| Level | Triggers | Action | Who can resume |
| --- | --- | --- | --- |
| L1 Pause entries | Daily loss reaches 2%, price data older than 30 s, exchange error burst, trade-permission gate fails | No new entries. Open positions keep their exchange-side stops and normal exits | Automatic when the condition clears (daily limit: next 00:00 UTC) |
| L2 Halt | Emergency stop (web or Telegram), watchdog anomaly, engine silent for 2 min, an order or balance the ledger cannot explain | Persistent halt flag; cancel all open entry orders; positions held with exchange-side stops | Owner, with 2FA, after review |
| L3 Kill switch | Equity at or below the floor (starting capital × 0.90), or the Owner's Flatten command | Persistent halt plus the exit ladder below | Owner only, with 2FA, after an incident report |

### L3 exit ladder

1. **t = 0.** Write the halt to the database and to Freqtrade state, so no restart or redeploy can clear it. Cancel every open entry order.
2. **t ≤ 5 s.** For each position, cancel its exchange stop and immediately place a sell limit at the best bid minus 0.2%. Spot has no reduce-only flag, so the quantity is always the free balance reported by the exchange, never our own estimate.
3. **Every 10 s, up to 6 rounds.** Read fills from the exchange. Cancel and re-price only the unfilled remainder, widening the discount by 0.3% each round, never beyond a collar of 2% below the price when the switch fired.
4. **After 60 s, or when the price falls through the collar,** stop chasing and apply the O4 rule:
   - **Option A, exit at any price:** sell the remainder with market orders in 4 slices over 20 s. The bot is certainly flat, and the extra loss is recorded.
   - **Option B, hold and escalate:** re-place an exchange-side stop on the remainder and stop trading it. A human decides when spreads and volatility return to normal.
5. Until O4 is decided, the testnet build implements both and defaults to Option A, which matches the original document's "market-sell positions". That default is provisional.

**Safeguards inside the ladder.** Each order carries a client ID derived from the kill event, position and round, so a retry can never duplicate an order. The engine never has two live sell orders against the same balance. It reconciles with the exchange after every round. If the exchange stops responding, it retries with backoff and leaves the exchange-side stop in place, because that stop is the last protection still working.

### Escalation

| Time after trigger | What happens |
| --- | --- |
| 0 s | Urgent Telegram and email to the Owner; dashboard banner; the watchdog confirms the halt independently |
| 60 s, remainder unfilled | Second alert with the position, the unfilled quantity and the price; SMS to the Owner (provider to confirm) |
| 2 min, exchange unreachable | The Owner is told to act in the exchange app following the runbook; exchange-side stops remain in force |
| 5 min, no Owner acknowledgement | If an emergency contact is named, they are alerted and may only press Halt. The system stays halted with exchange-side stops in place |
| Every 15 min until acknowledged | Repeat alerts; the system stays halted |
| Restart | Owner only, with 2FA, after an incident report shows the cause, the realised loss and a clean reconciliation; logged in the audit log |

**Kill-switch drill pass criteria (testnet):** halt within 5 s, entry orders cancelled within 10 s, the O4 rule applied within 90 s, and the first alert delivered within 60 s. The drill runs scenarios for a crash feed, a frozen exchange, partial fills and limit exits that never fill.

## Ownership, roles and access control (Approved, A10)

You hold every role: project owner, capital owner, system administrator, developer and technical lead, and final authority for live trading and emergency recovery. You trade only your own funds, and there is no investor, client or third party. Because the people cannot be separated, the design separates **credentials, contexts and timing** instead, so that one stolen laptop, one phished login or one impulsive change cannot put the capital at risk.

### Application roles (RBAC)

All three roles belong to you, but each is a separate login context, and the powerful ones need step-up authentication.

| Role | Used for | Can | Extra protection |
| --- | --- | --- | --- |
| Viewer | Watching from a phone | Read dashboards, alerts and reports | Password and TOTP 2FA |
| Admin (developer) | Day-to-day work in paper mode | Deploy, change paper-mode config, trigger an L2 halt, run drills | Password, 2FA, and a 12-hour session |
| Owner | Money decisions | Approve live trading, change live risk limits, restart after an L2 or L3 halt, record profit sweeps, accept gate results | A hardware security key (FIDO2) at every action, plus a typed confirmation |

**Self-protection rules for the Owner role.** Any change that increases risk (a higher risk per trade, drawdown or daily limit, a new pair, or switching paper to live) only takes effect 24 hours after approval, and you can cancel it within that window. Decreases and halts take effect at once. Every Owner action is written to the audit log. A restart after a floor halt also needs the incident report attached.

### Credentials and accounts

| Asset | Control |
| --- | --- |
| GitHub repository | Private under Nicky123-sud; hardware-key 2FA; branch protection applies to you too (no direct pushes to main); signed commits |
| AWS | Root account locked with a hardware key and used only for break-glass. Daily work uses an IAM role that is explicitly denied reading the exchange-key secret. CI deploys through GitHub OIDC with no stored AWS keys |
| Exchange master account | Hardware-key 2FA, anti-phishing code and withdrawal address whitelist. A dedicated email address used for nothing else. You alone hold it |
| Trading sub-account key | Created by you, pasted directly into Secrets Manager, readable only by the engine role. It never appears on your laptop, in the repository, in CI or in a Claude session |
| Claude Code | Works as a developer tool only: testnet keys and public data, never production credentials, never the Owner role |

### What the single-owner setup changes

- **Independent review must come from outside.** No second internal engineer exists, and Claude writes the code, so the independent human reviewer (O7) and the penetration tester (O8) must be external. Both stay mandatory before real capital (A7).
- **Your own unavailability is the new single point of failure.** If you are unreachable during an incident, the system stays halted with exchange-side stops in place, which is the safe state. Optional: name a trusted emergency contact who can only press Halt, with no other access. This is Open.
- **Account takeover of you means takeover of everything.** That is why hardware keys are required on GitHub, AWS, the exchange and the dashboard Owner role, and why recovery codes are kept offline.

### Legal assumptions (Provisional until the legal opinion)

- Trading your own funds for personal investment is not in itself a licensed activity under Kenya's VASP Act. The Act is not a blanket ban on buying and selling crypto ([Blockwisely](https://blockwisely.com/news/kenya-crypto-licensing-deadline-2026/)). This is my reading of a secondary source, not legal advice.
- The platform must stay personal. Offering it, its signals or its management to anyone else could fall under CMA categories such as broker, manager or investment adviser.
- Still to confirm through the legal review (A7, O5): this personal-use reading; whether your chosen exchange is permitted to serve Kenyan users under the 2026 regulations; and how trading profits are taxed and reported, including any new reporting by foreign exchanges to KRA (O9).
- Freqtrade's GPL-3.0 licence places no obligation on private personal use.
