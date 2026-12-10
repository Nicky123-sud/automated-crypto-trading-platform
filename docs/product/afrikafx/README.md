# AfrikaFX master specification (10 Dec 2026)

**Status: PROPOSAL.** Written by Claude Web for the owner's review on 10 Dec 2026 from `main` at `41c58aa`.
Nothing here is an approved decision, an authorisation or a READY ticket. Where this pack differs from
[decision-register.md](../../decision-register.md), the register wins. AfrikaFX is the product name the owner
stated on 9 Dec 2026; the brand itself is specified separately (S2-15, PR #206) and is not invented here.

| # | Document | Purpose |
|---|---|---|
| 0 | [00-assessment.md](00-assessment.md) | Evidence-based assessment: what exists, what is missing, what needs correcting (answers the owner's 13 questions) |
| 1 | [01-product-requirements.md](01-product-requirements.md) | Product requirements (users, use cases, FR and NFR, exclusions, acceptance) |
| 2 | [02-functional-architecture.md](02-functional-architecture.md) | Modules, responsibilities, data flows, startup-to-report walk-through |
| 3 | [03-technical-architecture-assessment.md](03-technical-architecture-assessment.md) | Stack, execution-authority question, database, API, security, infrastructure; smallest safe changes |
| 4 | [04-capability-matrix.md](04-capability-matrix.md) | Every capability (domains A to N) against code, evidence, status and next action |
| 5 | [05-accounting-and-profit-allocation.md](05-accounting-and-profit-allocation.md) | Equity, P&L, fees, loss recovery, allocation, ledger, reconciliation |
| 6 | [06-risk-and-failure-register.md](06-risk-and-failure-register.md) | Trading, financial, operational, security, infrastructure and data risks |
| 7 | [07-testing-and-validation.md](07-testing-and-validation.md) | Test layers from unit to testnet, including financial and failure injection |
| 8 | [08-roadmap.md](08-roadmap.md) | Prioritised roadmap mapped to existing issue numbers; no duplicates |
| 9 | [09-claude-code-prompt.md](09-claude-code-prompt.md) | First implementation prompt for Claude Code, scoped to authorised tickets |
| 10 | [10-investor-description.md](10-investor-description.md) | Truthful investor-facing description |
| ADR | [ADR-014](../../adr/ADR-014-single-order-submission-authority.md) | Provisional: one order-submission authority per account (Freqtrade vs the platform's own client) |

Labels used: **VERIFIED** (read in code, tests or CI on `main`), **INFERRED**, **NOT VERIFIED**, **BLOCKED**,
**OWNER DECISION REQUIRED**. Proposed decisions are labelled **PD-1** to **PD-9**; they get real register
numbers (next free A and O numbers at recording time) only when the owner decides them.

Unchanged by this pack: the 0.5% / 2% / 10% limits and the 00:00 UTC reset, spot only on BTC/USDT, ETH/USDT
and BNB/USDT, Binance Spot Testnet and paper only, the critical-PR rule (individual review and "merge N"),
A59 pace (once recorded by PR #205), and every A37 exclusion (live mode, real money, production keys,
`terraform apply`, withdrawals, transfers).
