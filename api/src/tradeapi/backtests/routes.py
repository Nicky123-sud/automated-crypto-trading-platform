"""Backtest report read API: research-run metadata from PostgreSQL only (S3-11 Part A, #57).

- ``GET /api/v1/backtests?limit&offset&strategy`` (``platform_admin``: the platform admin and the
  platform owner, in the admin context): research runs, newest first, ``limit`` 1 to 100
  (default 20), ``offset`` 0 to 10,000, optional ``strategy`` filter; ``total`` counts the rows.
- ``GET /api/v1/backtests/{run_id}`` (same): one run; an unknown id is 404.

Research rows belong to no account, so no account role reads them; a viewer or trader (account
context) is refused 403, an anonymous caller 401.

Served per run: its id, strategy, run kind, period, pairs, configuration and inputs hashes, the
report artifact's SHA-256, kind and size, the code commit, when it was recorded, the verdict and
the metrics JSONB exactly as the runner wrote them (Decimal strings). Every value carries a label:
``simulated`` (a research result, never live) or ``unavailable`` (no value; nothing is
invented). **Never** served: the artifact's ``object_key`` or ``backend``, a bucket, host or
path, or any parameter value (A32): the queries do not read them.

Hard limits (S3-11 Part A):

1. Report bodies (full reports, trade lists, logs) are not served: ``report_body`` is always
   ``unavailable``, never a fabricated value.
2. Charts (equity curves, drawdown) are not available, for the same reason: ``charts`` is
   ``unavailable``.
3. Historical G1 verdicts: ``research_runs`` is append-only, so a run recorded before the runner
   evaluated G1 (it then has no ``g1_*`` criterion flags in its metrics) is shown as
   ``not_evaluated``, whatever its stored verdict column holds. Only a new run records a G1
   verdict; nothing back-fills or rewrites old rows.
   B1 (#223): an evaluated verdict carries ``provisional: true`` and a fixed
   ``provisional_reason`` unless its run recorded the sideways rule as ``"approved"``
   (``g1rule_sideways``); that marker is a rule status, never shown as a metric.
4. Metrics are only those the runner wrote to the ``metrics`` JSONB.
5. Serving report bodies later needs a separate read-only worker and the owner's approval of the
   S3 bucket's creation and spend (A42).

The API image installs neither the ``backtest`` package nor ``boto3`` (a test checks it).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from http import HTTPStatus
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from tradeapi.auth.routes import NO_STORE, auth_service, rate_limit
from tradeapi.backtests import store
from tradeapi.db import platform_tx
from tradeapi.errors import ApiError
from tradeapi.owner.stepup import authz_of
from tradeapi.rbac import Declaration, requires

__all__ = ["G1_PREFIX", "MAX_LIMIT", "MAX_OFFSET", "router"]

MAX_LIMIT: Final = 100
DEFAULT_LIMIT: Final = 20
MAX_OFFSET: Final = 10_000
STRATEGY: Final = r"^[a-z][a-z0-9_]{0,63}$"
G1_PREFIX: Final = "g1_"  # the runner's per-criterion flags: "1" met, "0" not met (no values)
RULE_PREFIX: Final = "g1rule_"  # B1: the status of a G1 rule, not a metric
SIDEWAYS_RULE: Final = "g1rule_sideways"
PROVISIONAL_REASON: Final = "The sideways-period rule awaits the owner's decision (#223)"
SIMULATED: Final = "simulated"
UNAVAILABLE: Final = "unavailable"
BODY_REASON: Final = (
    "Report bodies are not served: the API reads PostgreSQL metadata only. Serving them needs a"
    " read-only worker and the owner's approval of the S3 bucket (A42)."
)
CHART_REASON: Final = "Charts need the report body, which is not served (PostgreSQL metadata only)."

NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")

router = APIRouter(prefix="/api/v1", tags=["backtests"], dependencies=[Depends(rate_limit)])
READ = [requires(Declaration.PLATFORM_ADMIN)]

Label = Literal["simulated", "unavailable"]


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True)


class LabelledText(_Out):
    value: str | None
    label: Label


class LabelledInt(_Out):
    value: int | None
    label: Label


class LabelledTime(_Out):
    value: datetime | None
    label: Label


class LabelledList(_Out):
    value: list[str] | None
    label: Label


class NotServed(_Out):
    value: None = None
    label: Literal["unavailable"] = "unavailable"
    reason: str


class ArtifactOut(_Out):
    sha256: LabelledText
    kind: LabelledText
    size_bytes: LabelledInt


class VerdictOut(_Out):
    """The G1 verdict: ``not_evaluated`` for a run recorded before the runner evaluated G1."""

    status: Literal["pass", "fail", "inconclusive", "not_evaluated"]
    label: Label
    criteria: dict[str, bool] | None
    # B1: true for an evaluated run unless its sideways rule was recorded as "approved" (#223).
    provisional: bool = False
    provisional_reason: str | None = None


class RunOut(_Out):
    id: UUID
    strategy: LabelledText
    run_kind: LabelledText
    period_start: LabelledTime
    period_end: LabelledTime
    pairs: LabelledList
    config_hash: LabelledText
    inputs_hash: LabelledText
    artifact: ArtifactOut
    code_commit: LabelledText
    created_at: LabelledTime
    verdict: VerdictOut
    metrics: dict[str, LabelledText]
    report_body: NotServed
    charts: NotServed


class RunPage(_Out):
    items: list[RunOut]
    limit: int
    offset: int
    total: int


def _text(value: str | None) -> LabelledText:
    return LabelledText(value=value, label=SIMULATED if value is not None else UNAVAILABLE)


def _time(value: datetime | None) -> LabelledTime:
    return LabelledTime(value=value, label=SIMULATED if value is not None else UNAVAILABLE)


def _verdict(stored: str | None, metrics: Mapping[str, Any]) -> VerdictOut:
    flags = {k.removeprefix(G1_PREFIX): v for k, v in metrics.items() if k.startswith(G1_PREFIX)}
    if not flags or stored not in ("pass", "fail", "inconclusive"):
        return VerdictOut(status="not_evaluated", label=UNAVAILABLE, criteria=None)
    provisional = metrics.get(SIDEWAYS_RULE) != "approved"  # "proposed", absent or anything else
    return VerdictOut(
        status=stored,  # type: ignore[arg-type]  # narrowed by the membership test above
        label=SIMULATED,
        criteria={name: flag == "1" for name, flag in sorted(flags.items())},
        provisional=provisional,
        provisional_reason=PROVISIONAL_REASON if provisional else None,
    )


def _metrics(metrics: Mapping[str, Any]) -> dict[str, LabelledText]:
    return {
        name: _text(value if isinstance(value, str) else None)
        for name, value in sorted(metrics.items())
        if not name.startswith((G1_PREFIX, RULE_PREFIX))
    }


def run_out(row: store.RunRow) -> RunOut:
    metrics: Mapping[str, Any] = row.metrics if isinstance(row.metrics, Mapping) else {}
    return RunOut(
        id=row.id,
        strategy=_text(row.strategy),
        run_kind=_text(row.run_kind),
        period_start=_time(row.period_start),
        period_end=_time(row.period_end),
        pairs=LabelledList(value=list(row.pairs), label=SIMULATED),
        config_hash=_text(row.config_hash),
        inputs_hash=_text(row.inputs_hash),
        artifact=ArtifactOut(
            sha256=_text(row.artifact_sha256),
            kind=_text(row.artifact_kind),
            size_bytes=LabelledInt(value=row.artifact_size_bytes, label=SIMULATED),
        ),
        code_commit=_text(row.code_commit),
        created_at=_time(row.created_at),
        verdict=_verdict(row.verdict, metrics),
        metrics=_metrics(metrics),
        report_body=NotServed(reason=BODY_REASON),
        charts=NotServed(reason=CHART_REASON),
    )


@router.get("/backtests", response_model=RunPage, dependencies=READ)
async def list_backtests(
    request: Request,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    strategy: str | None = Query(None, pattern=STRATEGY),
) -> JSONResponse:
    async with platform_tx(auth_service(request).engine, authz_of(request)) as conn:
        rows = await store.list_runs(conn, limit=limit, offset=offset, strategy=strategy)
        total = await store.count_runs(conn, strategy=strategy)
    page = RunPage(items=[run_out(r) for r in rows], limit=limit, offset=offset, total=total)
    return JSONResponse(page.model_dump(mode="json"), headers=NO_STORE)


@router.get("/backtests/{run_id}", response_model=RunOut, dependencies=READ)
async def get_backtest(run_id: UUID, request: Request) -> JSONResponse:
    async with platform_tx(auth_service(request).engine, authz_of(request)) as conn:
        row = await store.get_run(conn, run_id)
    if row is None:
        raise NOT_FOUND
    return JSONResponse(run_out(row).model_dump(mode="json"), headers=NO_STORE)
