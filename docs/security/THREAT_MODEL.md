# Threat model

Method: STRIDE over the three trust zones in [SYSTEM_ARCHITECTURE.md](../architecture/SYSTEM_ARCHITECTURE.md). Version 1, 3 Dec 2026 (issue #27). It is updated in S2-12 (auth surface) and validated against the deployed system in S7-03. Rows link to the control and to the test that proves it; "planned" names the issue that will add it.

## 1. Assets (by impact)

| Asset | Impact if lost or misused |
|---|---|
| Exchange master account and vault | Total loss of protected profits |
| Trading sub-account key (read plus spot trade) | Trading losses up to the sub-account balance; no withdrawal (A8, ADR-002) |
| Owner role and hardware keys | Can clear halts, approve risk increases and (later) live trading |
| Other users' exchange keys and personal data (A27) | One user's losses or privacy breach caused by the platform; legal and reputational harm to the owner |
| Risk limits and the halt | Losses beyond approved limits |
| Ledger and audit log | Wrong decisions; no trustworthy incident record |
| AWS accounts | Infrastructure takeover, cost abuse, key exfiltration |
| GitHub repository and CI | Supply-chain injection into everything above |
| Strategy parameters and results | Loss of edge (public repo) |

## 2. Adversaries
- Remote attacker on the internet (dashboard, API, phishing the owner).
- A malicious dependency, or a compromised GitHub Action (supply chain).
- Outside contributors to the public repository (fork PRs).
- A bug in our own or AI-written code. Treated as an adversary, because the owner merges but is not an independent reviewer (A23).
- An attacker who has taken over one of the owner's credentials.

## 3. STRIDE

| # | Threat | Zone | Control | Evidence or test |
|---|---|---|---|---|
| S1 | Spoofing: phished password and TOTP used to log in | Platform | Owner actions need a WebAuthn assertion bound to the action (S2-05); Admin cannot clear halts | Built S2-04 and S2-05 (per-action step-up; physical keys verified before S6-02) matrix |
| S2 | Spoofing: forged Telegram `/stop` or commands | Platform | Owner chat ID only; no command can clear a halt or trade | Planned S6-05 |
| S3 | Spoofing: watchdog credential stolen | Watchdog | The credential can only set a halt | Planned S6-07 |
| S4 | Spoofing the client address to dodge the auth rate limit (a forged `X-Forwarded-For`), or one client exhausting a limit shared by everyone behind a proxy | Platform | `X-Forwarded-For` is believed only from `TRUSTED_PROXIES` (empty by default; compose: the web container's `/32`, not the subnet, because host connections arrive through its gateway); the right-most untrusted entry counts; the web server overwrites the header with its TCP peer; uvicorn runs with `--no-proxy-headers`; guesses spread across addresses on one email are slowed by a per-email delay capped at 60 s, applied only to clients without a device cookie (TD-03) | Built TD-03: `test_client_ip.py` (including property tests), `test_client_rate_limits.py`, `test_no_lockout.py`, the CI check of the built web server |
| D-L | Denial of service against a user: locking someone out by failing logins with their email (no credentials needed) | Platform | No account lockout (TD-03, owner decision 8 Dec 2026, replacing the S2-03 email lockout): throttling per (email, address) pair and per address, capped at 1 h for that pair or address only; the per-email delay is capped at 60 s and never applies to a browser holding the user's device cookie (set after a full login, HMAC-stored, revoked with sessions) | Built TD-03: `test_no_lockout.py` (1,000 failures from many addresses), `test_throttle_rules.py` |
| S5 | Abusing the web server's WebSocket handling: upgrading an arbitrary `/api/*` path through it, smuggling headers, forging the client address on an upgrade, or holding half-open sockets | Platform | TD-11: the web server's preload proxies exactly one upgrade, `GET /api/v1/ws/prices` with no query; every other upgrade gets 404 and its socket is destroyed (Next.js as shipped forwards every `/api/*` upgrade). An allow-list of request headers crosses (cookie and Origin unchanged, `X-Forwarded-For` stamped with the TCP peer, `Forwarded` and `X-Real-IP` dropped); a stalled upgrade is abandoned after 10 s; both sockets close when either closes; nothing is logged. The API stays the only authority (session, Origin allow-list, 5 sockets per session, S2-07) | Built TD-11: `web/src/server/ws-proxy.test.ts`, the CI check of the built web server |
| T1 | Tampering: raise risk limits via config | Platform | `tradecore.config` ceilings refuse > 0.5% / 10% / 2% | **Built**: `libs/tradecore/tests/test_config.py` |
| T2 | Tampering: edit or delete ledger or audit history | Platform | INSERT/SELECT-only grants; hash chain; daily anchor | **Built**: grants tested in `db/tests/test_migrations.py`; chain planned S2-06, S7-04 |
| T3 | Tampering: clear the halt from application code | Platform | `halt_state_guard` trigger; Owner-only API | **Built**: database test; API planned S4-07 |
| T4 | Tampering: malicious PR changes risk or CI | Repository | Ruleset (PR plus required `governance-checks`, no bypass); CODEOWNERS; no `pull_request_target`; external review before capital (O7) | **Built**: ruleset 28615675 active |
| T5 | Tampering: dependency or action compromise | Repository/CI | Lock files (`uv.lock`, `pnpm-lock.yaml`); SHA-pinned actions and hooks; pip-audit; Dependabot; image digests | **Built**: CI `security` job |
| R1 | Repudiation: "who cleared the halt?" | Platform | Every Owner action audited with its WebAuthn assertion hash | Built S2-05 and S2-06 (step-up audited with action and payload hash, in the hash chain) |
| I1 | Information disclosure: secret committed to the public repo | Repository | gitleaks pre-commit and CI; GitHub secret scanning with push protection (enabled 3 Dec 2026); `governance_check.py` patterns; `.gitignore` | **Built**: S1-02 evidence; S1-03 canary |
| I2 | Information disclosure: secret in logs | Platform | Log redaction; key never printed by the keycheck CLI | **Built**: `engine/tests/test_keycheck_cli.py`; redaction planned S2-01 |
| I3 | Information disclosure: strategy parameters or balances published | Repository | Public-repo rule (CLAUDE.md); private store; governance path rule | Planned S3-10 |
| I4 | Information disclosure: exchange key readable by the Admin or deploy role | AWS | Explicit IAM deny on the secret | Planned S6-02 IAM simulation |
| I7 | Information disclosure: one user's exchange key read, moved or used by another account, an admin or a route | Platform | S2-14a: sealed under the account owner's data key with account, owner and purpose in the AAD; forced RLS and no table grant; owner-only functions bound to the session account; status-only reads; `decrypt_for_execution` unreachable from routes; testnet host allow-list; refused keys store nothing; no key material in logs, errors, audit details or step-up hashes; erasure deletes and halts | Built S2-14a: `api/tests/keys/test_exchange_keys.py`, `db/tests/test_exchange_keys.py`, `db/tests/test_isolation.py` |
| D1 | Denial of service: exchange or data outage | Platform | Fail closed (L1); exchange-side stops keep protecting positions | Planned S4-05, S4-11; chaos S7-02 |
| D2 | Denial of service: risk service down | Platform | Entries refused, exits allowed | Planned S4-09 |
| D3 | Denial of service: owner unreachable during an incident | Owner | The system stays halted with stops; optional emergency contact (Open) | ADR-007 escalation |
| E1 | Elevation of privilege: strategy code calls the exchange directly | Platform | Import guard; final callback; watchdog approval-record check | **Built**: ADR-009 guard; planned S3-01, S6-06 |
| E2 | Elevation of privilege: an entry path skips the risk callback | Platform | Guard refuses force entry and position adjustment; M18 trace in CI | **Built**: `engine/tests/test_guard.py`, CI `stack` M18 step |
| E3 | Elevation of privilege: ML authorises a trade | Platform | Veto-only filter; structural independence test | Planned S5-07 |
| E4 | Elevation of privilege: key with withdrawal or transfer permission accepted | Exchange | `tradecore.keycheck` refuses it; fails closed | **Built**: 1,024-combination test |
| E5 | Elevation of privilege: live mode enabled | Platform | Guard refuses `dry_run: false`; governance scan of tracked files; CLAUDE.md never-list; live path only via an owner-merged ADR (S8-03) | **Built**: `engine/tests/test_guard.py`, `governance_check.py` |
| E6 | Elevation of privilege: watchdog places orders | Watchdog | Read-only key; no order code reachable | Planned S6-06 |
| I5 | Information disclosure: one user reads another user's balances, orders, audit or key status | Platform | Account taken from the session only; row-level security forced on every per-account table; cross-account tests (ADR-012) | Planned S2-02, S2-04, S2-14 |
| E7 | Elevation of privilege: one user acts on another account (halt, settings, key) | Platform | Scoped RBAC; step-up bound to user and account; RLS on writes | Built S2-04 and S2-05 (RBAC scopes; challenges bound to user and account) |
| I6 | Information disclosure: platform admin or owner reads a user's exchange secret | Platform | Envelope encryption with account-bound data; no endpoint returns secrets; decrypt only in the execution path | Planned S2-14, S4-10 |
| D4 | Denial of service: one account exhausts the shared exchange rate limit or worker capacity | Platform | Per-account rate budgets; fair scheduling | Planned S4-10 |

## 4. Accepted residual risks (owner-visible)
- No independent human reviews money code before merge; the owner merges (A23). External review is mandatory before real capital (A7, O7).
- The floor is a trigger, not a guaranteed maximum loss (ADR-007).
- Strategy code shares a process with the trade key (ADR-003); mitigated, not eliminated.
- Personal exposure from a public repo: the owner allows their real name (A36, 7 Dec 2026, supersedes A31) and accepts the phishing and social-engineering risk; no other personal data is committed.
