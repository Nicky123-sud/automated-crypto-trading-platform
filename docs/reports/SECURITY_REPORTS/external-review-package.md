# Package for the external security reviewer (O7)

| Item | Value |
|---|---|
| State | **Prepared, not sent** (25 Dec 2026, S2-12 Part B, #46) |
| **Reviewer (O7)** | **Not named yet.** Only the owner names them; the package is sent after that |
| Why | A7: an independent person reviews risk, execution, key and sign-in code before any real capital |
| What it is not | Permission for live trading. Gates G1 to G3 and the owner's sign-off stay separate |

## 1. What to review
| Area | Code | Start with |
|---|---|---|
| Sign-in, sessions, password change and reset | `api/src/tradeapi/auth/`, `api/src/tradeapi/admin/password_reset.py` | THREAT_MODEL A-1 to A-11, B-11 to B-14 |
| Security keys and confirmations | `api/src/tradeapi/owner/`, `web/src/features/security-keys/` | A-7, A-8, B-6, B-7 |
| Invitations, users, erasure | `api/src/tradeapi/admin/` | A-12 to A-14, A-19, A-20, B-8 to B-10 |
| Exchange keys (testnet only today) | `api/src/tradeapi/keys/` | A-15 to A-17, B-15 |
| Separation of accounts | `db/migrations/versions/`, `api/src/tradeapi/rbac/` | A-21 to A-24 |
| Audit chain | `db/migrations/versions/0005_audit_hash_chain.py`, `api/src/tradeapi/audit/` | A-18, B-26 |
| Risk decisions and halts | `risk/`, `api/src/tradeapi/halt/` | A-29, A-30, B-20, B-21 |
| Order placement | `engine/` | ADR-014, ADR-011 |
| Web server headers and CSP | `web/src/proxy.ts` | B-1 to B-4 |
| Build and scans | `.github/workflows/` | `docs/security/SECURITY_CONTROLS.md` |

## 2. What to read first
1. [Threat model](../../security/THREAT_MODEL.md): sections 5 and 6, one row per threat with its control, its test and what is left.
2. [Internal review](phase-02-review.md): ASVS 4.0.3 level 2, every item with evidence, the failed ones included.
3. [Security controls](../../security/SECURITY_CONTROLS.md) and [secrets](../../security/SECRETS_MANAGEMENT.md).
4. [Decision register](../../decision-register.md): what the owner decided and why.

## 3. What we already know is open
- #254: a person is told in the app when their sign-in details change (Part C, 29 Dec 2026), so at the next sign-in and not at once; nothing is sent. Leaked passwords are refused (Part B, 29 Dec 2026); a leaked password already in use is not blocked, the person is asked to change it (A82).
- #382: headers on API answers and static files; help in password fields. Fixed by TD-55 (27 Dec 2026).
- #378: known vulnerabilities in the Freqtrade image, to be judged one by one.
- Physical security keys have not been tried (S6-02). Penetration test: S7-03. Audit anchors outside the database: S7-04.
- The same AI wrote and reviewed most of this code. That is the reason for this review.

## 4. How to run it
| Step | Command |
|---|---|
| Start everything locally, simulated trading only | `docs/operations/RUN_IN_BROWSER.md` |
| API, database and risk tests | `REQUIRE_DB=1 uv run pytest` with `DATABASE_URL` and `REDIS_URL` of a throwaway database |
| Web tests | `pnpm --filter web test`; browser tests: `docs/development/BROWSER_TESTS.md` |
| Scans | The jobs of `.github/workflows/ci.yml`; every pull request shows their results |

No production key, account or personal data is needed or given. The reviewer uses made-up users.

## 5. What we ask for
- Each finding with its place, how it could be used, how serious it is, and a suggested fix.
- Findings that could be exploited go to the owner in private, never into a public issue: the repository is public.
- An explicit answer for each: can one account reach another's data, key, halt or orders; can any order pass without the risk service; can a halt end without the owner?
- A second look after the fixes.
