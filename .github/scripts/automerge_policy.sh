#!/usr/bin/env bash
# A73: fetch the live state of one pull request (read only) and apply automerge_policy.py to it.
# Any failed request fails the check. Needs GH_TOKEN, REPO (owner/name) and PR (number).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
gh api "repos/$REPO/pulls/$PR" > "$out/pull.json"
gh api --paginate --slurp "repos/$REPO/pulls/$PR/files?per_page=100" > "$out/files.json"
gh api --paginate --slurp "repos/$REPO/pulls/$PR/reviews?per_page=100" > "$out/reviews.json"
gh api --paginate --slurp "repos/$REPO/issues?labels=automation-stop&state=open&per_page=100" > "$out/stop.json"
python3 "$here/automerge_policy.py" "$out" "$here/../workflows/ci.yml" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
