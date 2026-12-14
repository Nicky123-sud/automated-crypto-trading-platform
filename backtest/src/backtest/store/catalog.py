"""The research catalog in PostgreSQL (S3-10, migration 0012): metadata only (A42, A32).

``research_artifacts`` records what the store holds; ``research_runs`` records each run's
strategy, period, pairs, configuration and inputs hashes, the artifact with its report, a
verdict and metrics. Metrics are Decimal strings (NEW-6: never floats); a run holds the
**hash** of its configuration, never a tuned value. Both tables are append-only (a trigger).

:func:`store_and_record` writes the object first and the catalog second. If the catalog insert
fails, the object stays in the store without a catalog row: :class:`OrphanObjectError` names its
hash so it can be recorded or ignored, and the run is not reported as complete.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Final, Literal
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from backtest.store.manifest import Kind, Manifest, StoreError

__all__ = [
    "PAIRS",
    "OrphanObjectError",
    "Run",
    "record_artifact",
    "record_run",
    "store_and_record",
]

PAIRS: Final = ("BTC/USDT", "ETH/USDT", "BNB/USDT")
RunKind = Literal["backtest", "walk_forward", "monte_carlo", "calibration"]
Verdict = Literal["pass", "fail", "inconclusive"]
_DECIMAL: Final = re.compile(r"^-?\d+(\.\d+)?$")
# S3-11 B1: the one kind of non-number a run may record: the status of a G1 rule (#223).
_RULE_PREFIX: Final = "g1rule_"
_RULE_STATUSES: Final = frozenset({"proposed", "approved"})


class OrphanObjectError(StoreError):
    """The object was stored but its catalog row was not written."""

    def __init__(self, sha256: str) -> None:
        super().__init__(f"stored object {sha256} has no catalog row; the run is not complete")
        self.sha256 = sha256


@dataclass(frozen=True)
class Run:
    strategy: str
    run_kind: RunKind
    period_start: datetime
    period_end: datetime
    pairs: Sequence[str]
    config_hash: str
    inputs_hash: str
    verdict: Verdict | None = None
    metrics: Mapping[str, object] | None = None  # Decimal strings only (checked)

    def __post_init__(self) -> None:
        if self.period_start.tzinfo is None or self.period_end.tzinfo is None:
            raise ValueError("the period must be timezone-aware (UTC)")
        if not set(self.pairs) <= set(PAIRS) or not self.pairs:
            raise ValueError(f"pairs must be a non-empty subset of {PAIRS}")
        for name, value in (self.metrics or {}).items():
            if name.startswith(_RULE_PREFIX):
                if value not in _RULE_STATUSES:
                    raise ValueError(f"metric {name!r} must be 'proposed' or 'approved'")
                continue
            if not isinstance(value, str) or not _DECIMAL.match(value):
                raise ValueError(f"metric {name!r} must be a Decimal string, never a float")
            try:
                Decimal(value)
            except InvalidOperation as exc:  # pragma: no cover - the pattern already excludes it
                raise ValueError(f"metric {name!r} is not a decimal") from exc


def record_artifact(conn: Connection, manifest: Manifest, backend: str, object_key: str) -> None:
    conn.execute(
        text(
            "INSERT INTO research_artifacts"
            " (sha256, kind, size_bytes, backend, object_key, inputs_hash, code_commit)"
            " VALUES (:s, :k, :n, :b, :o, :i, :c) ON CONFLICT (sha256) DO NOTHING"
        ),
        {
            "s": manifest.sha256,
            "k": manifest.kind,
            "n": manifest.size,
            "b": backend,
            "o": object_key,
            "i": manifest.inputs_hash,
            "c": manifest.code_commit,
        },
    )


def record_run(conn: Connection, run: Run, artifact_sha256: str) -> UUID:
    row = conn.execute(
        text(
            "INSERT INTO research_runs (strategy, run_kind, period_start, period_end, pairs,"
            " config_hash, inputs_hash, artifact_sha256, verdict, metrics)"
            " VALUES (:s, :k, :ps, :pe, :p, :c, :i, :a, :v, CAST(:m AS jsonb)) RETURNING id"
        ),
        {
            "s": run.strategy,
            "k": run.run_kind,
            "ps": run.period_start,
            "pe": run.period_end,
            "p": list(run.pairs),
            "c": run.config_hash,
            "i": run.inputs_hash,
            "a": artifact_sha256,
            "v": run.verdict,
            "m": json.dumps(dict(run.metrics or {}), sort_keys=True),
        },
    ).scalar_one()
    return UUID(str(row))


def store_and_record(  # noqa: PLR0913 - the object, the catalog and the provenance fields
    store: object,
    conn: Connection,
    kind: Kind,
    data: bytes,
    *,
    run: Run | None = None,
    inputs_hash: str | None = None,
    code_commit: str | None = None,
) -> tuple[Manifest, UUID | None]:
    """Put ``data`` in ``store``, then catalog it (and ``run``) in one transaction of ``conn``."""
    manifest: Manifest = store.put(  # type: ignore[attr-defined]
        kind, data, inputs_hash=inputs_hash, code_commit=code_commit
    )
    try:
        with conn.begin_nested():
            record_artifact(
                conn,
                manifest,
                store.backend,  # type: ignore[attr-defined]
                store.object_key(manifest.sha256),  # type: ignore[attr-defined]
            )
            run_id = record_run(conn, run, manifest.sha256) if run is not None else None
    except SQLAlchemyError:
        raise OrphanObjectError(manifest.sha256) from None
    return manifest, run_id
