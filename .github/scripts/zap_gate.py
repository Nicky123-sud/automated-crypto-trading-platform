"""S2-11: fail the ``dast`` job on any High alert in a ZAP baseline JSON report (stdlib only).

Prints the number of alerts per risk level and the High ones by name. Exit 1 on any High
(riskcode 3) alert, or if the report is missing, not a ZAP report, or lists no
scanned site (never a silent pass).
Exceptions, if ever needed, go in ``.zap/rules.tsv`` with a reason and an expiry date.
"""

from __future__ import annotations

import json
import sys
from collections import Counter

RISK = {"0": "Informational", "1": "Low", "2": "Medium", "3": "High"}


def alerts(report: dict[str, object]) -> list[dict[str, object]]:
    sites = report.get("site")
    if not isinstance(sites, list):
        raise ValueError("not a ZAP JSON report")
    scanned = [
        s
        for s in sites
        if isinstance(s, dict) and s.get("@name") and isinstance(s.get("alerts"), list)
    ]
    if not scanned:
        raise ValueError("the ZAP report lists no scanned site")
    found: list[dict[str, object]] = []
    for site in sites:
        if isinstance(site, dict) and isinstance(site.get("alerts"), list):
            found.extend(a for a in site["alerts"] if isinstance(a, dict))
    return found


def main(path: str) -> int:
    with open(path, encoding="utf-8") as handle:
        report = json.load(handle)
    if not isinstance(report, dict):
        raise ValueError("not a ZAP JSON report")
    found = alerts(report)
    levels = Counter(RISK.get(str(a.get("riskcode")), "Unknown") for a in found)
    print("ZAP baseline alerts: " + ", ".join(f"{k} {levels.get(k, 0)}" for k in RISK.values()))
    high = sorted(
        {str(a.get("name") or a.get("alert")) for a in found if str(a.get("riskcode")) == "3"}
    )
    for name in high:
        print(f"HIGH: {name}")
    return 1 if high or levels.get("Unknown") else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
