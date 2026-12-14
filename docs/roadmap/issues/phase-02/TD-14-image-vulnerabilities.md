# [TD-14] Fix the fixable CRITICAL and HIGH image vulnerabilities Trivy found (A43)

| Field | Value |
|---|---|
| ID | TD-14 |
| Phase | 2: Backend and owner dashboard (found by S2-11's `images` job, #181, 8 Dec 2026) |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt (A38). Merge **before** S2-11 (#181) |
| GitHub | #183 |
| Labels | `priority:high`, `type:security`, `area:infra` |
| Depends on | none (S2-11 reported it) |
| Requirements | NFR-03, A43 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `70d64cb`, from Claude Code's report on #181: 7 fixable CRITICAL/HIGH findings in the api image and 40 in the web image.

| Item | Value |
|---|---|
| Branch | `fix/td-14-image-vulnerabilities` (from `main`, not stacked) |
| Owner approvals | Before merging: **critical** (upgraded base images are new dependencies, deployment artefacts; A34 and #125): the owner's "merge N" |
| Migration | None |
| New dependencies | None new; base-image digests move to current patch releases of the same official images |
| Files (hypotheses) | `api/Dockerfile`, `web/Dockerfile`, `docs/tooling-inventory.md` (base-image digests), `docs/security/` note, progress register |

## Requirements
1. **Both images (Debian base: `openssl`, `libssl3t64`, `openssl-provider-legacy`, `libzstd1`).** Move the pinned base-image digests to the current patch release of the same official image (same major and variant), checking the new digest against the registry's published manifest, not a mirror. Do **not** add `apt-get upgrade` to the build: it makes builds unreproducible. Record old and new digests in the tooling inventory.
2. **Web image only (npm CLI bundled in the Node base: `tar`, `pacote`, `sigstore`, `cross-spawn` (CRITICAL), `brace-expansion`, `picomatch`, `ip-address`).** In the **runtime stage only**, remove npm, npx and corepack (`/usr/local/lib/node_modules/npm`, `/usr/local/lib/node_modules/corepack`, and their `/usr/local/bin` links). The build stage keeps them (pnpm needs corepack there). The runtime runs `node` only; prove it: the compose health check and `check-forwarded-headers.mjs` still pass against the built image.
3. Re-run Trivy locally or in CI with the same flags as S2-11 (`--ignore-unfixed --severity CRITICAL,HIGH`): both images must report 0. If a finding remains because no fix exists yet, it is not suppressed: say so, and the exception (reason, expiry) goes in `.trivyignore` only with the owner's approval.
4. No change to `USER`, ports, entrypoints or environment of either image.

## Tests and evidence
Trivy table before and after (counts per image); `docker build` of both; compose `stack` job green; a test or CI step that fails if `npm` exists in the web runtime image.

## Acceptance criteria
Trivy reports 0 fixable CRITICAL/HIGH in both images with the flags above; the stack and web checks pass; no suppression.

## Risks and rollback
A digest bump can change behaviour; the stack job and tests catch that. Revert the PR to roll back.
