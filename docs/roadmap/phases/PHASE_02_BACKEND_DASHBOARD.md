# Phase 2: Backend and owner dashboard (Sprint 2)

Milestone: "Phase 2: Backend and owner dashboard". Status: **Not authorised.** Starts only after the owner approves it in writing.

## 1. Objective
The owner logs in with 2FA, on a phone, and watches live public prices, candles, testnet/dry-run balances and the halt state. Every sensitive action is authorised by role and written to a tamper-evident audit log. Read-only: there are no trading controls in this phase.

## 2. Scope
- FastAPI service: settings, structured logging, error model, health endpoints.
- Authentication: password plus TOTP, lockout and rate limiting.
- RBAC (Viewer, Admin, Owner) and Owner step-up with a hardware key.
- Hash-chained audit log.
- Public live-price relay through Redis.
- Read-only market, portfolio and halt endpoints.
- Next.js dashboard foundation and Overview screens.
- CI for web, Playwright, image scanning and DAST.

## 3. Features
- Login with email, password and TOTP. Account lockout. Rate limits.
- Three role contexts. The Admin session lasts 12 hours. Owner actions need WebAuthn plus a typed confirmation.
- Audit log: append-only (grants) and hash-chained (FR-31); a verifier CLI.
- `/prices` WebSocket and `/candles`, `/portfolio`, `/halt` REST endpoints. Every value carries its source (`public`, `testnet`, `dry-run`) and timestamp. Simulated data is never presented as live.
- Dashboard: price tiles, candlestick chart, portfolio value, halt banner, data-source badge, phone-width layout (NFR-08).

## 4. Technical architecture
- `api/` is a new uv workspace member: FastAPI, Pydantic v2 contracts and SQLAlchemy Core (async) against the `trading_app` and new `api_app` roles. It depends on `tradecore` for money types.
- Redis pub/sub carries public tickers from a small `engine/marketfeed` publisher.
- `web/`: Next.js App Router, TypeScript strict, an API client generated from OpenAPI, and a CSP with no inline script.

Details in [SYSTEM_ARCHITECTURE.md](../../architecture/SYSTEM_ARCHITECTURE.md).

## 5. Dependencies
Phase 1 complete. Owner approval of Phase 2. New tools must be added to the tooling inventory and approved: FastAPI, SQLAlchemy, argon2-cffi, pyotp, webauthn, Next.js, Playwright, Trivy, ZAP. O14 is recommended before this phase. O7 is needed by phase exit.

## 6. Required files and components
`api/` (app, auth, rbac, audit, market, portfolio), `engine/marketfeed/`, `web/`, `db/migrations/versions/0002_auth.py`, `0003_audit_hash_chain.py`, `infra/compose/compose.yaml` (api and web services), `.github/workflows/ci.yml` (web, e2e and image jobs).

## 7. Database changes
- 0002: `users`, `user_roles`, `totp_secrets` (encrypted), `webauthn_credentials`, `sessions`, `login_attempts`; a new `api_app` role.
- 0003: `audit_log.prev_hash`, `audit_log.hash`, plus a trigger that computes the chain on insert. Grants stay INSERT and SELECT only.

## 8. API requirements
- Versioned under `/api/v1`. Contract-first Pydantic models; OpenAPI published at build time.
- Uniform error body `{code, message, request_id}`. No stack traces in responses.
- Every endpoint declares its minimum role. A request without one is denied by default.

## 9. Security requirements
- Argon2id password hashing; TOTP; WebAuthn for Owner.
- Secure, HttpOnly, SameSite=Strict cookies; CSRF token; rate limits on auth endpoints.
- CORS locked to the dashboard origin.
- Secrets come from the environment, never from config files.
- ZAP baseline with no high findings; Trivy with no critical or high vulnerabilities that have a fix available.
- Threat model updated for the auth surface and tenant isolation (S2-12).
- Multi-user (A27, ADR-012): two invited test users cannot see or affect each other's accounts, in the API, the database (row-level security) and the UI.

## 10. Unit tests
Password and TOTP verification; lockout counters; the permission matrix for every endpoint × role; hash-chain computation and verification; Pydantic contract validation; redaction in the log formatter.

## 11. Integration tests
API against TimescaleDB in CI: login flow, session expiry, audit insert and verify, `api_app` cannot UPDATE or DELETE the audit log, Redis relay delivers ticks.

## 12. End-to-end tests
Playwright: 2FA login, Overview at phone and desktop widths, halt banner visible when halted, data-source badge present, Viewer cannot see Admin controls.

## 13. Failure and recovery tests
Redis down (prices marked stale, never frozen as fresh); database down (503 with a request ID, no crash loop); public feed disconnect (reconnect and stale banner); audit chain tampering detected by the verifier.

## 14. Acceptance criteria
Phase exit criteria in [ACCEPTANCE_CRITERIA.md](../../project/ACCEPTANCE_CRITERIA.md), plus each issue's criteria.

## 15. Deliverables
API and dashboard services in the local stack; migrations 0002 and 0003; CI extensions; updated threat model; Phase 2 completion report.

