#!/usr/bin/env sh
# Publish the issue specifications of ONE approved phase to GitHub.
#
# Usage:  .github/scripts/publish_phase_issues.sh <phase-number> [--apply]
#
# Without --apply it only prints what it would do (dry run). With --apply it creates each issue
# whose title does not already exist (open or closed), with the labels and milestone from the spec,
# then prints the issue URL so the number can be recorded in the spec's "GitHub" row.
#
# A25 (3 Dec 2026): every Phase 2-9 spec is already published (#35-#107, label status:not-authorised).
# Use this for new specs only; it skips existing titles. Publishing never authorises work.
set -eu

phase="${1:?usage: publish_phase_issues.sh <phase-number> [--apply]}"
apply="${2:-}"
dir="docs/roadmap/issues/phase-$(printf '%02d' "$phase")"
[ -d "$dir" ] || { echo "no specs in $dir" >&2; exit 1; }

case "$phase" in
  2) milestone="Phase 2: Backend and owner dashboard" ;;
  3) milestone="Phase 3: Trading research and backtesting" ;;
  4) milestone="Phase 4: Risk and execution" ;;
  5) milestone="Phase 5: Machine learning" ;;
  6) milestone="Phase 6: Paper trading and operational monitoring" ;;
  7) milestone="Phase 7: System validation" ;;
  8) milestone="Phase 8: Small-live readiness (separate owner decision)" ;;
  9) milestone="Phase 9: Controlled operation (separate owner decision)" ;;
  *) echo "unknown phase $phase" >&2; exit 1 ;;
esac

existing="$(gh issue list --state all --limit 500 --json title --jq '.[].title')"

for spec in "$dir"/S*.md; do
  title="$(sed -n '1s/^# //p' "$spec")"
  labels="$(grep -m1 '^| Labels |' "$spec" | sed -e 's/^| Labels | //' -e 's/ |$//' -e 's/`//g' -e 's/, /,/g')"
  if printf '%s\n' "$existing" | grep -Fxq "$title"; then
    echo "skip (exists): $title"
    continue
  fi
  if [ "$apply" = "--apply" ]; then
    gh issue create --title "$title" --body-file "$spec" --label "$labels,status:not-authorised" --milestone "$milestone"
  else
    echo "would create: $title  [labels: $labels] [milestone: $milestone]"
  fi
done
