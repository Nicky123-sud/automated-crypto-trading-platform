#!/usr/bin/env sh
# Publish the issue specifications (S*.md and TD-*.md) of ONE phase to GitHub, idempotently.
#
# Usage:  .github/scripts/publish_phase_issues.sh <phase-number> [--apply] [--not-authorised]
#
# A thin wrapper around publish_issues.py (TD-22, #201); see its docstring. Without --apply it only
# prints what it would do (dry run). A spec counts as published when any issue, open or closed,
# has a title starting with the same [ID], so running it again creates nothing. The
# status:not-authorised label is added only with --not-authorised (Phases 3 to 9 are authorised,
# A37). Publishing never authorises work (A25).
set -eu

exec "${PYTHON:-python3}" "$(dirname "$0")/publish_issues.py" "$@"
