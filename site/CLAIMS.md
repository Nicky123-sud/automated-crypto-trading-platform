# What the website says, and where the code does it

Every claim about the product on the website has a row here. `site.test.mjs` fails when a named file no longer exists. Change the sentence and this row together.

| Claim | Pages | Source |
|---|---|---|
| Simulated money only | all | `engine/guard/`, `engine/config/config.dry-run.json` |
| Three pairs, spot only | Home, How it works | `docs/adr/ADR-013-bnb-usdt-third-pair.md`, `libs/tradecore/src/tradecore/keycheck.py` |
| Prices from Binance's public service; old data stops new trades | How it works | `engine/marketfeed/`, `risk/src/riskengine/market.py` |
| A strategy cannot send an order | Home, How it works | `engine/tests/test_order_boundary.py` |
| A strategy runs only with settings its owner approved with a security key | How it works | `docs/adr/ADR-018-approved-configuration-to-the-bot.md`, `engine/launcher/` |
| A separate service checks every entry and works out the amount; an unclear answer means no | Home, How it works | `risk/src/riskengine/pipeline.py`, `risk/src/riskengine/checks/steps.py` |
| An approval is for one order; the order has a name of its own | How it works | `risk/src/riskengine/checks/steps.py`, `risk/src/riskengine/store.py` |
| Stops are checked, and a missing one raises an alert | How it works | `risk/src/riskengine/monitor.py`, `web/src/features/positions/` |
| Linked record of decisions | How it works | `api/src/tradeapi/audit/verify.py` |
| A page that says why the bot is not trading | How it works | `web/src/app/(app)/not-trading/page.tsx` |
| 0.5% per trade | Home, Safety | `libs/tradecore/src/tradecore/sizing.py` |
| 2% per day, until midnight UTC | Home, Safety | `risk/src/riskengine/daily_loss.py` |
| 10% in total: no new trade at or below 90% of the starting capital | Home, Safety | `risk/src/riskengine/capital.py`, `risk/src/riskengine/pipeline.py` |
| 30% in one pair, 60% in all | Safety | `docs/adr/ADR-016-exposure-caps.md` |
| Stricter limits are possible, looser ones are not | Home, Safety | `risk/src/riskengine/limits.py` |
| Emergency stop on every page | Safety, Questions | `web/src/features/shell/Shell.tsx`, `web/src/features/emergency-stop/` |
| A silent bot halts the account | Safety | `risk/src/riskengine/monitor.py` |
| Keys that can withdraw, transfer or borrow are refused; test-network keys only | Safety, Questions | `api/src/tradeapi/keys/check.py` |
| Accounts are kept apart in the database | Safety | `db/tests/test_isolation.py` |
| Password, authenticator code and security key | Safety, Access | `api/src/tradeapi/auth/routes.py`, `api/src/tradeapi/owner/stepup.py` |
| Tests: doubled costs, three years, 100 trades, five periods, luck, shuffled trades | Testing | `docs/project/ACCEPTANCE_CRITERIA.md`, `backtest/src/backtest/walkforward.py`, `backtest/src/backtest/dsr.py`, `backtest/src/backtest/montecarlo.py` |
| Four weeks of practice, outside review and legal opinion before real money | Testing, Safety | `docs/roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md` |
| Learning models are research only | Questions | `ml/` |
| A private link, once, for 72 hours | Access | `api/src/tradeapi/admin/routes.py` |
| What is stored about a person, and erasing it | Privacy, Access | `docs/security/SECURITY_CONTROLS.md`, `api/src/tradeapi/admin/erase.py` |
