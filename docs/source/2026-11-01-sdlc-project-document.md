Automated Crypto Trading Platform — SDLC Project Document

> Nov 1, 2026

# 1. Executive summary

We will build an automated crypto trading platform in five gated stages
over about 18 weeks: a live dashboard, then backtesting, then paper
trading, then small live trading, and finally full automation on AWS.
Real money is only added at stage 4, and only after the earlier stages
meet the pass criteria set out in section 7.

**Project goal.** The client wants an app that tracks crypto prices and
trades the ups and downs automatically, without a person in the loop. It
should run on AWS, protect the starting capital, keep the profits and
reinvest them so they compound.

> **What the platform will do**
>
> Track live prices, charts and portfolio value from the exchange.
>
> Run rule-based strategies (grid, DCA, indicator signals), with a
> machine-learning model acting as a filter on those signals.
>
> Test every strategy on past data and in paper trading before it
> touches real funds. Enforce risk limits in code: a stop-loss on every
> trade, daily loss limits, a capital-floor kill switch, and spot
> trading only (no leverage).
>
> Split profits by rule: one share is reinvested to compound, the other
> is ring-fenced so the bot cannot trade it.
>
> Run 24/7 on AWS, with alerts to Telegram and email, a web dashboard
> and monthly reports.

**What cannot be promised.** No trading system, automated or human, can
guarantee the starting capital is never lost. Prices can gap through a
stop-loss, exchanges can halt, and strategies stop working when the
market changes. The design goal is narrower and achievable: **cap the
maximum loss at a limit the client chooses in writing (for example 10%
of starting capital) and lock in profits as they are made.** The client
signs off on this limit in Phase 1.

