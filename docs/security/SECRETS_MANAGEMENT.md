# Secrets management

## 1. Inventory

| Secret | Created by | Stored | Readable by | Never in |
|---|---|---|---|---|
| Exchange master account login and 2FA | Owner | Owner's password manager plus hardware key | Owner | Anywhere digital that Claude can reach |
| Trading sub-account key (production) | Owner, Phase 8 only | AWS Secrets Manager (platform account), pasted directly by the owner | Engine role only; Admin and deploy roles explicitly denied | Git, CI, laptop files, logs, Claude sessions |
| Binance spot **testnet** keys | Owner | Owner's machine environment (shell or `.env`, gitignored); later Secrets Manager | Engine on the owner's machine | Git, GitHub Actions secrets (testnet answers HTTP 451 to runners anyway), logs |
| Watchdog read-only key | Owner, Phase 6 | Secrets Manager (watchdog account) | Watchdog role | Platform account, Git, CI |
| Local stack credentials (database, Freqtrade API) | Generated randomly per environment | `infra/compose/.env` (gitignored; `.env.example` has placeholders only) | Local stack | Git |
| Telegram bot token, SES | Owner, Phase 6 | Secrets Manager | Notifier role | Git, logs |
| TOTP seeds | Bootstrap CLI, Phase 2 | Database, encrypted with an environment-held key | API | Logs |
| WebAuthn keys | Owner (two hardware keys) | Physical | Owner | n/a |
| AWS access | GitHub OIDC to a role; no long-lived keys | n/a | CI deploy role | Git, Actions secrets |

## 2. Rules
1. Claude Code never requests, reads, stores, prints or logs production credentials (CLAUDE.md). Testnet keys are used only from the owner's environment, and only the verdict or result is printed.
2. Exchange keys never go into GitHub Actions secrets.
3. Keys accepted only after `tradecore.keycheck` passes: read plus spot trade only; no withdrawal, transfer or margin.
4. `.env`, `*.pem`, `*.key`, `secrets/` and real Freqtrade configs are gitignored. `governance_check.py`, gitleaks and GitHub push protection block commits of secret-like content.
5. If a secret is ever pushed: **revoke it first**, then clean history. In a public repo, rewriting history does not un-publish it.

## 3. Data classification for the public repository

| May be committed | Must stay private |
|---|---|
| Code, migrations, tests with synthetic fixtures, ADRs, docs, Terraform with variables | Tuned strategy parameters, trained models, backtest results with balances, real capital figures (C0), account IDs, IP addresses, hostnames, personal data beyond what is already public (O15) |

Private research data goes to the store in S3-10.

## 4. Hardware-key loss and recovery (Owner role)
- Register two hardware keys (S2-05); keep the backup offline.
- If one is lost: revoke it in the dashboard with the other, then register a replacement.
- If both are lost: recovery through `tradeapi.bootstrap_owner` with direct database access on the owner's machine. This is audited, and the incident procedure applies.

## 5. Rotation
- Testnet keys: rotate whenever exposed, and at least every 90 days.
- Production keys (Phase 8+): every 90 days and after any incident, following the key ceremony (S8-02).
