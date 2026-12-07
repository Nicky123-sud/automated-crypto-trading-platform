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
| WebAuthn keys | Each user (primary and backup hardware keys; S2-05) | Physical; the server keeps public keys only | The user; recovery by the owner (RUNBOOK 6.3) | n/a |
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

## 4. Hardware-key loss and recovery (every user with keys; S2-05, A39)
- Register two hardware keys, a primary and a backup (`POST /api/v1/webauthn/register/...`; the backup needs a step-up with the primary). Keep the backup offline. The response says `backup_registered: false` until there are two.
- The server stores only each key's public key and metadata; the private key never leaves the hardware key, so there is nothing on the server to rotate or leak.
- If one key is lost or suspected cloned: revoke it with the other (step-up, action `webauthn.revoke`), then register a replacement. A sign-count regression is audited and the key stays registered until its owner decides.
- If every key is lost: the owner runs `python -m tradeapi.bootstrap_owner webauthn-reset --email <email>` with the owner database connection ([RUNBOOK](../operations/RUNBOOK.md) 6.3). It revokes all of that user's keys (reason `recovery`) and is audited; the user then registers new keys with a fresh TOTP code. Treat it as an incident if the loss is not explained.
- Before production deployment (S6-02) the owner registers a primary and a backup **physical** key on the deployed origin, performs one step-up with each, and revokes and re-registers one; the result goes in the progress register (A39 item 6).

## 5. Rotation
- Testnet keys: rotate whenever exposed, and at least every 90 days.
- Production keys (Phase 8+): every 90 days and after any incident, following the key ceremony (S8-02).

## 6. Environment separation (issue #32)

Five environments exist, or are planned. Nothing moves from one to the next without the owner approval named here. Every displayed value is labelled live, testnet, simulated (dry-run) or unavailable.

| Environment | Exists? | Exchange access | Credentials | Orders | Approval to use |
|---|---|---|---|---|---|
| **Local development** | Yes | Public data only (`data-api.binance.vision`, `data.binance.vision`, `data-stream.binance.vision`) | `infra/compose/.env` with random local passwords | None. Freqtrade is forced to dry-run by the guard and the `--dry-run` flag | Sprint 1 authorisation (A19) |
| **CI (GitHub Actions)** | Yes | Public data only. The testnet and `api.binance.com` answer HTTP 451 to runners | Throwaway database password in the workflow (`ci-throwaway`); no exchange keys, ever | None | Same |
| **Testnet** (owner's machine) | Yes, for read-only checks | `testnet.binance.vision`, hard-coded in `engine/keycheck` and `spikes/m19` | Owner-created testnet HMAC key, set in the local shell only | Read-only by default. **Any order-placing experiment needs the owner's explicit authorisation for that experiment** (O18, S4-10, S4-11, S4-15) | Per experiment |
| **Paper (cloud dry-run)** | No (Phase 6) | Public data; simulated fills | Secrets Manager in the platform account; OIDC for deploys | Simulated only | Phase 6 approval and spend (P12, S6-01) |
| **Live (small capital)** | No (Phase 8) | Production trading sub-account | Production trade-only key, created and pasted by the owner in the key ceremony (S8-02); IP-locked (NFR-04) | Real | G3 signed, then Phase 8 approval, O3 capital and the live-start record (S8-03). Never automatic |

### Environment variables (names only; values never committed)

| Variable | Used by | Environment |
|---|---|---|
| `DATABASE_URL` | Migrations, database tests, downloader, recorder | Local, CI |
| `REQUIRE_DB` | Makes database tests fail instead of skip | Local, CI |
| `POSTGRES_PASSWORD`, `FREQTRADE_API_USERNAME`, `FREQTRADE_API_PASSWORD`, `FREQTRADE_JWT_SECRET` | Local compose stack (`infra/compose/.env`) | Local |
| `BINANCE_TESTNET_API_KEY`, `BINANCE_TESTNET_API_SECRET` | `engine.keycheck`, `spikes/m19 probe` | Testnet, owner's shell only |

### Separation rules
- A testnet host and a production host never appear in the same configuration. The testnet host is a constant in the code and cannot be overridden by configuration.
- Production credentials never exist on a development machine, in CI or in any Claude session.
- `dry_run` stays true in every committed configuration. Live mode needs the S8-03 approval record, which only the owner can merge.
- A new environment variable that holds a secret is added to this table (by name) in the PR that introduces it.
