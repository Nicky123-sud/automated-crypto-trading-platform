# Tooling inventory (Phase 0, Assignment E)

Status: **Provisional** until the owner approves this file. Nothing listed here has been installed in the repository yet. Exact versions are **not** recorded on purpose: each tool is pinned when it is first installed (S1-02), from its lock file or a pinned CI action SHA, and the version is then written into this table. No version number below is a claim about what is installed.

Rule (CLAUDE.md): no package, skill, MCP server or extension outside this list is installed without an entry here and the owner's approval. Sources must be the official project or registry.

## Pinned versions (recorded at installation, S1-02, 3 Dec 2026)

| Tool | Version | Pinned by |
|---|---|---|
| Python | 3.12.x (`==3.12.*`; 3.12.3 locally) | `pyproject.toml`, `.python-version` |
| uv | 0.11.32 (local) | lock format in `uv.lock` |
| ruff | 0.17.6 | `uv.lock` |
| mypy | 2.4.1 | `uv.lock` |
| pytest | 9.2.0 | `uv.lock` |
| pytest-cov | 7.1.0 | `uv.lock` |
| hypothesis | 6.170.27 | `uv.lock` |
| pre-commit | 4.7.0 | `uv.lock` |
| websockets | 17.4 | `uv.lock` (S1-09 public market-data streams; added 3 Dec 2026, owner may veto) |
| Terraform | 1.17.2 | `hashicorp/terraform` image digest in `ci.yml` (validate only, S1-12) |
| AWS provider | 6.72.0 (exact) | `required_providers` in `infra/terraform` |
| Checkov | 3.4.14 | `uvx checkov@3.4.14` in `ci.yml`, isolated from project deps |
| gitleaks | v8.30.0 | `.pre-commit-config.yaml`, commit SHA 2ca41cc1 |
| Node.js | 22.x (`>=22.12 <23`); CI and image: `node:22.24.0` by digest | `package.json` engines, `ci.yml`, `web/Dockerfile` |
| Base images (TD-16, checked 24 Dec 2026 against Docker Hub) | `python:3.12.16-slim-trixie@sha256:df5f432e…` (api, risk, marketfeed) and `node:22.24.0-trixie-slim@sha256:45721e27…` (web), both built on 19 Dec 2026. They hold the Debian fixes TD-14 waited for: glibc `deb13u6`, OpenSSL 3.5.10, zstd `deb13u1`. The web runtime stage removes npm, npx and corepack | `api/Dockerfile`, `risk/Dockerfile`, `engine/marketfeed/Dockerfile`, `web/Dockerfile` |
| pnpm | 10.28.0 | `package.json` packageManager, `pnpm-lock.yaml` |
| next | 16.5.1 (MIT) | `web/package.json`, `pnpm-lock.yaml` (S2-09; owner approved the package set 7 Dec 2026, 17:37 UTC; newest release, includes the November 2026 fixes GHSA-f3mh/7qx7/pc58/rhh4/vvgp patched in 16.4.5) |
| react, react-dom | 19.3.1 (MIT) | same (S2-09; patched for the critical RSC advisory GHSA-xqc2-xf4c-x3h3, fixed in 19.3.1) |
| typescript | 5.9.3 (Apache-2.0) | same (S2-09; not 6.x/7.x: `eslint-config-next` 16.5.1 needs `<6.1.0` and `openapi-typescript` 7.13.0 needs `^5.x`) |
| eslint | 9.39.5 (MIT) | same (S2-09; not 10.x: the React, import and a11y plugins in `eslint-config-next` accept ESLint up to 9; npm marks 9.x "deprecated" only because 10 exists; no open advisory) |
| eslint-config-next | 16.5.1 (MIT) | same (S2-09) |
| vitest | 5.1.2 (MIT) | same (S2-09; above every published Vitest advisory) |
| vite | 8.4.1 (MIT) | `pnpm-lock.yaml` only: Vitest's required peer, installed by pnpm (S2-09; no open advisory for 8.4.1) |
| openapi-typescript | 7.13.0 (MIT) | `web/package.json` (S2-09; generates `web/src/api/schema.ts`) |
| @types/react, @types/react-dom, @types/node | 19.3.3, 19.3.0, 22.20.7 (MIT) | `web/package.json` (S2-09) |
| lightweight-charts | 5.3.0 (Apache-2.0), exact | `web/package.json`, `pnpm-lock.yaml` (S2-10; owner approval 8 Dec 2026, 01:36 UTC; `pnpm audit`: no known vulnerabilities, 8 Dec 2026) |
| fancy-canvas | 2.1.0 (MIT) | `pnpm-lock.yaml` only: the one dependency of lightweight-charts (S2-10; same audit) |
| Inter, Space Grotesk (font files) | 4.1 and 2.0.0 (SIL OFL 1.1), by SHA-256 | [brand/ASSET_REGISTER.md](brand/ASSET_REGISTER.md), checked by `web/src/fonts.test.ts` (S2-15b-2; owner approval D3, 15 Dec 2026, 15:14 UTC, A74) |

