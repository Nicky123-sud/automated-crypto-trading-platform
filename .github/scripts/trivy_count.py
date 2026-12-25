"""S2-11: the number of vulnerabilities in a Trivy JSON report (stdlib only).

The scan already keeps only CRITICAL and HIGH with a fix available (``--ignore-unfixed``), so any
count above zero fails the ``images`` job. A missing, unreadable or empty report (no image name
or nothing scanned) is an error, never 0.
With ``--table`` it prints one Markdown row per finding (target, package, installed and fixed
versions, severity, ID) instead, for the job summary: public advisory data, no secrets.
"""

from __future__ import annotations

import json
import sys


def _vulnerabilities(report: dict[str, object]) -> list[tuple[str, dict[str, object]]]:
    results = report.get("Results")
    if not isinstance(results, list):
        raise ValueError("unexpected Trivy report shape")
    if not report.get("ArtifactName") or not any(
        isinstance(r, dict) and r.get("Target") for r in results
    ):
        raise ValueError("the Trivy report names no image or scanned nothing")
    found: list[tuple[str, dict[str, object]]] = []
    for result in results:
        if isinstance(result, dict):
            target = str(result.get("Target", ""))
            found.extend(
                (target, v) for v in result.get("Vulnerabilities") or [] if isinstance(v, dict)
            )
    return found


def count(report: dict[str, object]) -> int:
    return len(_vulnerabilities(report))


def table(report: dict[str, object]) -> list[str]:
    rows = ["| Target | Package | Installed | Fixed | Severity | ID |", "|---|---|---|---|---|---|"]
    for target, v in sorted(
        _vulnerabilities(report), key=lambda item: (str(item[1].get("PkgName")), item[0])
    ):
        cells = [
            target,
            v.get("PkgName"),
            v.get("InstalledVersion"),
            v.get("FixedVersion"),
            v.get("Severity"),
            v.get("VulnerabilityID"),
        ]
        rows.append("| " + " | ".join(str(c) for c in cells) + " |")
    return rows


def main(path: str, *flags: str) -> int:
    with open(path, encoding="utf-8") as handle:
        report = json.load(handle)
    if not isinstance(report, dict):
        raise ValueError("unexpected Trivy report shape")
    if "--table" in flags:
        print("\n".join(table(report)))
    else:
        print(count(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], *sys.argv[2:]))
