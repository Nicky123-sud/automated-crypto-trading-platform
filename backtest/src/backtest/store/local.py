"""The local backend: a directory outside the repository (S3-10; tests, and until the bucket
exists).

Content-addressed: ``<root>/<sha[:2]>/<sha>`` holds the bytes and ``<sha>.manifest.json`` beside it
the manifest. Writes go to a temporary file first and are renamed into place, so a crash never
leaves a half-written object under its address. Every read is hashed; a mismatch raises
:class:`IntegrityError` and the bytes are never returned. The owner backs the directory up.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from backtest.store.manifest import IntegrityError, Kind, Manifest, StoreError, sha256_hex

__all__ = ["LocalStore"]


class LocalStore:
    backend = "file"

    def __init__(self, root: Path) -> None:
        if not root.is_absolute():
            raise StoreError("the local store needs an absolute path")
        self.root = root

    def _path(self, sha: str) -> Path:
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise StoreError("not a SHA-256 address")
        return self.root / sha[:2] / sha

    def object_key(self, sha: str) -> str:
        return f"{sha[:2]}/{sha}"

    def _write(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def put(
        self,
        kind: Kind,
        data: bytes,
        *,
        inputs_hash: str | None = None,
        code_commit: str | None = None,
    ) -> Manifest:
        manifest = Manifest.new(data, kind, inputs_hash=inputs_hash, code_commit=code_commit)
        path = self._path(manifest.sha256)
        if path.exists():
            self.get(manifest.sha256)  # already stored: verify it rather than overwrite it
        else:
            self._write(path, data)
        manifest_path = path.with_name(f"{manifest.sha256}.manifest.json")
        if not manifest_path.exists():
            self._write(manifest_path, manifest.to_json())
        return manifest

    def get(self, sha: str) -> bytes:
        path = self._path(sha)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            raise StoreError("no object at this address") from None
        if sha256_hex(data) != sha:
            raise IntegrityError("stored bytes do not match their address")
        return data

    def manifest(self, sha: str) -> Manifest:
        path = self._path(sha).with_name(f"{sha}.manifest.json")
        try:
            found = Manifest.from_json(path.read_bytes())
        except FileNotFoundError:
            raise StoreError("no manifest at this address") from None
        if found.sha256 != sha:
            raise IntegrityError("manifest belongs to another address")
        return found