## Runtime and build

| Tool | Purpose | Source | Status | Notes |
|---|---|---|---|---|
| Python 3.12 | All backend services | python.org / official Docker image | Approved (A16) | |
| uv | Python dependency locking (`uv.lock`) | astral.sh | Provisional | NFR-10, S1-02 |
| Node.js LTS + pnpm | Dashboard (`pnpm-lock.yaml`) | nodejs.org, pnpm.io | Provisional | In use from S2-09 (`web/`) |
| Next.js, React, TypeScript, ESLint (+ eslint-config-next), Vitest, openapi-typescript, @types/* | Dashboard (`web/`, S2-09) | npm registry | Approved (owner, 7 Dec 2026, 17:37 UTC: "Approve the web package set"); exact versions in the pinned table, confirmed at merge | Critical PR: the owner's "merge N" |
| TradingView Lightweight Charts (+ fancy-canvas) | Candlestick chart on the Overview (S2-10) | npm registry (tradingview/lightweight-charts) | Approved (owner, 8 Dec 2026, 01:36 UTC: pinned, licence-verified, advisory-checked; no trading permission or execution path) | Apache-2.0; upstream NOTICE kept in `web/NOTICE`; attribution logo stays on. Critical PR (new dependency): the owner's "merge N" |
| Docker + Compose | Local stack | docker.com | Provisional | S1-04 |
| Freqtrade (one pinned release, dry-run only) | Execution engine | github.com/freqtrade | Provisional (ADR-001) | GPL-3.0; private use. Known findings in the image are judged in `docs/security/THREAT_MODEL.md` section 7 (TD-53); no release without them exists yet (27 Dec 2026) |
| PostgreSQL + TimescaleDB | Candles, ledger, audit | timescale official image | Provisional (P16) | Not RDS: TimescaleDB is not an RDS for PostgreSQL extension |
| Redis | Live prices, pub/sub | official image | Provisional | |
| Alembic | Migrations | PyPI | Provisional | S1-05 |
| Terraform | Infrastructure as code (validate only) | hashicorp | Provisional | S1-12; nothing applied |
| FastAPI | API service (S2-01) | PyPI (fastapi) | Approved (A26; the owner merged PR #109 on 3 Dec 2026) | 0.165.1 in `uv.lock` (Starlette 1.10.0 with it) |
| Pydantic v2 + pydantic-settings | Request models and typed settings (S2-01) | PyPI | Approved (as above) | pydantic 2.14.4, pydantic-settings 2.16.4. No `.env` file is loaded (`env_file=None`), although `python-dotenv` is installed as a transitive dependency |
| SQLAlchemy 2 (async) | Database access from the API (S2-01) | PyPI | Approved (as above) | 2.1.9 with the `asyncio` extra; uses the already-pinned psycopg 3.3.9 driver; no asyncpg |
| redis (redis-py) | Readiness check and live prices (S2-01, S2-07) | PyPI | Approved (as above) | 8.2.0 |
| structlog | JSON logging with redaction (S2-01) | PyPI | Approved (as above) | 26.1.0 |
| uvicorn | ASGI server (S2-01) | PyPI | Approved (as above) | 0.55.0 |
| argon2-cffi | Argon2id password hashing (S2-03) | PyPI | Approved (the owner merged PR #118, which marked S2-03 READY) | 25.1.0, MIT; pinned `==` in `api/pyproject.toml`. Brings argon2-cffi-bindings and cffi (locked in `uv.lock`) |
| pyotp | TOTP, RFC 6238 (S2-03) | PyPI | As above | 2.12.1, MIT; pinned `==` |
| cryptography | AES-256-GCM for TOTP secrets (S2-03); later envelope encryption (S2-14) | PyPI (pyca) | As above | 50.0.2, Apache-2.0 or BSD-3-Clause; pinned `==` |
| webauthn (py_webauthn) | WebAuthn/FIDO2 registration and step-up assertions (S2-05) | PyPI (duo-labs/py_webauthn) | Approved (owner, 7 Dec 2026, 15:15 UTC, A39) | `webauthn==3.0.1`, BSD-3-Clause, pinned `==` in `api/pyproject.toml`. Transitive, locked with hashes in `uv.lock` (S2-05): `cbor2` 6.3.0, `pyasn1` 0.6.5, `pyasn1-modules` 0.4.2, `pyopenssl` 26.5.1; `cryptography` stays at the pinned 50.0.2. `pip-audit --strict` on the locked export: no known vulnerabilities (7 Dec 2026) |
| boto3 (with botocore, s3transfer, jmespath, python-dateutil, six) | Research store S3 backend (S3-10, `backtest.store`) | PyPI (AWS) | Approved (owner, 8 Dec 2026, A42) | `boto3==1.44.21` (botocore 1.44.21, s3transfer 0.19.3, jmespath 1.1.0, python-dateutil 2.9.0.post0, six 1.17.0), Apache-2.0 (boto3, botocore, s3transfer), MIT (jmespath, six), Apache-2.0 or BSD (python-dateutil); hash-pinned in `uv.lock`; `pip-audit --strict`: no known vulnerabilities (9 Dec 2026). No `moto`: tests use `botocore.stub.Stubber`; CI never reaches AWS |
| httpx | Test client for the API (S2-01, dev only) | PyPI | Approved (as above) | 0.29.0, dev group only |

## Quality

| Tool | Purpose | Status |
|---|---|---|
| ruff | Lint and format | Provisional |
| mypy (strict) | Type checking | Provisional |
| pytest, pytest-cov, hypothesis | Tests, coverage gates, property tests | Provisional |
| coverage (in the Freqtrade test container) | Measures `engine/strategy/base.py` in the CI `stack` job (TD-05) | Same package and version as `uv.lock` (`coverage==7.18.0`, Apache-2.0), installed at test time into `/tmp` of the throwaway `docker compose run --rm` container only, from `engine/strategy/container_tests/requirements-coverage.txt` with `--require-hashes --only-binary=:all: --no-deps` (the manylinux x86_64 wheel for CPython 3.14, the pinned image's Python, found by CI on PR #150; hash from PyPI's JSON for 7.18.0). Never in an image that runs the bot; the image digest is unchanged. Critical (CI change): owner's merge |
| pre-commit | Local hooks (ruff, mypy, gitleaks) | Provisional |
| `@axe-core/playwright` (+ `axe-core`) | Accessibility rules in the browser tests (S2-15f). Development only, never in the built dashboard | npm registry (dequelabs) | Use approved (owner, D7, 15 Dec 2026): 4.14.1 exact, with `axe-core` 4.14.1, both MPL-2.0, unmodified; `pnpm audit`: no known vulnerabilities (25 Dec 2026). Critical PR (new dependency): the owner's "merge N" |
| Playwright | Dashboard end-to-end tests (S2-11 `e2e` job) | Approved (owner, 8 Dec 2026, A43): `@playwright/test` 1.65.2 exact in `pnpm-lock.yaml` (with `playwright`, `playwright-core` 1.65.2), Apache-2.0; `pnpm audit`: no known vulnerabilities (8 Dec 2026); Chromium and Firefox in CI, Chromium on the owner's computer for the smoke tests. Report kept 30 days. VS Code extension `ms-playwright.playwright` (Microsoft): asked for by the owner, 24 Dec 2026, recommended in `.vscode/extensions.json` |

## Security (NEW-5 independent verification)

| Tool | Purpose | Status | Note on GitHub Free |
|---|---|---|---|
| gitleaks | Secret scanning in pre-commit and CI | Provisional | Complements GitHub secret scanning + push protection (free on public repos; owner to enable) |
| CodeQL | Static analysis (SAST) | Provisional (P15) | Available free now that the repo is public |
| Semgrep CE | Static analysis (SAST) | Provisional (P15) | Second independent ruleset |
| Bandit | Python security lint | Provisional | |
| pip-audit, pnpm audit | Dependency vulnerabilities | Provisional | |
| Trivy | Container image scan (S2-11 `images` job): all five images we build, and the third-party Freqtrade image for information only (TD-52). It reads a `docker save` copy and has no Docker socket (TD-15) | Approved (owner, 8 Dec 2026, A43): image `aquasec/trivy:0.77.0` pinned by digest `sha256:6c905f47…`, Apache-2.0; fails on CRITICAL/HIGH with a fix available; exceptions only in `.trivyignore` with reason and expiry (none). JSON and SARIF reports kept 30 days | Run as an image by digest, not through `trivy-action`, so no third-party action code runs |
| Checkov | Terraform/IaC scan | Provisional | |
| OWASP ZAP | Dashboard DAST (S2-11 `dast` job, baseline): one scan signed out and one signed in as a throwaway user (TD-15), both passive | Approved (owner, 8 Dec 2026, A43): image `ghcr.io/zaproxy/zaproxy:2.17.1` pinned by digest `sha256:d0fa70b1…`, Apache-2.0; fails on any High alert (`.github/scripts/zap_gate.py`). JSON, HTML and Markdown reports kept 30 days | Run as an image by digest, not through `action-baseline`, which would need `issues: write` |
| Dependabot alerts and version updates | Dependency alerts | Owner to enable in repo settings | Alerts are available on Free; could not confirm state from this session |

## GitHub

| Item | Status |
|---|---|
| GitHub Actions | Available on Free (private repos have a monthly minutes quota) |
| Actions used by `ci.yml` (all GitHub-owned, pinned by commit SHA) | `actions/checkout` v4.2.2, `actions/upload-artifact` v4.6.2, `actions/setup-node` v7.2.0 (`8fccf151…`, added by S2-11 for the `e2e` job: Node 22.24.0 on the runner, which also needs Docker for the compose stack). Pending the owner's approval of the new `setup-node` pin with the S2-11 merge |
| Rulesets / branch protection | Available on Free for public repos. Ruleset prepared in docs/governance/main-ruleset.json; owner applies it |
| governance workflow | `.github/workflows/governance.yml`, stdlib-only checks; the required status check until S1-03 |
| CODEOWNERS | Requests owner review; not set as required (approvals = 0, single owner) |

## Exchange client (S4-10)

No new tool. `engine/execution` uses the Python standard library (`urllib.request`, `hmac`, `hashlib`) for the signed Binance Spot Testnet client, as `engine/keycheck` does. CCXT was considered and not added: it would be a new dependency for five endpoints, and its own retry logic would sit between our lookup-before-retry rule and the exchange.

## Leaked-password list (TD-31 Part B)

No new tool and no network call. `api/src/tradeapi/auth/leaked_passwords.bin` is data: the 46,296 entries of 12 characters or more of the SecLists file `xato-net-10-million-passwords-1000000.txt`, each as the first 8 bytes of its SHA-256; no readable password. Approved by the owner on 29 Dec 2026 (A82).

| Item | Value |
|---|---|
| Source | `danielmiessler/SecLists`, release 2026.2, commit `145f1f45ba7bc5fd6b3966d3a79bf95654deb20e`, `Passwords/Common-Credentials/` |
| Licence | MIT; the text is beside the file, `leaked_passwords.LICENSE.txt` |
| SHA-256 of the source | `424a3e03a17df0a2bc2b3ca749d81b04e79d59cb7aeec8876a5a3f308d0caf51` |
| SHA-256 of our file | `3b5a989ca465d740612273bc17e8998ccb4ab9c3d6e7b52ab56896dbf5233b17` (370,368 bytes) |
| Built with | `uv run python api/scripts/build_leaked_passwords.py <downloaded list>`, by hand, only when the list changes |

## Excluded or deferred

- Any third-party Claude Code skills, MCP servers or VS Code extensions beyond the official Python, Ruff and Docker extensions: none approved.
- NautilusTrader, Hummingbot: deferred (ADR-001, ADR-005, ADR-006).
