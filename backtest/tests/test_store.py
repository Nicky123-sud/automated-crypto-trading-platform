"""S3-10: the research store's local backend, manifest and configuration (no services)."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from backtest.store import (
    KINDS,
    IntegrityError,
    LocalStore,
    Manifest,
    S3Store,
    StoreError,
    open_store,
    sha256_hex,
)
from hypothesis import given, settings
from hypothesis import strategies as st

COMMIT = "a" * 40
INPUTS = "b" * 64


# Configuration ------------------------------------------------------------------------------------


def test_unset_means_refuse(tmp_path: Path) -> None:
    for environ in ({}, {"RESEARCH_STORE": ""}, {"RESEARCH_STORE": "   "}):
        with pytest.raises(StoreError, match="RESEARCH_STORE is not set"):
            open_store(environ, repo_root=tmp_path / "repo")


def test_a_local_path_outside_the_repository_is_accepted(tmp_path: Path) -> None:
    store = open_store({"RESEARCH_STORE": (tmp_path / "store").as_uri()}, repo_root=tmp_path / "r")
    assert isinstance(store, LocalStore) and store.backend == "file"


@pytest.mark.parametrize("inside", ["", "results", "backtest/.private/x"])
def test_a_local_path_inside_the_repository_is_refused(tmp_path: Path, inside: str) -> None:
    repo = tmp_path / "repo"
    target = repo / inside
    with pytest.raises(StoreError, match="outside the repository"):
        open_store({"RESEARCH_STORE": target.as_uri()}, repo_root=repo)


def test_the_real_repository_is_refused() -> None:
    here = Path(__file__).resolve().parents[2] / "research-data"
    with pytest.raises(StoreError, match="outside the repository"):
        open_store({"RESEARCH_STORE": here.as_uri()})


@pytest.mark.parametrize(
    "url",
    ["relative/path", "file://host/share/x", "http://example.test/x", "s3://", "ftp://x/y"],
)
def test_unknown_or_incomplete_locations_are_refused(tmp_path: Path, url: str) -> None:
    with pytest.raises(StoreError):
        open_store({"RESEARCH_STORE": url}, repo_root=tmp_path / "repo")


def test_a_file_url_with_a_relative_path_is_refused(tmp_path: Path) -> None:
    with pytest.raises(StoreError, match="absolute"):
        open_store({"RESEARCH_STORE": "file:relative/path"}, repo_root=tmp_path / "repo")


def test_an_s3_location_uses_the_given_client(tmp_path: Path) -> None:
    client = object()
    store = open_store(
        {"RESEARCH_STORE": "s3://research-bucket/runs/v1/"}, repo_root=tmp_path, s3_client=client
    )
    assert isinstance(store, S3Store)
    assert (store.bucket, store.prefix, store.client) == ("research-bucket", "runs/v1", client)


def test_the_local_store_needs_an_absolute_root() -> None:
    with pytest.raises(StoreError, match="absolute"):
        LocalStore(Path("relative"))


# Local round trip and tamper detection -----------------------------------------------------------


def test_round_trip_with_manifest(tmp_path: Path) -> None:
    store = LocalStore(tmp_path)
    data = b'{"verdict": "fail"}'
    manifest = store.put("report", data, inputs_hash=INPUTS, code_commit=COMMIT)
    assert manifest.sha256 == sha256_hex(data) and manifest.size == len(data)
    assert store.get(manifest.sha256) == data
    assert store.manifest(manifest.sha256) == manifest
    assert (tmp_path / manifest.sha256[:2] / manifest.sha256).read_bytes() == data
    assert store.object_key(manifest.sha256) == f"{manifest.sha256[:2]}/{manifest.sha256}"
    assert manifest.created_at.endswith("+00:00")


@settings(deadline=None)  # every put fsyncs; slow on network or synced disks, not a logic issue
@given(st.binary(max_size=2048), st.sampled_from(sorted(KINDS)))
def test_any_bytes_round_trip(
    tmp_path_factory: pytest.TempPathFactory, data: bytes, kind: str
) -> None:
    store = LocalStore(tmp_path_factory.mktemp("store"))
    manifest = store.put(kind, data)  # type: ignore[arg-type]
    assert store.get(manifest.sha256) == data


def test_a_tampered_object_is_never_returned(tmp_path: Path) -> None:
    store = LocalStore(tmp_path)
    manifest = store.put("dataset", b"candles")
    (tmp_path / manifest.sha256[:2] / manifest.sha256).write_bytes(b"candleZ")
    with pytest.raises(IntegrityError):
        store.get(manifest.sha256)


def test_putting_the_same_bytes_again_verifies_instead_of_overwriting(tmp_path: Path) -> None:
    store = LocalStore(tmp_path)
    first = store.put("params", b"p")
    second = store.put("params", b"p")
    assert first.sha256 == second.sha256
    (tmp_path / first.sha256[:2] / first.sha256).write_bytes(b"q")
    with pytest.raises(IntegrityError):
        store.put("params", b"p")


def test_missing_objects_and_bad_addresses_raise(tmp_path: Path) -> None:
    store = LocalStore(tmp_path)
    with pytest.raises(StoreError, match="no object"):
        store.get("c" * 64)
    with pytest.raises(StoreError, match="no manifest"):
        store.manifest("c" * 64)
    for bad in ("", "C" * 64, "c" * 63, "../" + "c" * 61):
        with pytest.raises(StoreError, match="not a SHA-256"):
            store.get(bad)


def test_a_manifest_for_another_address_is_refused(tmp_path: Path) -> None:
    store = LocalStore(tmp_path)
    a, b = store.put("log", b"a"), store.put("log", b"b")
    path_a = tmp_path / a.sha256[:2] / f"{a.sha256}.manifest.json"
    path_a.write_bytes(b.to_json())
    with pytest.raises(IntegrityError, match="another address"):
        store.manifest(a.sha256)


def test_a_failed_write_leaves_no_partial_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = LocalStore(tmp_path)

    def boom(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="disk full"):
        store.put("report", b"r")
    leftovers = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert leftovers == []


# Manifest -----------------------------------------------------------------------------------------


def test_manifest_json_round_trip_and_validation() -> None:
    manifest = Manifest.new(b"x", "model", inputs_hash=INPUTS, code_commit=COMMIT)
    assert Manifest.from_json(manifest.to_json()) == manifest
    for raw in (b"[]", json.dumps({"sha256": "x"}).encode()):
        with pytest.raises(IntegrityError):
            Manifest.from_json(raw)


def test_manifest_times_are_utc() -> None:
    eat = timezone(timedelta(hours=3))
    stamped = Manifest.new(b"x", "log", now=datetime(2026, 12, 9, 3, 0, tzinfo=eat))
    assert stamped.created_at == "2026-12-09T00:00:00+00:00"
    with pytest.raises(ValueError, match="UTC"):
        Manifest("a" * 64, "log", 1, "2026-12-09T03:00:00+03:00")


@pytest.mark.parametrize(
    "fields",
    [
        {"sha256": "x"},
        {"kind": "secret"},
        {"size": -1},
        {"inputs_hash": "short"},
        {"code_commit": "main"},
    ],
)
def test_manifest_refuses_bad_fields(fields: dict[str, object]) -> None:
    base: dict[str, object] = {
        "sha256": "a" * 64,
        "kind": "log",
        "size": 1,
        "created_at": datetime(2026, 12, 9, tzinfo=UTC).isoformat(),
    }
    with pytest.raises(ValueError):
        Manifest(**{**base, **fields})  # type: ignore[arg-type]
