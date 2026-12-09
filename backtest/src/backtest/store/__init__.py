"""The research store (S3-10, #56; A42, A32): one API, two backends, a PostgreSQL catalog.

``put(kind, data) -> Manifest`` (the manifest carries the SHA-256 address) and ``get(sha256) ->
bytes`` (hash verified on every read). Results, tuned parameters and later models live here,
never in the public repository (A32).

``RESEARCH_STORE`` chooses the backend, with no default (unset means refuse):

- ``file:///abs/path``: a local directory, which must be outside the repository;
- ``s3://bucket/prefix``: a private S3 bucket (code only until the owner approves creating it).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import unquote, urlsplit

from backtest.store.local import LocalStore
from backtest.store.manifest import KINDS, IntegrityError, Kind, Manifest, StoreError, sha256_hex
from backtest.store.s3 import S3Store

__all__ = [
    "KINDS",
    "IntegrityError",
    "Kind",
    "LocalStore",
    "Manifest",
    "S3Store",
    "Store",
    "StoreError",
    "open_store",
    "sha256_hex",
]

ENV: str = "RESEARCH_STORE"
REPO_ROOT: Path = Path(__file__).resolve().parents[4]


class Store(Protocol):
    backend: str

    def object_key(self, sha: str) -> str: ...

    def put(
        self,
        kind: Kind,
        data: bytes,
        *,
        inputs_hash: str | None = None,
        code_commit: str | None = None,
    ) -> Manifest: ...

    def get(self, sha: str) -> bytes: ...

    def manifest(self, sha: str) -> Manifest: ...


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def open_store(
    environ: Mapping[str, str],
    *,
    repo_root: Path = REPO_ROOT,
    s3_client: Any = None,
) -> Store:
    """The store ``RESEARCH_STORE`` names. Refuses unset, unknown or in-repository locations."""
    url = environ.get(ENV, "").strip()
    if not url:
        raise StoreError(f"{ENV} is not set (file:///abs/path or s3://bucket/prefix)")
    parts = urlsplit(url)
    if parts.scheme == "file":
        if parts.netloc not in {"", "localhost"}:
            raise StoreError(f"{ENV}: a file URL must name a local absolute path")
        raw = unquote(parts.path)
        if len(raw) > 2 and raw[0] == "/" and raw[2] == ":":  # file:///C:/... on Windows
            raw = raw[1:]
        path = Path(raw)
        if not path.is_absolute():
            raise StoreError(f"{ENV}: the path must be absolute")
        resolved = path.resolve()
        if _inside(resolved, repo_root.resolve()):
            raise StoreError(f"{ENV}: the store must be outside the repository (public, A32)")
        return LocalStore(resolved)
    if parts.scheme == "s3":
        if not parts.netloc:
            raise StoreError(f"{ENV}: an s3 URL must name a bucket")
        if s3_client is None:
            import boto3  # noqa: PLC0415 - only when the S3 backend is chosen

            s3_client = boto3.client("s3")
        return S3Store(s3_client, parts.netloc, parts.path)
    raise StoreError(f"{ENV}: use file:///abs/path or s3://bucket/prefix")
