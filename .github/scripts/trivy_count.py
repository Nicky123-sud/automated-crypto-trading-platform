"""S2-11: the number of vulnerabilities in a Trivy JSON report (stdlib only).

The scan already keeps only CRITICAL and HIGH with a fix available (``--ignore-unfixed``), so any
count above zero fails the ``images`` job. A missing or unreadable report is an error, never 0.
"""

from __future__ import annotations

import json
import sys


def count(report: dict[str, object]) -> int:
    results = report.get("Results") or []
    if not isinstance(results, list):
        raise ValueError("unexpected Trivy report shape")
    return sum(len(r.get("Vulnerabilities") or []) for r in results if isinstance(r, dict))


def main(path: str) -> int:
    with open(path, encoding="utf-8") as handle:
        report = json.load(handle)
    if not isinstance(report, dict):
        raise ValueError("unexpected Trivy report shape")
    print(count(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
