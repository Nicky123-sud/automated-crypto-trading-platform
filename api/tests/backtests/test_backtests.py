"""S3-11 Part A: the backtest report read API (research-run metadata from PostgreSQL only).

Fixture runs are inserted by the owner connection (``research_runs`` is append-only, so every test
uses its own strategy name and filters on it). Every response any client here receives passes
:func:`forbidden_check`: no storage location, backend, bucket, host, path or parameter reaches a
response, whatever the route or the status.
"""

from __future__ import annotations

import ast
import hashlib
import json
import secrets
import tomllib
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

import tradeapi
from tradeapi.backtests.routes import MAX_LIMIT, MAX_OFFSET

from ..admin.conftest import admin_context
from ..auth.conftest import Services, owner_execute, require_services
from ..owner.conftest import KeyClient

require_services()

API = "/api/v1/backtests"
REPO = Path(__file__).resolve().parents[3]
BUCKET = "tradeplat-research-private-fixture"  # a bucket name that must never be served
PARAMETER = "rsi_period=17"  # stands for a tuned parameter: never in any response
FORBIDDEN_KEYS = {"object_key", "backend", "bucket", "host", "path", "params", "parameters"}
CRITERIA = (
    "data_coverage",
    "profit_factor",
    "profitable_at_double_costs",
    "max_drawdown",
    "trade_count",
    "full_metric_set",
)
LABELS = {"simulated", "unavailable"}
PROVISIONAL = "The sideways-period rule awaits the owner's decision (#223)"


