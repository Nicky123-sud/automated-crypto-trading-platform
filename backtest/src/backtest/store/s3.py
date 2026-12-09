"""The S3 backend: a private bucket (S3-10, A42). Code only: the bucket is not created here.

Creating the bucket (``terraform apply``) and its cost need the owner's separate approval (A37
exclusion). Credentials come from the standard AWS chain on the owner's machine (a named profile);
never from the repository, never from GitHub Actions, and CI never reaches AWS (tests use
``botocore.stub.Stubber``).

Object key ``<prefix>/<sha256>``, manifest ``<prefix>/<sha256>.manifest.json``. Every put asks S3
to verify the SHA-256 (``ChecksumSHA256``) and requests server-side encryption; every get is hashed
again here. Access denied, a missing object or an unreachable S3 raise :class:`StoreError`; there
is never a silent fallback to another backend.
"""

from __future__ import annotations

import base64
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from backtest.store.manifest import IntegrityError, Kind, Manifest, StoreError, sha256_hex

__all__ = ["S3Store"]


def _checksum(data: bytes) -> str:
    return base64.b64encode(bytes.fromhex(sha256_hex(data))).decode("ascii")


class S3Store:
    backend = "s3"

    def __init__(self, client: Any, bucket: str, prefix: str = "") -> None:
        if not bucket:
            raise StoreError("the S3 store needs a bucket")
        self.client = client
        self.bucket = bucket
        self.prefix = prefix.strip("/")

    def object_key(self, sha: str) -> str:
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise StoreError("not a SHA-256 address")
        return f"{self.prefix}/{sha}" if self.prefix else sha

    def _put(self, key: str, data: bytes) -> None:
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ChecksumSHA256=_checksum(data),
                ServerSideEncryption="AES256",
            )
        except (ClientError, BotoCoreError) as exc:
            raise StoreError(f"S3 put failed ({type(exc).__name__})") from None

    def _get(self, key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            return bytes(response["Body"].read())
        except (ClientError, BotoCoreError) as exc:
            raise StoreError(f"S3 get failed ({type(exc).__name__})") from None

    def put(
        self,
        kind: Kind,
        data: bytes,
        *,
        inputs_hash: str | None = None,
        code_commit: str | None = None,
    ) -> Manifest:
        manifest = Manifest.new(data, kind, inputs_hash=inputs_hash, code_commit=code_commit)
        key = self.object_key(manifest.sha256)
        self._put(key, data)
        self._put(f"{key}.manifest.json", manifest.to_json())
        return manifest

    def get(self, sha: str) -> bytes:
        data = self._get(self.object_key(sha))
        if sha256_hex(data) != sha:
            raise IntegrityError("stored bytes do not match their address")
        return data

    def manifest(self, sha: str) -> Manifest:
        found = Manifest.from_json(self._get(f"{self.object_key(sha)}.manifest.json"))
        if found.sha256 != sha:
            raise IntegrityError("manifest belongs to another address")
        return found
