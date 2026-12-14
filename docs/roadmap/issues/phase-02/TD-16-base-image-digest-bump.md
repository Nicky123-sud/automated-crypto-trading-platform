# [TD-16] Bump the base-image digests when rebuilt Debian images appear (TD-14 follow-up)

| Field | Value |
|---|---|
| ID | TD-16 |
| Phase | 2: Backend and owner dashboard (follow-up to TD-14, owner decision of 9 Dec 2026, 02:33 UTC) |
| State | WAITING on upstream. READY when the official images are rebuilt and the owner names it in the Claude Code prompt |
| GitHub | #188 |
| Labels | `priority:high`, `type:security`, `area:infra` |
| Depends on | TD-14 (#187 merged); official `python:3.12-slim-trixie` and `node:22-trixie-slim` rebuilt with openssl 3.5.10-1~deb13u1 and libzstd1 1.5.7+dfsg-1+deb13u1 |
| Requirements | NFR-03, A43 |

## Owner decision (9 Dec 2026, 02:33 UTC)
Wait for rebuilt Debian base images. Do **not** suppress the 12 findings with `.trivyignore`; do **not** pin apt versions as a workaround; keep the findings visible in Trivy reports; open a small follow-up PR to update the digests when rebuilt images exist; re-run Trivy and verify the findings are resolved. S2-11 stays incomplete until the required image findings are resolved.

## Ticket control
| Item | Value |
|---|---|
| Branch | `fix/td-16-base-image-digests` (from `main`) |
| Owner approvals | Before merging: **critical** (deployment artefacts; new base-image digests): the owner's "merge N" |
| Migration, new dependencies | None |
| Files | `api/Dockerfile` (`PYTHON_IMAGE`), `web/Dockerfile` (`NODE_IMAGE`), `docs/tooling-inventory.md`, progress register |

## Requirements
1. **When to start:** any session that touches #181 or a Dockerfile checks the registry digests of `python:3.12-slim-trixie` and `node:22-trixie-slim` (and their patch tags) against the pins (`5b5fe805...`, `f0960f8d...`). If either moved, this ticket is READY for that image; the owner confirms by naming it.
2. Move each pin to the new digest of the **same** official image and variant, verified against the registry manifest (not a mirror); keep the version tag in the ARG comment.
3. Build both images and run Trivy with the S2-11 flags (`--ignore-unfixed --severity CRITICAL,HIGH`). Both must report 0. Show counts before and after. If a finding remains, say which package and why; no suppression.
4. If the Python or Node patch version changes, run the full test suites; say so in the PR.
5. After merge, #181's `images` job must go green; only then can S2-11 be completed.

## Acceptance criteria
Digests moved to verified current manifests; Trivy 0 fixable CRITICAL/HIGH in both images; no `.trivyignore`; no apt pin.

## Rollback
Revert the PR (the previous digests return).