def keys_of(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, inner in value.items():
            yield str(key)
            yield from keys_of(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from keys_of(inner)


def forbidden_check(response: httpx.Response) -> None:
    """Applied to every response of every client in this module (an httpx response hook)."""
    response.read()
    body = response.text
    for needle in (BUCKET, PARAMETER, "s3://", "file://", "amazonaws", "/research/"):
        assert needle not in body, f"{response.request.url}: {needle!r} served"
    if response.headers.get("content-type", "").startswith("application/json"):
        assert not FORBIDDEN_KEYS & set(keys_of(response.json())), response.request.url
    assert '"live"' not in body  # a research value is never labelled live


def checked(client: KeyClient) -> KeyClient:
    client.http.event_hooks["response"].append(forbidden_check)
    return client


@pytest.fixture
def owner(make_keys: Any) -> KeyClient:
    client = checked(make_keys(platform_role="owner"))
    admin_context(client)
    return client


@pytest.fixture
def admin(make_keys: Any) -> KeyClient:
    client = checked(make_keys(platform_role="admin"))
    admin_context(client)
    return client


def strategy_name() -> str:
    return f"t_{uuid.uuid4().hex[:16]}"


def insert_run(  # noqa: PLR0913 - one keyword per column a test chooses
    services: Services,
    strategy: str,
    *,
    verdict: str | None = None,
    metrics: dict[str, str] | None = None,
    created_at: datetime | None = None,
    code_commit: str | None = "c" * 40,
) -> dict[str, Any]:
    """An artifact stored in a (fixture) S3 bucket and its run; returns the values written."""
    sha = hashlib.sha256(secrets.token_bytes(16)).hexdigest()
    row = {
        "id": str(uuid.uuid4()),
        "sha": sha,
        "object_key": f"s3://{BUCKET}/research/reports/{sha}/{PARAMETER}".ljust(64, "x"),
        "strategy": strategy,
        "start": datetime(2023, 1, 1, tzinfo=UTC),
        "end": datetime(2026, 1, 1, tzinfo=UTC),
        "config_hash": hashlib.sha256(b"config" + sha.encode()).hexdigest(),
        "inputs_hash": hashlib.sha256(b"inputs" + sha.encode()).hexdigest(),
        "verdict": verdict,
        "metrics": json.dumps(metrics or {}),
        "created_at": created_at or datetime.now(UTC),
        "commit": code_commit,
    }
    owner_execute(
        services,
        "INSERT INTO research_artifacts (sha256, kind, size_bytes, backend, object_key,"
        " inputs_hash, code_commit) VALUES (:sha, 'report', 4096, 's3', :object_key,"
        " :inputs_hash, :commit)",
        **row,
    )
    owner_execute(
        services,
        "INSERT INTO research_runs (id, strategy, run_kind, period_start, period_end, pairs,"
        " config_hash, inputs_hash, artifact_sha256, verdict, metrics, created_at)"
        " VALUES (CAST(:id AS uuid), :strategy, 'backtest', :start, :end,"
        " ARRAY['BTC/USDT', 'ETH/USDT'], :config_hash, :inputs_hash, :sha, :verdict,"
        " CAST(:metrics AS jsonb), :created_at)",
        **row,
    )
    return row


def g1_flags(**met: bool) -> dict[str, str]:
    return {f"g1_{c}": "1" if met.get(c, True) else "0" for c in CRITERIA}


METRICS = {"net_pnl": "-12.5", "max_drawdown": "0.031", "trade_count": "142"}


def listing(client: KeyClient, **query: object) -> httpx.Response:
    params = "&".join(f"{k}={v}" for k, v in query.items())
    return client.get(f"/backtests?{params}" if params else "/backtests")


# Known answers ------------------------------------------------------------------------------------


def test_the_list_and_the_detail_serve_the_known_run(owner: KeyClient, services: Services) -> None:
    strategy = strategy_name()
    row = insert_run(services, strategy, verdict="pass", metrics=METRICS | g1_flags())
    response = listing(owner, strategy=strategy)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    page = response.json()
    assert (page["total"], page["limit"], page["offset"]) == (1, 20, 0)
    (item,) = page["items"]
    simulated = {"label": "simulated"}
    assert item["id"] == row["id"]
    assert item["strategy"] == {"value": strategy, **simulated}
    assert item["run_kind"] == {"value": "backtest", **simulated}
    assert item["period_start"] == {"value": "2023-01-01T00:00:00Z", **simulated}
    assert item["period_end"] == {"value": "2026-01-01T00:00:00Z", **simulated}
    assert item["pairs"] == {"value": ["BTC/USDT", "ETH/USDT"], **simulated}
    assert item["config_hash"] == {"value": row["config_hash"], **simulated}
    assert item["inputs_hash"] == {"value": row["inputs_hash"], **simulated}
    assert item["artifact"] == {
        "sha256": {"value": row["sha"], **simulated},
        "kind": {"value": "report", **simulated},
        "size_bytes": {"value": 4096, **simulated},
    }
    assert item["code_commit"] == {"value": "c" * 40, **simulated}
    assert item["created_at"]["label"] == "simulated"
    assert item["verdict"] == {
        "status": "pass",
        "label": "simulated",
        "criteria": dict.fromkeys(sorted(CRITERIA), True),
        "provisional": True,  # B1: no rule marker on this run, so provisional
        "provisional_reason": PROVISIONAL,
    }
    assert item["metrics"] == {name: {"value": v, **simulated} for name, v in METRICS.items()}
    assert item["report_body"]["value"] is None and item["report_body"]["label"] == "unavailable"
    assert item["charts"]["value"] is None and item["charts"]["label"] == "unavailable"
    assert "not served" in item["report_body"]["reason"]

    detail = owner.get(f"/backtests/{row['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json() == item


def test_a_failed_g1_criterion_is_shown_without_its_value(
    admin: KeyClient, services: Services
) -> None:
    strategy = strategy_name()
    insert_run(services, strategy, verdict="fail", metrics=g1_flags(trade_count=False))
    (item,) = listing(admin, strategy=strategy).json()["items"]
    assert item["verdict"]["status"] == "fail"
    assert item["verdict"]["criteria"]["trade_count"] is False
    assert item["metrics"] == {}  # only what the runner wrote; the flags are not metrics


def test_a_run_recorded_before_g1_was_wired_is_not_evaluated(
    owner: KeyClient, services: Services
) -> None:
    """Limit 3: no g1 flags means no G1 evaluation, whatever the stored verdict column says."""
    strategy = strategy_name()
    old_pass = insert_run(services, strategy, verdict="pass", metrics=METRICS)
    old_empty = insert_run(services, strategy, verdict=None)
    flags_without_verdict = insert_run(services, strategy, verdict=None, metrics=g1_flags())
    for row in (old_pass, old_empty, flags_without_verdict):
        verdict = owner.get(f"/backtests/{row['id']}").json()["verdict"]
        assert verdict == {
            "status": "not_evaluated",
            "label": "unavailable",
            "criteria": None,
            "provisional": False,
            "provisional_reason": None,
        }


def test_a_missing_value_is_unavailable_never_invented(
    owner: KeyClient, services: Services
) -> None:
    strategy = strategy_name()
    row = insert_run(services, strategy, code_commit=None)
    item = owner.get(f"/backtests/{row['id']}").json()
    assert item["code_commit"] == {"value": None, "label": "unavailable"}
    assert item["metrics"] == {}


def test_an_empty_store_gives_an_empty_list(owner: KeyClient) -> None:
    page = listing(owner, strategy=strategy_name()).json()
    assert page == {"items": [], "limit": 20, "offset": 0, "total": 0}


def test_an_unknown_run_is_not_found(owner: KeyClient) -> None:
    response = owner.get(f"/backtests/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
    assert owner.get("/backtests/not-a-uuid").status_code == 422


def test_every_value_carries_a_label(owner: KeyClient, services: Services) -> None:
    strategy = strategy_name()
    insert_run(services, strategy, verdict="inconclusive", metrics=METRICS | g1_flags())
    insert_run(services, strategy, code_commit=None)
    for item in listing(owner, strategy=strategy).json()["items"]:
        for name, value in item.items():
            if name == "id":
                continue
            parts = list(value.values()) if name in {"artifact", "metrics"} else [value]
            for part in parts:
                assert part["label"] in LABELS, (name, part)
                if part["label"] == "unavailable" and "value" in part:
                    assert part["value"] is None


# Paging -------------------------------------------------------------------------------------------


def test_paging_is_newest_first_and_bounded(owner: KeyClient, services: Services) -> None:
    strategy = strategy_name()
    base = datetime(2026, 12, 1, tzinfo=UTC)
    ids = [
        insert_run(services, strategy, created_at=base + timedelta(hours=h))["id"] for h in range(3)
    ]
    first = listing(owner, strategy=strategy, limit=2).json()
    second = listing(owner, strategy=strategy, limit=2, offset=2).json()
    assert [i["id"] for i in first["items"]] == [ids[2], ids[1]]
    assert [i["id"] for i in second["items"]] == [ids[0]]
    assert first["total"] == second["total"] == 3
    assert listing(owner, strategy=strategy, limit=MAX_LIMIT).status_code == 200
    assert listing(owner, strategy=strategy, offset=MAX_OFFSET).status_code == 200
    for query in (
        {"limit": 0},
        {"limit": MAX_LIMIT + 1},
        {"offset": -1},
        {"offset": MAX_OFFSET + 1},
        {"strategy": "Not-A-Name"},
    ):
        assert listing(owner, **query).status_code == 422, query


# RBAC: owner and platform admin only ------------------------------------------------------------


def test_only_the_platform_owner_and_admin_may_read(
    make_keys: Any, services: Services, owner: KeyClient, admin: KeyClient
) -> None:
    row = insert_run(services, strategy_name(), verdict="pass", metrics=g1_flags())
    paths = (API.removeprefix("/api/v1"), f"/backtests/{row['id']}")
    for allowed in (owner, admin):
        for path in paths:
            assert allowed.get(path).status_code == 200

    trader = checked(make_keys())  # an account owner, viewer context
    viewer = checked(make_keys(accounts=0))
    owner_execute(
        services,
        "INSERT INTO account_memberships (account_id, user_id, role, granted_by)"
        " VALUES (:a, :u, 'viewer', :g)",
        a=trader.user.accounts[0],
        u=viewer.user.id,
        g=trader.user.id,
    )
    assert (
        viewer.auth.post("/account", {"account_id": str(trader.user.accounts[0])}).status_code
        == 200
    )
    unprivileged_owner = checked(make_keys(platform_role="owner"))  # still in the viewer context
    for refused in (trader, viewer, unprivileged_owner):
        for path in paths:
            response = refused.get(path)
            assert response.status_code == 403, (path, response.text)
            assert response.json()["code"] == "forbidden"

    anonymous = checked(make_keys())
    anonymous.http.cookies.clear()
    for path in paths:
        response = anonymous.get(path)
        assert response.status_code == 401
        assert response.json()["code"] == "unauthorized"


# Dependency rule ----------------------------------------------------------------------------------


def lock_closure(package: str) -> set[str]:
    """Every package ``uv sync --package <package> --no-dev`` installs, read from uv.lock."""
    lock = tomllib.loads((REPO / "uv.lock").read_text(encoding="utf-8"))
    by_name = {p["name"]: p for p in lock["package"]}
    seen: set[str] = set()
    todo = [package]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        entry = by_name[name]
        todo.extend(d["name"] for d in entry.get("dependencies", []))
        if name != package:  # a dependency's extras, all of them (an over-approximation)
            for extra in entry.get("optional-dependencies", {}).values():
                todo.extend(d["name"] for d in extra)
    return seen


def test_the_api_installs_no_backtest_package_and_no_boto3() -> None:
    installed = lock_closure("tradeapi")
    assert {"fastapi", "sqlalchemy", "tradecore"} <= installed  # the closure is real
    assert not {"backtest", "boto3", "botocore", "s3transfer"} & installed
    root = Path(tradeapi.__file__).resolve().parent
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                assert name.split(".")[0] not in {"backtest", "boto3", "botocore"}, path
    dockerfile = (REPO / "api" / "Dockerfile").read_text(encoding="utf-8")
    assert "--package tradeapi" in dockerfile and "boto3" not in dockerfile


# B1: a G1 verdict is provisional while the sideways rule (#223) is a proposal ---------------------


@pytest.mark.parametrize(
    ("marker", "provisional"),
    [({"g1rule_sideways": "proposed"}, True), ({}, True), ({"g1rule_sideways": "approved"}, False)],
)
def test_an_evaluated_verdict_says_whether_it_is_provisional(
    owner: KeyClient, services: Services, marker: dict[str, str], provisional: bool
) -> None:
    row = insert_run(
        services, strategy_name(), verdict="fail", metrics=METRICS | g1_flags() | marker
    )
    item = owner.get(f"/backtests/{row['id']}").json()
    assert item["verdict"]["status"] == "fail"
    assert item["verdict"]["provisional"] is provisional
    assert item["verdict"]["provisional_reason"] == (PROVISIONAL if provisional else None)
    assert "g1rule_sideways" not in item["metrics"]  # a rule status, never shown as a metric
    assert item["metrics"] == {n: {"value": v, "label": "simulated"} for n, v in METRICS.items()}


def test_a_not_evaluated_run_is_never_provisional(owner: KeyClient, services: Services) -> None:
    row = insert_run(
        services, strategy_name(), verdict="pass", metrics={"g1rule_sideways": "proposed"}
    )
    verdict = owner.get(f"/backtests/{row['id']}").json()["verdict"]
    assert (verdict["status"], verdict["provisional"], verdict["provisional_reason"]) == (
        "not_evaluated",
        False,
        None,
    )
