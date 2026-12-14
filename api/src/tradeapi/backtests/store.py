"""Reads of the research catalog (``research_runs`` joined to ``research_artifacts``, S3-10).

``api_app`` has SELECT on both tables (migration 0012). The queries name every column they read:
never ``object_key`` or ``backend`` (where and how a body is stored), so neither can reach a
response by accident. Research rows carry no account (platform-level data, no RLS).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncConnection

__all__ = ["RunRow", "count_runs", "get_run", "list_runs"]

# Fully literal statements (no string building; semgrep avoid-sqlalchemy-text): bound values only.
_LIST: Final = text(
    "SELECT r.id, r.strategy, r.run_kind, r.period_start, r.period_end, r.pairs,"
    " r.config_hash, r.inputs_hash, r.artifact_sha256, a.kind AS artifact_kind,"
    " a.size_bytes AS artifact_size_bytes, a.code_commit, r.created_at, r.verdict, r.metrics"
    " FROM research_runs r JOIN research_artifacts a ON a.sha256 = r.artifact_sha256"
    " WHERE (CAST(:strategy AS text) IS NULL OR r.strategy = CAST(:strategy AS text))"
    " ORDER BY r.created_at DESC, r.id DESC LIMIT :limit OFFSET :offset"
)
_COUNT: Final = text(
    "SELECT count(*)"
    " FROM research_runs r JOIN research_artifacts a ON a.sha256 = r.artifact_sha256"
    " WHERE (CAST(:strategy AS text) IS NULL OR r.strategy = CAST(:strategy AS text))"
)
_ONE: Final = text(
    "SELECT r.id, r.strategy, r.run_kind, r.period_start, r.period_end, r.pairs,"
    " r.config_hash, r.inputs_hash, r.artifact_sha256, a.kind AS artifact_kind,"
    " a.size_bytes AS artifact_size_bytes, a.code_commit, r.created_at, r.verdict, r.metrics"
    " FROM research_runs r JOIN research_artifacts a ON a.sha256 = r.artifact_sha256"
    " WHERE r.id = :id"
)


@dataclass(frozen=True)
class RunRow:
    id: UUID
    strategy: str
    run_kind: str
    period_start: datetime
    period_end: datetime
    pairs: Sequence[str]
    config_hash: str
    inputs_hash: str
    artifact_sha256: str
    artifact_kind: str
    artifact_size_bytes: int
    code_commit: str | None
    created_at: datetime
    verdict: str | None
    metrics: Mapping[str, Any]


def _row(mapping: RowMapping) -> RunRow:
    return RunRow(**{name: mapping[name] for name in RunRow.__dataclass_fields__})


async def list_runs(
    conn: AsyncConnection, *, limit: int, offset: int, strategy: str | None
) -> list[RunRow]:
    """Newest first; ``id`` breaks ties so paging is stable."""
    result = await conn.execute(_LIST, {"limit": limit, "offset": offset, "strategy": strategy})
    return [_row(m) for m in result.mappings()]


async def count_runs(conn: AsyncConnection, *, strategy: str | None) -> int:
    result = await conn.execute(_COUNT, {"strategy": strategy})
    return int(result.scalar_one())


async def get_run(conn: AsyncConnection, run_id: UUID) -> RunRow | None:
    result = await conn.execute(_ONE, {"id": run_id})
    mapping = result.mappings().one_or_none()
    return None if mapping is None else _row(mapping)
