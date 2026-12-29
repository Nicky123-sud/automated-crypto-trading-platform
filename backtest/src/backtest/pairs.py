"""A gate's verdict for each pair of a run (ADR-013: G1 and G2 are run and reported per pair).

Each pair is judged on its own trades by the gate's own criteria, unchanged. Two verdicts stand
side by side, so that neither has to be worked out again from the other:

- ``own_verdict``: the pair's trades alone;
- ``with_whole_run``: ``pass`` only if the whole run passes too. The pair's trades were taken
  beside the others', and in a walk-forward with settings chosen on all of them.

Which of the two decides whether a pair may be traded is **proposed** (the second) and OWNER
DECISION REQUIRED. Nothing reads either of them yet. ``failed`` names the criteria that the pair
did not meet, so a pair that fails on its number of trades alone can be told from the others.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any

__all__ = ["beside", "printed"]


def _failed(criteria: Mapping[str, Any]) -> Iterator[str]:
    """The names of the criteria not met; G2 has them once per cost level."""
    for name, met in criteria.items():
        if isinstance(met, Mapping):
            yield from _failed(met)
        elif not met:
            yield name


def beside(own: Mapping[str, Mapping[str, Any]], whole: Mapping[str, Any]) -> dict[str, Any]:
    """The verdict of each pair (``own``) beside the one of the whole run."""
    return {
        pair: {
            "own_verdict": found["verdict"],
            "with_whole_run": found["verdict"] if whole["verdict"] == "pass" else "fail",
            "failed": list(dict.fromkeys(_failed(found["criteria"]))),
            "reasons": list(found["reasons"]),
            "criteria": found["criteria"],
        }
        for pair, found in sorted(own.items())
    }


def printed(by_pair: Mapping[str, Mapping[str, Any]]) -> str:
    """The redacted form for standard output: verdicts and names of criteria, never a value.

    ``with_whole`` is short on purpose: a reader looks for ``run=`` at the end of the line."""
    return "pairs=[{}]".format(
        "; ".join(
            f"{pair} own={v['own_verdict']} with_whole={v['with_whole_run']}"
            f" failed={','.join(v['failed']) or 'none'}"
            for pair, v in by_pair.items()
        )
    )