## 16. Definition of done
All S2 issues closed with evidence; ZAP and Trivy clean; owner has logged in on a phone; owner approves Phase 3.

## 17. Issues

| ID | Title |
|---|---|
| [S2-01](../issues/phase-02/S2-01-api-service-skeleton.md) | API service skeleton: settings, logging, errors, health |
| [S2-02](../issues/phase-02/S2-02-auth-schema.md) | Auth schema migration and `api_app` role |
| [S2-03](../issues/phase-02/S2-03-password-totp-login.md) | Password and TOTP login, lockout, rate limits, sessions |
| [S2-04](../issues/phase-02/S2-04-rbac.md) | RBAC with deny-by-default and permission-matrix tests |
| [S2-05](../issues/phase-02/S2-05-owner-step-up.md) | Owner step-up with a hardware key (WebAuthn) |
| [S2-06](../issues/phase-02/S2-06-audit-hash-chain.md) | Hash-chained audit log and verifier |
| [S2-07](../issues/phase-02/S2-07-live-price-relay.md) | Public live-price relay through Redis |
| [S2-08](../issues/phase-02/S2-08-read-endpoints.md) | Read-only market, portfolio and halt endpoints |
| [S2-09](../issues/phase-02/S2-09-web-foundation.md) | Next.js dashboard foundation |
| [S2-10](../issues/phase-02/S2-10-overview-screens.md) | Overview screens, phone-first |
| [S2-11](../issues/phase-02/S2-11-ci-web-e2e-dast.md) | CI: web checks, Playwright, Trivy, ZAP |
| [S2-13](../issues/phase-02/S2-13-invitations-user-admin.md) | Invitations and user administration (multi-user, ADR-012) |
| [S2-14](../issues/phase-02/S2-14-user-exchange-key-storage.md) | Per-user exchange key storage with permission check |
| [S2-12](../issues/phase-02/S2-12-auth-threat-model-review.md) | Auth threat-model update and phase security review |
| S2-15 (spec in PR #206, issue #276) | AfrikaFX brand identity and design system (epic; spec in open PR #206, superseded in palette and logo by the 15 Dec pack) |
| S2-16 (spec in PR #206, issue #277) | Authoritative trading environment and mode, verified server-side (spec in open PR #206) |
| [S2-15h](../issues/phase-02/S2-15h-brand-design-system-docs.md) | AfrikaFX brand guidelines, design-system and asset-register documents |
| [S2-15b](../issues/phase-02/S2-15b-design-tokens-themes.md) | Design tokens, dark and light themes, typography scale |
| [S2-15b-2](../issues/phase-02/S2-15b-2-brand-fonts.md) | Inter and Space Grotesk fonts (OFL) served locally |
| [S2-15a](../issues/phase-02/S2-15a-logo-assets.md) | AfrikaFX logo, favicon and app-icon assets |
| [S2-15i](../issues/phase-02/S2-15i-shared-components.md) | Shared dashboard components with all data states |
| [S2-15j](../issues/phase-02/S2-15j-app-shell-sidebar.md) | App shell: sidebar, top bar and global halt banner |
| [S2-15c](../issues/phase-02/S2-15c-sign-in-naming.md) | Sign-in, sign-out and product naming |
| [S2-15e](../issues/phase-02/S2-15e-overview-theming.md) | Overview KPI cards and chart theming |
| [S2-15k](../issues/phase-02/S2-15k-orders-research-screens.md) | Orders and Research screens on the design system |
| [S2-15d](../issues/phase-02/S2-15d-environment-pill.md) | Environment indicator pill in the top bar |
| [S2-15f](../issues/phase-02/S2-15f-accessibility-visual-regression.md) | Accessibility checks and visual-regression screenshots |
| [S2-15g](../issues/phase-02/S2-15g-authenticator-labels.md) | Authenticator labels: TOTP issuer and passkey display name |
| [S2-17](../issues/phase-02/S2-17-system-health-bot-state.md) | System health and bot-state reads, and the System Health page |
| [S2-18](../issues/phase-02/S2-18-markets-page.md) | Markets page (BTC, ETH and BNB prices and charts) |
| [S2-19](../issues/phase-02/S2-19-performance-page.md) | Performance page from served metrics |
| [S2-20](../issues/phase-02/S2-20-strategies-page.md) | Strategies page: configuration versions and state (read-only) |
| [S2-21](../issues/phase-02/S2-21-activity-log-read.md) | Activity log: audit read API and Activity Logs page |
| [S2-22](../issues/phase-02/S2-22-phase-2-completion-report.md) | Phase 2 completion report |

## 18. Risks and unresolved decisions
- The owner cannot approve their own PRs (O14), and auth code is security-critical: the external reviewer (O7) must be named by phase exit.
- WebAuthn needs HTTPS or localhost. Local development works on localhost; the cloud domain (M16) is an owner decision for Phase 6.
- Binance public data may be geo-restricted for CI runners. CI uses recorded fixtures; live checks run locally.
