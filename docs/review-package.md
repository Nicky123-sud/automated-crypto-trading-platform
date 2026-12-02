# Documentation review package

Prepared 2 Dec 2026 for the owner's final approval. Full package: Review package tab of the planning blueprint (https://claude.ai/artifact/TTQWXFfixsuyBnsVKPe7zo).

## Authorisation statement

As of 2 Dec 2026 the only authorised work is planning and repository preparation (decision A2). **Not authorised**, and none has happened:

- live trading, or setting any engine to live mode;
- creating, requesting, storing or using production exchange credentials;
- placing an order on any venue, including testnet;
- any financial transaction: deposits, transfers, profit sweeps or withdrawals;
- deploying anything to AWS or any live environment;
- starting Sprint 1 implementation.

Approved risk limits are unchanged: 0.5% risk per trade, 10% maximum drawdown, 2% daily loss limit.

## Contents

| # | Item | In this repository |
|---|---|---|
| 1 | Decision register | [decision-register.md](decision-register.md) |
| 2 | Architecture blueprint | Planning blueprint, Blueprint and Architecture tabs (to be exported to `docs/architecture.md` on approval) |
| 3 | ADRs | [adr/](adr/) ADR-001 to ADR-008, all Provisional |
| 4 | Requirements mapping | [requirements-mapping.md](requirements-mapping.md) |
| 5 | Sprint 1 acceptance criteria | Planning blueprint, Sprint 1 acceptance tab |
| 6 | Blockers and decisions | Below |
| 7 | Authorisation statement | Above |

Precedence if documents disagree: decision register, then requirements mapping, ADRs and Sprint 1 acceptance, then the Blueprint tab.

## Blockers and decisions needing the owner

| # | Item | Register | Blocks | Needed by |
|---|---|---|---|---|
| 1 | Final approval of this package | P1-P11, ADRs | Starting Sprint 1 | Before Sprint 1 |
| 2 | Branch protection on `main` | A11 | S1-01 acceptance | Sprint 1 day 1 |
| 3 | Binance spot testnet key, read permission only, stored by the owner | P1 | Second half of S1-10 | Sprint 1 week 2 |
| 4 | External independent code reviewer | O7 | Merging risk, execution, key or auth code | Sprint 2 |
| 5 | Final exchange | O2 | Strategy and fee calibration | Sprint 3 |
| 6 | Profit split ratio (no default) | O1 | Capital ledger | Sprint 4 |
| 7 | Kill-switch rule when protected exits fail | O4 | Kill-switch drills | Sprint 4 |
| 8 | Floor ratchet; confirm 00:00 UTC daily reset | O10, P10 | Capital engine | Sprint 4 |
| 9 | Hosting ceiling and Gate G3 tolerances | O11 | Watchdog account; paper gate | Sprint 6 |
| 10 | Penetration-test provider and budget | O8 | Gate G3 | Sprint 7 |
| 11 | Written legal opinion | O5 | Gate G3 and real capital | Before Gate G3 |
| 12 | Tax treatment and starting capital | O9, O3 | Small live trading | Sprint 8 |
| 13 | Emergency contact with Halt-only access (optional) | Optional | Nothing | Any time |
