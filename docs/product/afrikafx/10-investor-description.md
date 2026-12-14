# 10. AfrikaFX: product description for investors

**Status: DRAFT for the owner's review.** Nothing in this text may be shown to investors until the owner approves
it. It describes the intended product and its current state; it is not an offer, advice or a promise of returns.

## What AfrikaFX is

AfrikaFX is an automated trading and capital-management system for cryptocurrency **spot** markets (BTC/USDT,
ETH/USDT and BNB/USDT). It watches the market around the clock, runs a small number of rule-based strategies that
have passed historical and forward testing, checks every proposed trade against independent risk rules before it
can be placed, protects each position with a stop order held on the exchange, records and reconciles every order
and fill, accounts for realised profit, and reports what it did and why.

## What it is today

AfrikaFX is **in development**. It trades only on Binance's **test network** and in simulation; no real money is
traded. Its security, login, risk-control and research foundations are built and tested; the parts that place
risk-approved orders are being completed and reviewed. No strategy has yet passed the platform's formal
validation gates, so no performance figures are presented.

## How your money is held

AfrikaFX is **non-custodial**. Each user trades their own exchange account with their own trade-only key.
AfrikaFX never holds, pools or moves anyone's funds. Keys with withdrawal or transfer permission are refused.

## How risk is managed

- At most **0.5%** of account equity is put at risk on any single trade.
- New trades stop for the rest of the day after a **2%** daily loss (reset at 00:00 UTC). Closing trades is never
  blocked.
- A **capital floor** at 90% of starting capital (a **10%** maximum drawdown limit) stops all new trades; the
  owner can also raise the floor as profits grow, never lower it.
- Any missing or uncertain information (a stale price, an unreachable exchange, a missing daily snapshot) stops
  new trades rather than guessing.
- Machine learning, when added, can only veto a trade; it can never approve one or bypass the risk rules.
- An independent watchdog and persistent emergency halts are part of the design before any real money.

These are **limits on new trading, not guarantees**. Prices can gap past a stop order, an exchange can fail, and
losses larger than these levels remain possible. AfrikaFX does not promise profit and does not promise that
capital cannot be lost.

## What happens to profit

Only **realised** profit, after fees and after any earlier losses have been recovered, is ever counted as
distributable. A configurable policy divides it into a share that stays in the account and keeps trading
(reinvestment), a reserve, and a share set aside for withdrawal. A first policy of 50% reinvestment, 30% reserve
and 20% withdrawal has been proposed; it is **not yet approved**, and each account owner approves the policy
for their own account. The system **never moves money automatically**: it calculates the amounts, and the account
owner transfers them by hand and records the transfer. Reinvested profit never raises the risk limits or
the protected starting capital automatically.

## What must happen before real money

1. Strategies pass the formal gates: multi-year backtests with doubled costs (G1), walk-forward and Monte Carlo
   tests (G2), and at least four weeks of paper trading within agreed tolerances (G3).
2. An external code review and an external penetration test, with their findings fixed.
3. A legal opinion on the Kenyan regulatory position and data protection, and tax advice.
4. A small, capped pilot on the owner's own account only, after the owner's separate written approval.
5. Other users trade real money only after that pilot and the legal work.

## What AfrikaFX does not do

No futures, margin, leverage or decentralised exchanges; no pooled or managed funds; no automatic withdrawals or
transfers; no guaranteed returns.
