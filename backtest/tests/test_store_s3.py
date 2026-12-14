"""S3-10: the S3 backend against botocore's Stubber. CI never reaches AWS (no credentials, no
network)."""

from __future__ import annotations

import base64
import hashlib
import io
from typing import Any

import botocore.session
import pytest
from backtest.store import IntegrityError, Manifest, S3Store, StoreError
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber

BUCKET = "research-bucket"


@pytest.fixture
def client() -> Any:
    session = botocore.session.get_session()
    return session.create_client(
        "s3",
        region_name="eu-west-1",
        aws_access_key_id="testing-not-a-key",
        aws_secret_access_key="testing-not-a-secret",  # noqa: S106 - a fake for the stubbed client
    )


def body(data: bytes) -> StreamingBody:
    return StreamingBody(io.BytesIO(data), len(data))


def checksum(data: bytes) -> str:
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def expect_put(stub: Stubber, key: str, data: bytes | None) -> None:
    stub.add_response(
        "put_object",
        {},
        {
            "Bucket": BUCKET,
            "Key": key,
            "Body": data if data is not None else ANY,
            "ChecksumSHA256": checksum(data) if data is not None else ANY,
            "ServerSideEncryption": "AES256",
        },
    )


def test_put_then_get_round_trip(client: Any) -> None:
    store = S3Store(client, BUCKET, "runs/")
    data = b"report body"
    sha = hashlib.sha256(data).hexdigest()
    with Stubber(client) as stub:
        expect_put(stub, f"runs/{sha}", data)
        expect_put(stub, f"runs/{sha}.manifest.json", None)
        manifest = store.put("report", data)
        stub.add_response(
            "get_object", {"Body": body(data)}, {"Bucket": BUCKET, "Key": f"runs/{sha}"}
        )
        assert store.get(sha) == data
        stub.add_response(
            "get_object",
            {"Body": body(manifest.to_json())},
            {"Bucket": BUCKET, "Key": f"runs/{sha}.manifest.json"},
        )
        assert store.manifest(sha) == manifest
        stub.assert_no_pending_responses()
    assert manifest.sha256 == sha


def test_a_hash_mismatch_on_read_is_never_returned(client: Any) -> None:
    store = S3Store(client, BUCKET)
    sha = hashlib.sha256(b"original").hexdigest()
    with Stubber(client) as stub:
        stub.add_response("get_object", {"Body": body(b"tampered")}, {"Bucket": BUCKET, "Key": sha})
        with pytest.raises(IntegrityError):
            store.get(sha)


def test_a_manifest_for_another_address_is_refused(client: Any) -> None:
    store = S3Store(client, BUCKET)
    sha, other = "a" * 64, "b" * 64
    wrong = Manifest(other, "log", 1, "2026-12-09T00:00:00+00:00")
    with Stubber(client) as stub:
        stub.add_response(
            "get_object",
            {"Body": body(wrong.to_json())},
            {"Bucket": BUCKET, "Key": f"{sha}.manifest.json"},
        )
        with pytest.raises(IntegrityError, match="another address"):
            store.manifest(sha)


@pytest.mark.parametrize("code", ["AccessDenied", "NoSuchBucket", "InternalError"])
def test_put_errors_fail_without_fallback(client: Any, code: str) -> None:
    store = S3Store(client, BUCKET)
    with Stubber(client) as stub:
        stub.add_client_error("put_object", service_error_code=code, http_status_code=403)
        with pytest.raises(StoreError, match="S3 put failed"):
            store.put("dataset", b"d")


@pytest.mark.parametrize("code", ["AccessDenied", "NoSuchKey"])
def test_get_errors_fail_without_fallback(client: Any, code: str) -> None:
    store = S3Store(client, BUCKET)
    with Stubber(client) as stub:
        stub.add_client_error("get_object", service_error_code=code, http_status_code=404)
        with pytest.raises(StoreError, match="S3 get failed"):
            store.get("c" * 64)


def test_bad_configuration_is_refused(client: Any) -> None:
    with pytest.raises(StoreError, match="bucket"):
        S3Store(client, "")
    with pytest.raises(StoreError, match="SHA-256"):
        S3Store(client, BUCKET).get("not-a-hash")
    assert S3Store(client, BUCKET).object_key("d" * 64) == "d" * 64
