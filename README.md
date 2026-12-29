# Crypto Trading Platform

Single-owner automated crypto **spot** trading platform: personal use with the owner's own funds only. The repository is public for transparency and tooling (decision A11); it is not a product and accepts no third-party money.

**Current phase:** Phase 1, Foundation and financial core (Sprint 1, authorised 3 Dec 2026, decision A19). Everything runs in **dry-run or on public and testnet data**. No real-money trading, production credentials, live deployment or cloud infrastructure is authorised.

Approved risk limits: **0.5%** risk per trade, **10%** maximum drawdown (floor = starting capital × 0.90), **2%** daily loss. They are enforced in code and are controls, not guarantees.

## Start here
- [Documentation index](docs/README.md): reading order and where everything lives
- [Project master specification](docs/project/PROJECT_MASTER_SPECIFICATION.md)
- [Complete development roadmap](docs/roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md)
- [Decision register](docs/decision-register.md): wins over every other document
- [Progress register](docs/progress-register.md)
- [Development setup](docs/development/DEVELOPMENT_SETUP.md)
- Rules for Claude Code: [CLAUDE.md](CLAUDE.md). Security policy: [SECURITY.md](SECURITY.md)

## Layout

| Path | Contents |
|---|---|
| `libs/tradecore/` | Decimal money, sizing, risk ceilings, metrics, key-permission checks |
| `engine/` | Freqtrade wrapper: pre-start guard (dry-run only), candle downloader, key-check CLI |
| `db/` | Alembic migrations (TimescaleDB), append-only ledger and audit, persistent halt |
| `infra/` | Local Docker Compose stack; Terraform skeleton (validated, never applied) |
| `site/` | The public website: static pages, built and shown on your own computer only (not published) |
| `spikes/` | Evidence spikes M18 and M19 (ADR-009, ADR-010) |
| `docs/` | Specification, roadmap, ADRs, architecture, security, development, operations |

Every decision is labelled **Approved**, **Provisional** or **Open**.