**Build approach (recommended).** Use the open-source
[<u>Freqtrade</u>](https://github.com/freqtrade/freqtrade) engine for
exchange connections, order handling and backtesting. On top of it,
build our own risk and capital module, ML layer and web dashboard.
Freqtrade is mature (about 9 years old, 41k+ GitHub stars) and already
supports backtesting, dry-run mode, Telegram control and ML through
FreqAI, so we avoid rebuilding fragile exchange code. Its GPL-3.0
licence is not a problem for a private deployment; if the platform is
ever sold as a product, the licence has to be reviewed first.

# 2. Research: how existing systems work

The leading bot platforms all follow the same loop: pull market data,
generate a signal, check risk, place the order, then monitor it. They
differ in who owns the strategy and who holds the API keys. We will copy
their strongest features (backtesting, paper trading, grid and DCA
presets, Telegram control) and avoid their two biggest failures: no
proper testing before going live, and keys held where they can leak.

<table>
<colgroup>
<col style="width: 13%" />
<col style="width: 13%" />
<col style="width: 18%" />
<col style="width: 17%" />
<col style="width: 12%" />
<col style="width: 23%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>System</p>
</blockquote></th>
<th><blockquote>
<p>Type</p>
</blockquote></th>
<th><blockquote>
<p>How it works</p>
</blockquote></th>
<th><blockquote>
<p>Testing before live</p>
</blockquote></th>
<th>Cost</th>
<th><blockquote>
<p>Lesson for this project</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p><a href="https://gainium.io/review/3commas"><u>3Commas</u></a></p>
</blockquote></td>
<td><blockquote>
<p>Cloud platform, closed source</p>
</blockquote></td>
<td><blockquote>
<p>DCA, Grid and</p>
<p>Signal bots plus a SmartTrade terminal, across 16 exchanges.
TradingView alerts can trigger trades.</p>
</blockquote></td>
<td><blockquote>
<p>Backtesting, limited by plan</p>
</blockquote></td>
<td><p>Starter</p>
<p>$20/mo, Pro</p>
<p>$50/mo,</p>
<p>Expert</p>
<p>$140/mo</p></td>
<td><blockquote>
<p>In 2022 users' API keys leaked and attackers stole an estimated $20M+
(<u>Halborn</u>, <a
href="https://www.bleepingcomputer.com/news/security/crypto-platform-3commas-admits-hackers-stole-api-keys"><u>Bleepin</u>g<u>Computer</u>)</a>.
We self-host, encrypt keys and never enable withdrawals.</p>
</blockquote></td>
</tr>
<tr class="even">
<td><blockquote>
<p><a href="https://gainium.io/bots/pionex"><u>Pionex</u></a></p>
</blockquote></td>
<td><blockquote>
<p>Exchange</p>
<p>with built-in bots</p>
</blockquote></td>
<td><blockquote>
<p>16 free bots (Grid,</p>
<p>Infinity Grid,</p>
<p>DCA,</p>
<p>Rebalancing, Arbitrage). The AI preset suggests grid ranges from the
last 7 days of backtesting.</p>
</blockquote></td>
<td><blockquote>
<p>No backtesting or paper trading for custom strategies</p>
</blockquote></td>
<td><p>Free bots;</p>
<p>0.05%</p>
<p>trading fee</p></td>
<td><blockquote>
<p>Simple presets are easy to adopt, but users cannot prove a strategy
works. We make testing mandatory.</p>
</blockquote></td>
</tr>
<tr class="odd">
<td><blockquote>
<p>System</p>
</blockquote></td>
<td><blockquote>
<p>Type</p>
</blockquote></td>
<td><blockquote>
<p>How it works</p>
</blockquote></td>
<td><blockquote>
<p>Testing before live</p>
</blockquote></td>
<td>Cost</td>
<td><blockquote>
<p>Lesson for this project</p>
</blockquote></td>
</tr>
<tr class="even">
<td><blockquote>
<p><a
href="https://github.com/freqtrade/freqtrade"><u>Freqtrade</u></a></p>
</blockquote></td>
<td><blockquote>
<p>Opensource Python bot</p>
</blockquote></td>
<td><blockquote>
<p>Strategies are Python classes. Includes exchange connectors,
backtesting, hyperopt, dryrun,</p>
<p>Telegram/web UI, and FreqAI for adaptive ML.</p>
</blockquote></td>
<td><blockquote>
<p>Full backtesting and dry-run</p>
</blockquote></td>
<td><p>Free (GPL-</p>
<p>3.0)</p></td>
<td><blockquote>
<p>The best base for our execution engine. Its docs say to always start
in dry-run first.</p>
</blockquote></td>
</tr>
<tr class="odd">
<td><blockquote>
<p><a
href="https://github.com/hummingbot/hummingbot"><u>Hummin</u>g<u>bot</u></a></p>
</blockquote></td>
<td><blockquote>
<p>Opensource framework</p>
</blockquote></td>
<td><blockquote>
<p>Modular connectors for CEX and DEX. V2 strategies are built from
Controllers and Executors. A</p>
<p>clock tick drives every component each second.</p>
</blockquote></td>
<td><blockquote>
<p>Backtestable V2 strategies</p>
</blockquote></td>
<td><p>Free</p>
<p>(Apache</p>
<p>2.0)</p></td>
<td><blockquote>
<p>Strong for market making and arbitrage; heavier than we need. Borrow
its idea of connectors that fail gracefully.</p>
</blockquote></td>
</tr>
</tbody>
</table>

## The core pipeline every bot shares

1.  **Market data**: candles (OHLCV), order book and trades, fed by REST
    and WebSocket.

2.  **Signal**: a strategy rule or model decides buy, sell or hold.

3.  **Risk check**: position size, stop-loss, and exposure and loss
    limits approve or reject the signal.

4.  **Execution**: the order goes to the exchange through its API and is
    tracked until filled or cancelled.

5.  **Monitoring**: profit and loss, alerts, logs and reports.

## Strategy types and when they work

<table>
<colgroup>
<col style="width: 15%" />
<col style="width: 28%" />
<col style="width: 27%" />
<col style="width: 28%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>Strategy</p>
</blockquote></th>
<th><blockquote>
<p>How it profits</p>
</blockquote></th>
<th><blockquote>
<p>Works best</p>
</blockquote></th>
<th>Main danger</th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p>Grid</p>
</blockquote></td>
<td><blockquote>
<p>Places a ladder of buy/sell orders in a price</p>
<p>range and earns on each bounce</p>
</blockquote></td>
<td><blockquote>
<p>Sideways markets</p>
</blockquote></td>
<td>A breakout leaves the bot holding coins below its range, or out of
the market above it</td>
</tr>
<tr class="even">
<td><blockquote>
<p>DCA</p>
</blockquote></td>
<td><blockquote>
<p>Buys more as the price falls, then sells on the rebound from a lower
average price</p>
</blockquote></td>
<td><blockquote>
<p>A dip followed by recovery</p>
</blockquote></td>
<td><p>Martingale-style averaging keeps adding</p>
<p>to a loser if the price never recovers</p></td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Indicator / signal</p>
</blockquote></td>
<td><blockquote>
<p>Trades on RSI, moving averages, MACD, or TradingView alerts</p>
</blockquote></td>
<td><blockquote>
<p>Trending markets</p>
</blockquote></td>
<td>Whipsaws and false signals in choppy markets</td>
</tr>
<tr class="even">
<td><blockquote>
<p>ML-filtered signal</p>
</blockquote></td>
<td><blockquote>
<p>A model scores each signal, and only highconfidence trades go
through</p>
</blockquote></td>
<td><blockquote>
<p>Changing conditions, when the model is retrained</p>
</blockquote></td>
<td><p>Overfitting: it looks</p>
<p>great on past data and</p>
<p>fails live</p></td>
</tr>
</tbody>
</table>

## Lessons that shape our design

> **Security:** the 3Commas leak showed that API keys are effectively
> money. We use trade-only keys, an IP whitelist and AWS Secrets Manager
> (section 5.6).
>
> **Testing:** platforms without proper testing push users to go live on
> hope. Our phases are gated by test results (section 7).
>
> **Overfitting:** Bailey et al. (2014) showed the chance a backtest is
> overfitted grows with every parameter combination tried
> ([<u>summary</u>](https://backtrex.com/en/blog/probability-of-backtest-overfitting-bailey)).
> We use walk-forward validation and keep strategies simple.
>
> **Market regime:** grid bots suit ranging markets and DCA bots suit
> dips, so the platform detects the regime and switches or pauses
> strategies to match.

# 3. SDLC Phase 1 — Planning and feasibility

The project is technically feasible and cheap to run (roughly \$25–60 a
month on AWS). Its main risks are financial and legal, not technical.
Phase 1 ends with a signed scope that includes the client's maximum-loss
limit.

## 3.1 Stakeholders

<table>
<colgroup>
<col style="width: 22%" />
<col style="width: 36%" />
<col style="width: 40%" />
</colgroup>
<thead>
<tr class="header">
<th>Role</th>
<th><blockquote>
<p>Person</p>
</blockquote></th>
<th><blockquote>
<p>Responsibility</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><p>Client / capital</p>
<p>owner</p></td>
<td><blockquote>
<p>The client</p>
</blockquote></td>
<td><blockquote>
<p>Owns the exchange account and funds; approves risk limits and
golive</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Developer / ML engineer</td>
<td><blockquote>
<p>The developer</p>
</blockquote></td>
<td><blockquote>
<p>Design, build, testing, deployment, maintenance</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>Exchange</td>
<td><blockquote>
<p>To be chosen (e.g. Binance, OKX, Bybit, KuCoin)</p>
</blockquote></td>
<td><blockquote>
<p>Holds the funds; provides the API</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Cloud provider</td>
<td><blockquote>
<p>AWS</p>
</blockquote></td>
<td><blockquote>
<p>Hosting, secrets, monitoring</p>
</blockquote></td>
</tr>
</tbody>
</table>

## 3.2 Scope

**In scope:** spot trading on one exchange; 3–6 major pairs (e.g.
BTC/USDT, ETH/USDT); grid, DCA and indicator strategies with an ML
signal filter; backtesting; paper trading; live trading; the risk and
capital engine; profit split and compounding; web dashboard; Telegram
and email alerts; deployment and monitoring on AWS.

**Out of scope (version 1):** futures and leverage, crypto mining,
DEX/DeFi trading, managing other people's money, a public multi-user
product, and a mobile app (the web dashboard works on mobile browsers).

**On mining:** we leave it out. On cloud or ordinary hardware, the cost
of compute and power usually exceeds the coins earned. Specialised
mining hardware is a separate business.

## 3.3 Feasibility

<table>
<colgroup>
<col style="width: 22%" />
<col style="width: 24%" />
<col style="width: 52%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>Area</p>
</blockquote></th>
<th><blockquote>
<p>Verdict</p>
</blockquote></th>
<th>Notes</th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p>Technical</p>
</blockquote></td>
<td><blockquote>
<p>Feasible</p>
</blockquote></td>
<td>Proven open-source engines and exchange APIs exist</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Operational</p>
</blockquote></td>
<td><blockquote>
<p>Feasible</p>
</blockquote></td>
<td>Runs unattended on AWS, with alerts and a kill switch</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Economic</p>
</blockquote></td>
<td><blockquote>
<p>Feasible</p>
</blockquote></td>
<td>Low running cost; profit is not guaranteed</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Area</p>
</blockquote></td>
<td><blockquote>
<p>Verdict</p>
</blockquote></td>
<td>Notes</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>"Never lose capital"</p>
</blockquote></td>
<td><blockquote>
<p>Not feasible as stated</p>
</blockquote></td>
<td>Replaced by a written maximum-loss limit plus profit
ring-fencing</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Legal</p>
</blockquote></td>
<td><blockquote>
<p>Check required</p>
</blockquote></td>
<td>See 3.4</td>
</tr>
</tbody>
</table>

## 3.4 Legal and compliance (Kenya)

Kenya's [<u>Virtual Asset Service Providers Act,
2025</u>](https://new.kenyalaw.org/akn/ke/act/2025/20) took effect on 4
November 2025 ([<u>CBK</u>
<u>notice</u>](https://www.centralbank.go.ke/uploads/press_releases/665231223_Public%20Notice%20on%20the%20Virtual%20Assets%20Service%20Providers%20Act%202025.pdf)).
It requires licences for businesses that provide virtual-asset services,
including brokers, investment advisors and asset managers ([<u>ALN
anal</u>y<u>sis</u>)](https://aln.africa/wp-content/uploads/2025/10/Impact-of-the-Virtual-Asset-Service-Providers-Act-2025-on-Kenyas-Digital-Asset-Ecosystem-Legal-Alert-ALN-Kenya-27102025.pdf).
The one-year transition for existing providers ends on 4 November 2026
([<u>Di</u>g<u>ital Polic</u>y
<u>Alert</u>)](https://digitalpolicyalert.org/change/13499).

> **Lower-risk setup:** the developer builds and maintains the software,
> and the client runs it on his own exchange account with his own funds.
>
> **Higher-risk setup:** the developer controls trading of the client's
> money for a share of profits, or the bot is later offered to other
> investors. That can look like asset management or advice and may need
> a licence.
>
> **Action:** get a short legal opinion before live trading, and write
> the chosen setup into the contract. Also confirm the exchange is
> allowed to serve Kenyan users and how trading profits are taxed.

## 3.5 Budget and timeline

<table>
<colgroup>
<col style="width: 21%" />
<col style="width: 30%" />
<col style="width: 47%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>Item</p>
</blockquote></th>
<th>Estimate</th>
<th><blockquote>
<p>Notes</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p>Build time</p>
</blockquote></td>
<td>~18 weeks (9 two-week sprints)</td>
<td><blockquote>
<p>One developer; see the roadmap in section 6</p>
</blockquote></td>
</tr>
<tr class="even">
<td><blockquote>
<p>AWS running cost</p>
</blockquote></td>
<td>~$25–60/month</td>
<td><blockquote>
<p>See section 8.4</p>
</blockquote></td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Exchange fees</p>
</blockquote></td>
<td>~0.05–0.1% per trade</td>
<td><blockquote>
<p>Varies by exchange and volume; included in all backtests</p>
</blockquote></td>
</tr>
<tr class="even">
<td><blockquote>
<p>Starting live capital</p>
</blockquote></td>
<td>Client decides</td>
<td><blockquote>
<p>Recommend a small amount first (stage 4)</p>
</blockquote></td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Development fee</p>
</blockquote></td>
<td>To agree</td>
<td><blockquote>
<p>Open question for the developer and client</p>
</blockquote></td>
</tr>
</tbody>
</table>

## 3.6 Phase 1 deliverables

> Signed scope and this document
>
> Exchange chosen and account verified (KYC) by the client
>
> Risk limits agreed in writing: maximum drawdown, daily loss limit,
> risk per trade, profitsplit ratio
>
> Legal setup decided (3.4)
>
> Payment terms and milestones agreed

# 4. SDLC Phase 2 — Requirements

Version 1 has 16 modules. The 28 Must-have requirements below define it;
the Should and Could items are scheduled for later sprints or version 2.

## 4.1 Functional requirements

<table>
<colgroup>
<col style="width: 10%" />
<col style="width: 17%" />
<col style="width: 60%" />
<col style="width: 11%" />
</colgroup>
<thead>
<tr class="header">
<th>ID</th>
<th>Module</th>
<th><blockquote>
<p>Requirement</p>
</blockquote></th>
<th><blockquote>
<p>Priority</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>FR-01</td>
<td>Auth</td>
<td><blockquote>
<p>Admin login with email, password and 2FA (TOTP)</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-02</td>
<td>Auth</td>
<td><blockquote>
<p>Role-based access: Owner (client, view + approve), Admin
(developer)</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-03</td>
<td>Exchange</td>
<td><blockquote>
<p>Connect one exchange account through a tradeonly API key, encrypted
at rest</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-04</td>
<td>Exchange</td>
<td><blockquote>
<p>Check key permissions on connect, and refuse any key with withdrawals
enabled</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-05</td>
<td>Market data</td>
<td><blockquote>
<p>Stream live prices by WebSocket and store 1m/5m/1h/1d candles</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-06</td>
<td>Market data</td>
<td><blockquote>
<p>Download 3+ years of past candles for backtesting</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-07</td>
<td>Dashboard</td>
<td><blockquote>
<p>Live price tiles, candlestick charts, portfolio value, open
trades</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-08</td>
<td>Dashboard</td>
<td><blockquote>
<p>Performance view: equity curve, profit and loss by day/week/month,
win rate, drawdown</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-09</td>
<td>Dashboard</td>
<td><blockquote>
<p>Capital view: starting capital, trading balance, ringfenced profits,
kill-switch level</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
</tbody>
</table>

<table>
<colgroup>
<col style="width: 10%" />
<col style="width: 17%" />
<col style="width: 60%" />
<col style="width: 11%" />
</colgroup>
<thead>
<tr class="header">
<th>ID</th>
<th>Module</th>
<th><blockquote>
<p>Requirement</p>
</blockquote></th>
<th><blockquote>
<p>Priority</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>FR-10</td>
<td>Strategy</td>
<td><blockquote>
<p>Built-in strategies: Grid, DCA (capped safety orders),
Trend/indicator (EMA, RSI, MACD)</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-11</td>
<td>Strategy</td>
<td><blockquote>
<p>Configure each strategy's pairs, parameters and capital allocation
from the UI</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-12</td>
<td>Strategy</td>
<td><blockquote>
<p>Market-regime detector (trending up, trending down, ranging, high
volatility) that enables or pauses strategies</p>
</blockquote></td>
<td><blockquote>
<p>Should</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-13</td>
<td>ML</td>
<td><blockquote>
<p>Model scores each signal (probability of profit); trade only above a
threshold</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-14</td>
<td>ML</td>
<td><blockquote>
<p>Scheduled retraining (weekly) with walk-forward validation; new model
goes live only if it beats the current one</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-15</td>
<td>ML</td>
<td><blockquote>
<p>Model registry: version, training dates, metrics, rollback</p>
</blockquote></td>
<td><blockquote>
<p>Should</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-16</td>
<td>Backtest</td>
<td><blockquote>
<p>Run any strategy on past data, including fees and slippage; report
metrics</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-17</td>
<td>Backtest</td>
<td><blockquote>
<p>Walk-forward and out-of-sample reports</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-18</td>
<td>Paper</td>
<td><blockquote>
<p>Paper-trading mode with live prices and simulated fills</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-19</td>
<td>Execution</td>
<td><blockquote>
<p>Place, track, amend and cancel orders; handle partial fills;
reconcile with the exchange</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-20</td>
<td>Execution</td>
<td><blockquote>
<p>Every entry has a stop-loss placed on the exchange where
supported</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-21</td>
<td>Risk</td>
<td><blockquote>
<p>Risk per trade at most 1% of equity (configurable)</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-22</td>
<td>Risk</td>
<td><blockquote>
<p>Daily loss limit (e.g. 3%): stop new entries until the next day</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-23</td>
<td>Risk</td>
<td><blockquote>
<p>Capital-floor kill switch: if equity falls below the agreed floor,
close positions, halt and alert</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-24</td>
<td>Risk</td>
<td><blockquote>
<p>Exposure caps: maximum open trades, maximum % per coin, spot only (no
leverage)</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>ID</td>
<td>Module</td>
<td><blockquote>
<p>Requirement</p>
</blockquote></td>
<td><blockquote>
<p>Priority</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-25</td>
<td>Risk</td>
<td><blockquote>
<p>Pause trading on abnormal conditions: price gap above X%, exchange
errors, stale data</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-26</td>
<td>Capital</td>
<td><blockquote>
<p>Profit split on a schedule (e.g. weekly): X% to the ring-fenced
vault, the rest added to the trading base</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-27</td>
<td>Capital</td>
<td><blockquote>
<p>The vault balance is never allocated to trades; the client withdraws
it manually</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-28</td>
<td>Alerts</td>
<td><blockquote>
<p>Telegram and email alerts: trades, daily summary, limit hits, errors,
kill switch</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-29</td>
<td>Control</td>
<td><blockquote>
<p>Emergency stop button (web + Telegram /stop) that cancels orders and
halts the bot</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-30</td>
<td>Reports</td>
<td><blockquote>
<p>Monthly PDF/CSV report: trades, fees, profit and loss, vault
transfers</p>
</blockquote></td>
<td><blockquote>
<p>Should</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-31</td>
<td>Audit</td>
<td><blockquote>
<p>Append-only log of every signal, decision, order and config
change</p>
</blockquote></td>
<td><blockquote>
<p>Must</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-32</td>
<td>Admin</td>
<td><blockquote>
<p>Strategy and risk config changes need Owner approval to go live</p>
</blockquote></td>
<td><blockquote>
<p>Should</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>FR-33</td>
<td>Strategy</td>
<td><blockquote>
<p>TradingView webhook signals as an extra input</p>
</blockquote></td>
<td><blockquote>
<p>Could</p>
</blockquote></td>
</tr>
<tr class="even">
<td>FR-34</td>
<td>Exchange</td>
<td><blockquote>
<p>Second exchange support</p>
</blockquote></td>
<td><blockquote>
<p>Could</p>
</blockquote></td>
</tr>
</tbody>
</table>

## 4.2 How capital protection and compounding work

These are the rules FR-21 to FR-27 enforce. The client sets the numbers
in Phase 1.

> **Starting capital (C0):** the amount deposited for trading, e.g.
> \$1,000.
>
> **Capital floor:** C0 × (1 − maximum drawdown). With a 10% limit, the
> floor is \$900. If equity touches it, the bot closes everything and
> stops until the client restarts it manually.
>
> **Trading base (B):** the capital the bot may use. It starts at C0.
>
> **Weekly profit split:** profit P = equity − B. If P \> 0, move e.g.
> 50% of P to the vault and add the other 50% to B, which compounds. If
> P ≤ 0, nothing moves.
>
> **Vault:** USDT the bot is forbidden to trade. The client withdraws it
> from the exchange whenever he likes, because the bot's key cannot
> withdraw.
>
> **Ratchet (optional):** after each split, raise the floor to protect
> part of the new base, so locked-in gains are also protected.

Position size is set by how far the stop-loss is from the entry, so a
stopped-out trade loses no more than the risk budget:

> \text{position size} = \frac{\text{equity} \times \text{risk per
> trade}}
>
> {\text{entry price} - \text{stop price}}

Example: \$1,000 equity, 1% risk, BTC entry \$60,000, stop \$58,800.
Size = \$10 ÷ \$1,200 = 0.0083 BTC (about \$500 of BTC). If the stop is
hit, the loss is about \$10 plus fees. A price gap can still cause a
bigger loss, which is why the daily limit and kill switch exist.

## 4.3 Non-functional requirements

<table>
<colgroup>
<col style="width: 12%" />
<col style="width: 21%" />
<col style="width: 65%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>ID</p>
</blockquote></th>
<th><blockquote>
<p>Category</p>
</blockquote></th>
<th>Requirement</th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p>NFR-01</p>
</blockquote></td>
<td><blockquote>
<p>Availability</p>
</blockquote></td>
<td>Bot uptime of at least 99.5% a month; auto-restart on crash; open
orders reconciled after restart</td>
</tr>
<tr class="even">
<td><blockquote>
<p>NFR-02</p>
</blockquote></td>
<td><blockquote>
<p>Latency</p>
</blockquote></td>
<td>Signal-to-order under 2 s for candle-based strategies (we are not
doing high-frequency trading)</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>NFR-03</p>
</blockquote></td>
<td><blockquote>
<p>Security</p>
</blockquote></td>
<td>Secrets in AWS Secrets Manager; TLS everywhere; 2FA; least-privilege
IAM; no withdrawal permission</td>
</tr>
<tr class="even">
<td><blockquote>
<p>NFR-04</p>
</blockquote></td>
<td><blockquote>
<p>Security</p>
</blockquote></td>
<td>Exchange key locked to the server's static IP (Elastic IP
whitelist)</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>NFR-05</p>
</blockquote></td>
<td><blockquote>
<p>Reliability</p>
</blockquote></td>
<td>Server clock synced by NTP; exchange rate limits respected; retries
with backoff</td>
</tr>
<tr class="even">
<td><blockquote>
<p>NFR-06</p>
</blockquote></td>
<td><blockquote>
<p>Auditability</p>
</blockquote></td>
<td>Every trade traceable to the signal, model version and config that
caused it</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>NFR-07</p>
</blockquote></td>
<td><blockquote>
<p>Data</p>
</blockquote></td>
<td>Daily encrypted database backups to S3, kept for 90 days</td>
</tr>
<tr class="even">
<td><blockquote>
<p>NFR-08</p>
</blockquote></td>
<td><blockquote>
<p>Usability</p>
</blockquote></td>
<td>Dashboard usable on a phone browser; key numbers visible without
scrolling</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>ID</p>
</blockquote></td>
<td><blockquote>
<p>Category</p>
</blockquote></td>
<td>Requirement</td>
</tr>
<tr class="even">
<td><blockquote>
<p>NFR-09</p>
</blockquote></td>
<td><blockquote>
<p>Cost</p>
</blockquote></td>
<td>AWS spend under $60/month in version 1</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>NFR-10</p>
</blockquote></td>
<td><blockquote>
<p>Maintainability</p>
</blockquote></td>
<td>Dockerised; infrastructure as code; 80%+ test coverage on the risk
module</td>
</tr>
</tbody>
</table>

# 

# 

# 5. SDLC Phase 3 — System design

The system is six services in Docker on one AWS server, with a managed
database. The risk engine sits between every signal and the exchange, so
no strategy or model can place an order the risk rules have not
approved.

## 5.1 Architecture

<img src="media/image1.jpg" style="width:7in;height:4.92708in" />

system architecture · 6 services, 4 AWS stores

Market data flows from the exchange into the trading engine. Each signal
is scored by the ML filter and then checked by the risk and capital
engine, and only approved orders go back to the exchange. The dashboard
and Telegram give the client visibility and an emergency stop.

## 5.2 Technology stack

<table>
<colgroup>
<col style="width: 19%" />
<col style="width: 40%" />
<col style="width: 40%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>Layer</p>
</blockquote></th>
<th><blockquote>
<p>Choice</p>
</blockquote></th>
<th>Why</th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p>Trading engine</p>
</blockquote></td>
<td><blockquote>
<p>Python 3.12 + Freqtrade (uses the CCXT exchange library)</p>
</blockquote></td>
<td>Tested exchange connectors, backtesting, dry-run, FreqAI</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Custom</p>
<p>services</p>
</blockquote></td>
<td><blockquote>
<p>Python, FastAPI</p>
</blockquote></td>
<td>Same language as the engine; fast async API</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>ML</p>
</blockquote></td>
<td><blockquote>
<p>pandas, scikit-learn, LightGBM, FreqAI; Optuna for tuning</p>
</blockquote></td>
<td>LightGBM is fast and strong on tabular features; FreqAI handles
retraining</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Database</p>
</blockquote></td>
<td><blockquote>
<p>PostgreSQL (AWS RDS or on the server), with the TimescaleDB extension
for candles</p>
</blockquote></td>
<td>Reliable for trades and audit; Timescale makes time-series queries
fast</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Cache / queue</p>
</blockquote></td>
<td><blockquote>
<p>Redis</p>
</blockquote></td>
<td>Live prices, pub/sub between services, job queue</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Frontend</p>
</blockquote></td>
<td><blockquote>
<p>React + Next.js, TypeScript,</p>
<p>Tailwind, TradingView Lightweight</p>
<p>Charts</p>
</blockquote></td>
<td>Fast dashboard; professional candlestick charts</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Real-time</p>
</blockquote></td>
<td><blockquote>
<p>WebSockets (FastAPI → browser)</p>
</blockquote></td>
<td>Live prices and trades without refreshing</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Alerts</p>
</blockquote></td>
<td><blockquote>
<p>Telegram Bot API (built into Freqtrade), AWS SES email</p>
</blockquote></td>
<td>Instant phone alerts plus remote /stop</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Infrastructure</p>
</blockquote></td>
<td><blockquote>
<p>Docker Compose, Terraform</p>
</blockquote></td>
<td>Repeatable, versioned infrastructure</td>
</tr>
<tr class="even">
<td><blockquote>
<p>CI/CD</p>
</blockquote></td>
<td><blockquote>
<p>GitHub Actions → Amazon ECR →</p>
<p>EC2</p>
</blockquote></td>
<td>Tests run on every push; one-click deploys</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Monitoring</p>
</blockquote></td>
<td><blockquote>
<p>CloudWatch, Grafana + Prometheus (optional)</p>
</blockquote></td>
<td>Metrics, logs, alarms</td>
</tr>
</tbody>
</table>

## 5.3 Main data model

<table>
<colgroup>
<col style="width: 23%" />
<col style="width: 41%" />
<col style="width: 34%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>Table</p>
</blockquote></th>
<th><blockquote>
<p>Key fields</p>
</blockquote></th>
<th>Purpose</th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p>users</p>
</blockquote></td>
<td><blockquote>
<p>id, email, role, password_hash, totp_secret</p>
</blockquote></td>
<td>Login and roles</td>
</tr>
<tr class="even">
<td><blockquote>
<p>exchange_accounts</p>
</blockquote></td>
<td><blockquote>
<p>id, exchange, encrypted_key_ref, permissions_checked_at</p>
</blockquote></td>
<td>Link to the Secrets Manager entry; no raw keys in the DB</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>candles</p>
</blockquote></td>
<td><blockquote>
<p>pair, timeframe, ts, open, high, low, close, volume</p>
</blockquote></td>
<td>Market history (Timescale hypertable)</td>
</tr>
<tr class="even">
<td><blockquote>
<p>strategies</p>
</blockquote></td>
<td><blockquote>
<p>id, type, pairs, params_json, allocation_pct, status</p>
</blockquote></td>
<td>Strategy configuration</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>signals</p>
</blockquote></td>
<td><blockquote>
<p>id, strategy_id, pair, side, ts, model_version, score, decision,
reason</p>
</blockquote></td>
<td>Every signal and whether risk approved it</td>
</tr>
<tr class="even">
<td><blockquote>
<p>orders / trades</p>
</blockquote></td>
<td><blockquote>
<p>id, signal_id, exchange_order_id, side, qty, price, fee, status,</p>
<p>stop_price</p>
</blockquote></td>
<td>Execution record</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>capital_ledger</p>
</blockquote></td>
<td><blockquote>
<p>ts, type (deposit, profit_split, vault, compounding), amount,
base_after, floor_after</p>
</blockquote></td>
<td>Full history of capital, vault and floor</td>
</tr>
<tr class="even">
<td><blockquote>
<p>risk_events</p>
</blockquote></td>
<td><blockquote>
<p>ts, rule, value, threshold, action</p>
</blockquote></td>
<td>Limit hits, pauses, kill switch</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>models</p>
</blockquote></td>
<td><blockquote>
<p>version, trained_from, trained_to, metrics_json, status</p>
</blockquote></td>
<td>ML model registry</td>
</tr>
<tr class="even">
<td><blockquote>
<p>audit_log</p>
</blockquote></td>
<td><blockquote>
<p>ts, actor, action, before_json, after_json</p>
</blockquote></td>
<td>Append-only change history</td>
</tr>
</tbody>
</table>

## 5.4 ML / AI design

The model is a **filter**, not the decision-maker. A strategy proposes a
trade, the model estimates the chance it reaches take-profit before
stop-loss, and only trades above a threshold (e.g. 0.6) go to the risk
engine. This keeps behaviour explainable and limits the damage a bad
model can do.

1.  **Target (label):** for each signal, did price hit +TP% before −SL%
    within N candles? (triple-barrier labelling, 1 = yes)

2.  **Features:** returns over several windows, volatility (ATR), RSI,
    MACD, EMA distances, volume change, order-book imbalance, BTC trend
    (for altcoins), time of day and day of week, and regime label.

3.  **Models:** start with LightGBM classification as the baseline; try
    logistic regression as a simple benchmark. Only consider LSTM or
    Transformer models later, if they beat LightGBM out of sample.

4.  **Validation:** walk-forward training (e.g. train 12 months, test
    the next 1 month, roll forward) with purged gaps to stop data
    leaking from the future. Track precision, profit factor after fees
    and maximum drawdown, not just accuracy.

5.  **Regime detector:** volatility and trend rules (ADX, ATR
    percentile) first; a Hidden Markov Model is optional later.

6.  **Retraining:** weekly via FreqAI. The new model goes live only if
    its out-of-sample results beat the current model; otherwise the
    system keeps the current one and alerts.

7.  **Drift monitoring:** if live win rate or feature distributions move
    far from the validation figures, the model is switched off and plain
    rules continue.

Large language models (chat AI) are **not** used to make trading
decisions. They can be added later for plain-English report summaries.

## 5.5 Risk and capital engine (core logic)

The engine is a separate service with its own tests, and it runs these
checks in order on every proposed order:

1.  Is trading enabled (no kill switch, no manual stop, no pause)?

2.  Is the data fresh (last price under 30 s old) and the exchange
    healthy? 3. Is equity above the capital floor and today's loss below
    the daily limit?

<!-- -->

4.  Do open trades, per-coin exposure and the cash buffer stay within
    caps?

5.  Size the position with the formula in 4.2 and round it to exchange
    limits.

6.  Attach a stop-loss and take-profit, and send the order.

Any "no" rejects the order and logs a risk_event. Breaking the floor
triggers the kill switch: cancel open orders, market-sell positions to
USDT, halt, alert. Only an Owner can restart, from the dashboard.

## 5.6 Security design

> Exchange API key: **trading + read only, withdrawals disabled**,
> locked to the server's Elastic IP. The bot checks the permissions at
> startup and refuses to run if withdrawal is enabled.
>
> Use a dedicated exchange sub-account for the bot where the exchange
> offers one, holding only the trading capital.
>
> Secrets in AWS Secrets Manager, encrypted with KMS; never in code, Git
> or logs.
>
> Server: no public SSH (access through AWS SSM Session Manager); only
> port 443 is open, behind a load balancer or Nginx with TLS.
>
> Dashboard: HTTPS, 2FA, rate-limited login, short sessions.
>
> Rotate keys every 90 days; alert on any API-key change or failed-login
> spike.
>
> Dependency scanning (Dependabot, pip-audit) and container image
> scanning in CI.

# 6. SDLC Phase 4 — Development plan

The build runs as nine two-week sprints (about 18 weeks), grouped into
five stages. Each stage ends at a gate the client signs off. Real money
first enters at Sprint 8, after paper trading passes.

## 6.1 Roadmap

<img src="media/image2.jpg" style="width:7in;height:2.64583in" />

development roadmap · 5 stages, 4 gates

Weeks are estimates for one developer. A stage starts only after the
gate before it passes (criteria in section 7.3), so a failed gate moves
the dates, not the standard.

## 6.2 Sprint backlog

<table>
<colgroup>
<col style="width: 9%" />
<col style="width: 10%" />
<col style="width: 41%" />
<col style="width: 38%" />
</colgroup>
<thead>
<tr class="header">
<th>Sprint</th>
<th><blockquote>
<p>Weeks</p>
</blockquote></th>
<th><blockquote>
<p>Build</p>
</blockquote></th>
<th><blockquote>
<p>Done when</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>1</td>
<td><blockquote>
<p>1–2</p>
</blockquote></td>
<td><blockquote>
<p>Repo, Docker Compose, CI pipeline, Postgres/Timescale, Freqtrade
installed; exchange sandbox/testnet keys; candle downloader</p>
</blockquote></td>
<td><blockquote>
<p>3 years of candles stored for the chosen pairs; CI is green</p>
</blockquote></td>
</tr>
<tr class="even">
<td>2</td>
<td><blockquote>
<p>3–4</p>
</blockquote></td>
<td><blockquote>
<p>FastAPI backend, auth + 2FA, WebSocket price stream, React dashboard
(prices, charts, portfolio read-only)</p>
</blockquote></td>
<td><blockquote>
<p>Client can log in and watch live prices and balances</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>3</td>
<td><blockquote>
<p>5–6</p>
</blockquote></td>
<td><blockquote>
<p>Strategies: Grid, capped DCA, EMA/RSI trend; fee and slippage model;
backtest runner + reports in the UI</p>
</blockquote></td>
<td><blockquote>
<p>Backtest of each strategy shows equity curve, drawdown, profit
factor</p>
</blockquote></td>
</tr>
<tr class="even">
<td>4</td>
<td><blockquote>
<p>7–8</p>
</blockquote></td>
<td><blockquote>
<p>Risk and capital engine (5.5), capital ledger, profit split, kill
switch; full unit tests</p>
</blockquote></td>
<td><blockquote>
<p>Risk tests pass at 80%+ coverage; simulated crash correctly triggers
the kill switch</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>5</td>
<td><blockquote>
<p>9–10</p>
</blockquote></td>
<td><blockquote>
<p>ML: feature pipeline, labelling, LightGBM filter, walk-forward
validation, model registry; regime detector</p>
</blockquote></td>
<td><blockquote>
<p>Walk-forward report: ML-filtered strategy beats the unfiltered one
out of sample, or is dropped</p>
</blockquote></td>
</tr>
<tr class="even">
<td>6</td>
<td><blockquote>
<p>11–12</p>
</blockquote></td>
<td><blockquote>
<p>Paper trading on AWS (dry-run), Telegram and email alerts, emergency
stop, audit log</p>
</blockquote></td>
<td><blockquote>
<p>Paper bot running 24/7 on AWS; alerts arrive on the client's
phone</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>7</td>
<td><blockquote>
<p>13–14</p>
</blockquote></td>
<td><blockquote>
<p>Paper trading continues (4+ weeks in total); fix issues; reports;
security hardening; pen-test checklist</p>
</blockquote></td>
<td><blockquote>
<p>Paper results within tolerance of backtest (section 7.3)</p>
</blockquote></td>
</tr>
<tr class="even">
<td>8</td>
<td><blockquote>
<p>15–16</p>
</blockquote></td>
<td><blockquote>
<p>Live trading with small capital; reconciliation checks; daily
review</p>
</blockquote></td>
<td><blockquote>
<p>2+ weeks live with no unhandled errors; limits behave as designed</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>9</td>
<td><blockquote>
<p>17–18</p>
</blockquote></td>
<td><blockquote>
<p>Scale capital per the client's decision; weekly retraining automated;
handover docs, runbook, training session</p>
</blockquote></td>
<td><blockquote>
<p>Client signs acceptance; maintenance plan begins</p>
</blockquote></td>
</tr>
</tbody>
</table>

## 6.3 Module-by-module build guide

1.  **Project setup**

    1.  Create a monorepo: /engine (Freqtrade user_data, strategies),
        /api (FastAPI), /web (Next.js), /ml, /infra (Terraform), /docs.

    2.  Write docker-compose.yml with services: engine, api, risk,
        ml-worker, web, redis, postgres.

    3.  Add GitHub Actions: lint (ruff, eslint), tests (pytest, vitest),
        build images, push to

> ECR.

2.  **Market data**

    1.  Use the Freqtrade download-data command (or CCXT) to fetch OHLCV
        for each pair and timeframe into Timescale.

    2.  Open an exchange WebSocket for live tickers and publish to
        Redis; the API relays

> them to browsers.

3.  **Strategies**

    1.  Write each strategy as a Freqtrade IStrategy class with
        entry/exit rules and a fixed stoploss.

    2.  Cap DCA at a maximum number of safety orders and a total size,
        so it cannot average down forever.

    3.  Grid: set the range from recent ATR, and pause the grid when
        price leaves the range

> for more than N candles.

4.  **Risk and capital engine**

    1.  Hook in through Freqtrade callbacks (custom_stake_amount,
        confirm_trade_entry,

> custom_stoploss) so every order passes our checks.

2.  Run the weekly profit split as a scheduled job that writes to
    capital_ledger and updates the base, the floor and the vault.

3.  Kill switch: a watcher checks equity every 10 s; on breach it calls
    Freqtrade's forceexit for all trades and stop, then alerts.

<!-- -->

5.  **ML pipeline**

    1.  Build features in FreqAI's feature-engineering hooks; label with
        the triple-barrier method.

    2.  Train LightGBM; save the model plus metrics to S3 and the models
        table.

    3.  Score each signal in confirm_trade_entry, and reject it below
        the threshold.

6.  **API and dashboard**

    1.  Endpoints: /auth, /prices, /portfolio, /trades, /strategies,
        /backtests, /risk, /capital, /models, /control/stop.

    2.  Pages: Overview, Markets, Trades, Strategies, Backtests, Risk
        and Capital, Models, Settings, Audit log.

7.  **Alerts and control**

    1.  Enable Freqtrade's Telegram module for /status, /profit, /stop,
        /balance.

    2.  Send email through AWS SES for daily summaries and critical
        events.

8.  **Deployment**

    1.  Terraform: VPC, EC2 with Elastic IP, RDS (or local Postgres),
        Secrets Manager, S3, CloudWatch alarms, SES.

    2.  Deploy with a GitHub Actions job using AWS SSM (no SSH).

# 7. SDLC Phase 5 — Testing

A strategy reaches real money only after passing four gates in order:
backtest, walkforward, paper trading, then small live trading. Software
tests run alongside, and the risk engine has the strictest bar.

## 7.1 Software testing

<table>
<colgroup>
<col style="width: 17%" />
<col style="width: 47%" />
<col style="width: 35%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>Level</p>
</blockquote></th>
<th>What is tested</th>
<th><blockquote>
<p>Tools</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p>Unit</p>
</blockquote></td>
<td><p>Position sizing, stop placement, limits,</p>
<p>profit split, floor ratchet, rounding to exchange rules</p></td>
<td><blockquote>
<p>pytest, hypothesis (propertybased)</p>
</blockquote></td>
</tr>
<tr class="even">
<td><blockquote>
<p>Integration</p>
</blockquote></td>
<td>Engine ↔︎ risk ↔︎ database ↔︎ exchange testnet; order lifecycle
including partial fills and cancels</td>
<td><blockquote>
<p>pytest + exchange testnet</p>
</blockquote></td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Failure / chaos</p>
</blockquote></td>
<td>Exchange timeout, rate-limit errors, WebSocket drop, stale prices,
server restart mid-trade, database outage</td>
<td><blockquote>
<p>Fault injection scripts</p>
</blockquote></td>
</tr>
<tr class="even">
<td><blockquote>
<p>Kill-switch drill</p>
</blockquote></td>
<td>Simulated crash to the floor: bot must exit, halt and alert within
60 s</td>
<td><blockquote>
<p>Scripted price feed</p>
</blockquote></td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Level</p>
</blockquote></td>
<td>What is tested</td>
<td><blockquote>
<p>Tools</p>
</blockquote></td>
</tr>
<tr class="even">
<td><blockquote>
<p>Security</p>
</blockquote></td>
<td>Key permission check, IP whitelist, 2FA, dependency and image scans,
OWASP Top 10 on the dashboard</td>
<td><blockquote>
<p>pip-audit, Trivy, OWASP ZAP</p>
</blockquote></td>
</tr>
<tr class="odd">
<td><blockquote>
<p>UI</p>
</blockquote></td>
<td>Dashboard flows, emergency-stop button</td>
<td><blockquote>
<p>Playwright</p>
</blockquote></td>
</tr>
</tbody>
</table>

## 7.2 Strategy validation

1.  **Backtest:** at least 3 years of data, including a bear market
    (e.g. 2022) and a sideways period, with real fees and slippage.
    Reject a strategy if its maximum drawdown exceeds the client's
    limit.

2.  **Walk-forward:** at least 5 rolling in-sample/out-of-sample cycles.
    Parameters must stay stable across windows; if the best settings
    jump around, treat the strategy as overfitted.

3.  **Keep it simple:** few tuned parameters per strategy; be suspicious
    of any backtest that looks too smooth.

4.  **Monte Carlo:** shuffle trade order and resample to estimate a
    realistic worst-case drawdown.

## 7.3 Go-live gates

<table>
<colgroup>
<col style="width: 30%" />
<col style="width: 53%" />
<col style="width: 15%" />
</colgroup>
<thead>
<tr class="header">
<th>Gate</th>
<th><blockquote>
<p>Pass criteria</p>
</blockquote></th>
<th><blockquote>
<p>Decides</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>G1 Backtest → Walkforward</td>
<td><blockquote>
<p>Profit factor &gt; 1.2 after fees; maximum drawdown &lt; agreed
limit; 100+ trades</p>
</blockquote></td>
<td><blockquote>
<p>Developer</p>
</blockquote></td>
</tr>
<tr class="even">
<td>G2 Walk-forward → Paper</td>
<td><blockquote>
<p>Profitable in most out-of-sample windows; stable parameters</p>
</blockquote></td>
<td><blockquote>
<p>Developer</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>G3 Paper → Small live</td>
<td><blockquote>
<p>4+ weeks paper; results within tolerance of backtest; zero unhandled
errors; kill-switch drill passed</p>
</blockquote></td>
<td><blockquote>
<p>Client signs</p>
</blockquote></td>
</tr>
<tr class="even">
<td>G4 Small live → Scale up</td>
<td><blockquote>
<p>4+ weeks live with small capital; slippage and fees as modelled;
limits worked as designed</p>
</blockquote></td>
<td><blockquote>
<p>Client signs</p>
</blockquote></td>
</tr>
</tbody>
</table>

These thresholds are starting points for the client to confirm in
Phase 1. Passing them lowers risk but does not guarantee future profit.

# 8. SDLC Phase 6 — Deployment on AWS

Version 1 runs on one Graviton (ARM) EC2 server with a fixed Elastic IP,
Secrets Manager, S3 backups and CloudWatch alarms. That costs about \$35
a month, or about \$60 with a managed RDS database. Paper trading
(Sprint 6) is deployed the same way as live trading, so going live is a
configuration change, not a new deployment.

## 8.1 Region choice

Pick the region by the exchange, not by distance to Kenya. Some
exchanges block certain countries' IPs (for example, Binance.com does
not serve US users), so avoid US regions unless the exchange allows
them. Good defaults are Ireland (eu-west-1) or Singapore
(apsoutheast-1). Measure API latency from each candidate before
deciding, and confirm the exchange's terms allow access from that
region.

## 8.2 Infrastructure

<table>
<colgroup>
<col style="width: 18%" />
<col style="width: 41%" />
<col style="width: 40%" />
</colgroup>
<thead>
<tr class="header">
<th><blockquote>
<p>Component</p>
</blockquote></th>
<th><blockquote>
<p>AWS service</p>
</blockquote></th>
<th>Notes</th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><blockquote>
<p>App server</p>
</blockquote></td>
<td><blockquote>
<p>EC2 t4g.medium (2 vCPU, 4 GiB) running Docker Compose</p>
</blockquote></td>
<td>Runs engine, risk, API, web, Redis, ML worker; t4g.small is enough
before ML</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Static IP</p>
</blockquote></td>
<td><blockquote>
<p>Elastic IP</p>
</blockquote></td>
<td>The exchange key is whitelisted to this IP only</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Database</p>
</blockquote></td>
<td><blockquote>
<p>PostgreSQL on the server (v1) or RDS db.t4g.small (v1.1)</p>
</blockquote></td>
<td>RDS adds automated backups and failover options</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Secrets</p>
</blockquote></td>
<td><blockquote>
<p>Secrets Manager + KMS</p>
</blockquote></td>
<td>Exchange keys, DB password, Telegram token</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Storage</p>
</blockquote></td>
<td><blockquote>
<p>S3</p>
</blockquote></td>
<td>DB backups, models, reports; versioning on</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Logs and alarms</p>
</blockquote></td>
<td><blockquote>
<p>CloudWatch Logs + Alarms</p>
</blockquote></td>
<td>CPU, memory, disk, bot heartbeat, error rate</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Email</p>
</blockquote></td>
<td><blockquote>
<p>SES</p>
</blockquote></td>
<td>Daily summaries and alerts</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Access</p>
</blockquote></td>
<td><blockquote>
<p>SSM Session Manager</p>
</blockquote></td>
<td>No public SSH port</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>HTTPS</p>
</blockquote></td>
<td><blockquote>
<p>Nginx + Let's Encrypt, or an ALB + ACM certificate</p>
</blockquote></td>
<td>Dashboard on a custom domain</td>
</tr>
<tr class="even">
<td><blockquote>
<p>Component</p>
</blockquote></td>
<td><blockquote>
<p>AWS service</p>
</blockquote></td>
<td>Notes</td>
</tr>
<tr class="odd">
<td><blockquote>
<p>Images</p>
</blockquote></td>
<td><blockquote>
<p>ECR</p>
</blockquote></td>
<td>Built by GitHub Actions</td>
</tr>
</tbody>
</table>

## 8.3 CI/CD pipeline

1.  Push to GitHub → Actions runs lint, unit tests, risk-engine tests
    and security scans.

2.  On the main branch: build ARM64 Docker images and push them to ECR.

3.  Deploy job uses SSM to pull the new images on EC2 and restart the
    services one at a time.

4.  A post-deploy health check confirms the bot heartbeat and exchange
    connection; if it fails, roll back to the previous image tag
    automatically.

5.  Trading strategy or risk-config changes deploy in paper mode first,
    and switch to live only after Owner approval (FR-32).

## 8.4 Monthly cost estimate (approximate, on-demand)

| Item                              | Estimate (USD/month) |
|-----------------------------------|----------------------|
| EC2 t4g.medium                    | ~25                  |
| EBS 30 GB gp3 storage             | ~2.5                 |
| Public IPv4 / Elastic IP          | ~3.7                 |
| Secrets Manager (3 secrets)       | ~1.2                 |
| CloudWatch, S3, SES               | ~3–5                 |
| **Total, Postgres on the server** | **~35**              |
| Optional RDS db.t4g.small         | +~23–25              |
| **Total with RDS**                | **~60**              |

Prices from
[<u>Holori</u>](https://calculator.holori.com/aws/ec2/t4g.small) and
[<u>CloudOptimo</u>](https://costcalc.cloudoptimo.com/aws-pricing-calculator/ec2/t4g.small)
(t4g.small is \$0.0168/hr in us-east-1 and slightly more in Ireland),
and [<u>Holori
RDS</u>](https://calculator.holori.com/aws/rds/db.t4g.small)
(\$0.032/hr).
[<u>AWS</u>](https://aws.amazon.com/ec2/instance-types/t4/) offers a
t4g.small free trial of up to 750 hours a month until 31 December 2026,
which covers development and paper trading. Re-check with the AWS
Pricing Calculator for the chosen region.

# 9. SDLC Phase 7 — Operations and maintenance

After launch, the bot trades without human input, but people still need
to review it every week. The developer reviews performance and model
health weekly, the client receives daily and monthly reports, and any
critical alert gets a response within the agreed time. 9.1 What is
monitored

<table>
<colgroup>
<col style="width: 21%" />
<col style="width: 44%" />
<col style="width: 34%" />
</colgroup>
<thead>
<tr class="header">
<th>Signal</th>
<th><blockquote>
<p>Alert when</p>
</blockquote></th>
<th><blockquote>
<p>Channel</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>Bot heartbeat</td>
<td><blockquote>
<p>No heartbeat for 2 minutes</p>
</blockquote></td>
<td><blockquote>
<p>Telegram + email + CloudWatch alarm</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Equity vs floor</td>
<td><blockquote>
<p>Within 3% of the floor; floor breached (kill switch)</p>
</blockquote></td>
<td><blockquote>
<p>Telegram (urgent)</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>Daily loss limit</td>
<td><blockquote>
<p>Hit</p>
</blockquote></td>
<td><blockquote>
<p>Telegram</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Exchange API errors</td>
<td><blockquote>
<p>More than 5 in 10 minutes, or authentication errors</p>
</blockquote></td>
<td><blockquote>
<p>Telegram + email</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>Data freshness</td>
<td><blockquote>
<p>Price older than 30 s</p>
</blockquote></td>
<td><blockquote>
<p>Telegram</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Model drift</td>
<td><blockquote>
<p>Live win rate far below validation, or feature drift</p>
</blockquote></td>
<td><blockquote>
<p>Email to developer</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>Server</td>
<td><blockquote>
<p>CPU &gt; 85% for 10 min, disk &gt; 80%, memory pressure</p>
</blockquote></td>
<td><blockquote>
<p>CloudWatch alarm</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Security</td>
<td><blockquote>
<p>API key changed, failed-login spike, new IP on the exchange
account</p>
</blockquote></td>
<td><blockquote>
<p>Telegram + email</p>
</blockquote></td>
</tr>
</tbody>
</table>

## 9.2 Routine schedule

> **Daily (automatic):** summary to the client: equity, P&L, trades,
> vault balance, any limit hits.
>
> **Weekly:** profit split runs; ML retraining with automatic promotion
> only if it beats the current model; developer reviews the logs.
>
> **Monthly:** report (PDF/CSV); a review call with the client; the
> client withdraws vault profits if he wishes; check dependency updates.
>
> **Quarterly:** rotate API keys; restore a backup as a test; re-run
> walk-forward on all live strategies; review the risk limits.

## 9.3 Incident runbook

1.  **Suspected key compromise:** delete the API key on the exchange
    immediately (the client can do this from his phone), stop the bot,
    change the exchange password and 2FA, review account activity, then
    issue a new key and update Secrets Manager.

2.  **Exchange outage:** the bot pauses automatically. Stops placed on
    the exchange stay active. Resume only after positions are
    reconciled.

3.  **Kill switch triggered:** everything stays halted. Analyse the
    cause and present it to the client, who decides whether to restart,
    adjust limits or stop.

4.  **Server down:** CloudWatch auto-recovery restarts the instance;
    containers restart automatically; the bot reconciles open orders on
    start-up.

5.  **Bad deploy:** the pipeline rolls back automatically; if it
    doesn't, redeploy the last good image tag by hand.

## 9.4 Maintenance agreement (to agree)

> Monthly retainer covering monitoring, updates, retraining and incident
> response.
>
> Response targets, e.g. critical within 2 hours, others within 1
> business day.
>
> Version 2 options: second exchange, TradingView webhooks, more pairs,
> mobile app.

# 10. Risks, limitations and client expectations

The biggest risk is not a software bug. It is the expectation that the
bot cannot lose money. The client should sign the statement in 10.2
before live trading starts.

## 10.1 Risk register

<table>
<colgroup>
<col style="width: 35%" />
<col style="width: 14%" />
<col style="width: 12%" />
<col style="width: 38%" />
</colgroup>
<thead>
<tr class="header">
<th>Risk</th>
<th><blockquote>
<p>Likelihood</p>
</blockquote></th>
<th><blockquote>
<p>Impact</p>
</blockquote></th>
<th><blockquote>
<p>Mitigation</p>
</blockquote></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>Strategy stops working when the market changes</td>
<td><blockquote>
<p>High</p>
</blockquote></td>
<td><blockquote>
<p>High</p>
</blockquote></td>
<td><blockquote>
<p>Regime detection, weekly</p>
<p>retraining, drawdown limits, kill switch</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Backtest overfitting</td>
<td><blockquote>
<p>High</p>
</blockquote></td>
<td><blockquote>
<p>High</p>
</blockquote></td>
<td><blockquote>
<p>Walk-forward, simple strategies, paper and small-live gates</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>Price gaps past the stop-loss (flash crash)</td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>High</p>
</blockquote></td>
<td><blockquote>
<p>Spot only, small position sizes, daily limit, capital floor</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Risk</td>
<td><blockquote>
<p>Likelihood</p>
</blockquote></td>
<td><blockquote>
<p>Impact</p>
</blockquote></td>
<td><blockquote>
<p>Mitigation</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>API key theft</td>
<td><blockquote>
<p>Low</p>
</blockquote></td>
<td><blockquote>
<p>Very high</p>
</blockquote></td>
<td><blockquote>
<p>No withdrawal permission, IP whitelist, Secrets Manager, key
rotation</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Exchange insolvency or freeze</td>
<td><blockquote>
<p>Low</p>
</blockquote></td>
<td><blockquote>
<p>Very high</p>
</blockquote></td>
<td><blockquote>
<p>Use a large reputable exchange; client withdraws vault profits
regularly; do not keep more than needed on the exchange</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>Exchange outage or API change</td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>Auto-pause, reconciliation, pinned library versions, tests against
the testnet</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Legal / licensing change (VASP Act)</td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>High</p>
</blockquote></td>
<td><blockquote>
<p>Legal opinion before go-live; client trades his own account</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>Server or AWS failure</td>
<td><blockquote>
<p>Low</p>
</blockquote></td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>Auto-recovery, backups, stops held on the exchange</p>
</blockquote></td>
</tr>
<tr class="even">
<td>Fees eat the profits</td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>All backtests include fees and slippage; avoid over-trading</p>
</blockquote></td>
</tr>
<tr class="odd">
<td>Developer unavailable</td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>Medium</p>
</blockquote></td>
<td><blockquote>
<p>Documentation, runbook, infrastructure as code, handover session</p>
</blockquote></td>
</tr>
</tbody>
</table>

## 10.2 Client expectation statement (to sign)

> I understand that automated trading carries risk, and that no system
> can guarantee my starting capital will never be lost. The platform
> will limit losses using the risk limits I approve, currently a maximum
> drawdown of \_\_\_% (capital floor of \_\_\_ USDT), a daily loss limit
> of \_\_\_%, and risk per trade of \_\_\_%. Profits will be split
> \_\_\_% to a ringfenced vault and \_\_\_% reinvested. Past or
> simulated results do not guarantee future returns.

## 10.3 Open questions

> Which exchange will be used, and is it available to Kenyan users?
>
> Starting live capital, and the amount for the small-live stage?
>
> The client's maximum-loss limit and profit-split ratio?
>
> Who operates the bot day to day (affects VASP licensing)? Development
> fee, milestones and maintenance retainer?

## 10.4 Sources

> [<u>Freqtrade on GitHub</u>](https://github.com/freqtrade/freqtrade)
> and [<u>P</u>y<u>PI</u>;](https://pypi.org/project/freqtrade/)
> [<u>FreqAI
> docs</u>](https://codeclimate.com/github/freqtrade/freqtrade/docs/freqai.md/source)
>
> [<u>Hummin</u>g<u>bot on
> GitHub</u>](https://github.com/hummingbot/hummingbot);
> [<u>Hummin</u>g<u>bot
> architecture</u>](https://hummingbot.org/academy-content/hummingbot-architecture---part-1/)
>
> [<u>Gainium review of 3Commas</u>](https://gainium.io/review/3commas);
> [<u>Gainium on Pionex</u>](https://gainium.io/bots/pionex); [<u>Coin
> Bureau Pionex
> review</u>](https://coinbureau.com/review/pionex-review/)
>
> 3Commas API leak:
> [<u>Bleepin</u>g<u>Computer</u>,](https://www.bleepingcomputer.com/news/security/crypto-platform-3commas-admits-hackers-stole-api-keys)
> [<u>Halborn</u>,](https://halborn.com/explained-the-3commas-breach-december-2022/)
> [<u>ForkLo</u>g <u>/
> HAPI</u>](https://forklog.com/en/news/api-key-leaks-and-exchange-inaction-a-hapi-analysis-of-the-3commas-incident)
>
> API key safety: [<u>Freqtrade exchan</u>g<u>e confi</u>g
> <u>lesson</u>](https://dev.to/henry_lin_3ac6363747f45b4/lesson-21-freqtrade-exchange-api-configuration-246i)
>
> Overfitting and walk-forward: [<u>Baile</u>y <u>et al.
> summary</u>](https://backtrex.com/en/blog/probability-of-backtest-overfitting-bailey);
> [<u>arXiv 2512.12924</u>](https://arxiv.org/pdf/2512.12924)
>
> Kenya VASP Act: [<u>Ken</u>y<u>a
> Law</u>](https://new.kenyalaw.org/akn/ke/act/2025/20); [<u>CBK public
> notice</u>](https://www.centralbank.go.ke/uploads/press_releases/665231223_Public%20Notice%20on%20the%20Virtual%20Assets%20Service%20Providers%20Act%202025.pdf);
> [<u>ALN le</u>g<u>al
> alert</u>;](https://aln.africa/wp-content/uploads/2025/10/Impact-of-the-Virtual-Asset-Service-Providers-Act-2025-on-Kenyas-Digital-Asset-Ecosystem-Legal-Alert-ALN-Kenya-27102025.pdf)
> [<u>Di</u>g<u>ital Polic</u>y <u>Alert</u>
> <u>timeline</u>](https://digitalpolicyalert.org/change/13499)

AWS pricing: [<u>AWS
T4</u>g](https://aws.amazon.com/ec2/instance-types/t4/); [<u>Holori
EC2</u>](https://calculator.holori.com/aws/ec2/t4g.small); [<u>Holori
RDS</u>](https://calculator.holori.com/aws/rds/db.t4g.small);
[<u>CloudOptimo</u>](https://costcalc.cloudoptimo.com/aws-pricing-calculator/ec2/t4g.small)
