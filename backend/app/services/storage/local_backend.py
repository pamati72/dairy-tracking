"""Local-disk storage backend.

Used in dev and tests. Files are written under DOCUMENT_STORAGE_LOCAL_DIR
(default `/tmp/dairy-farm-documents`). The key is the relative path under
that directory.
"""
from __future__ import annotations

import os

from app.core.config import settings
from app.services.storage import StorageBackend


class LocalStorageBackend(StorageBackend):
    name = "local"

    def __init__(self) -> None:
        self.root = settings.DOCUMENT_STORAGE_LOCAL_DIR
        os.makedirs(self.root, exist_ok=True)

    def _path(self, key: str) -> str:
        # Disallow path-traversal by resolving and checking the prefix
        full = os.path.realpath(os.path.join(self.root, key))
        root = os.path.realpath(self.root)
        if not full.startswith(root + os.sep) and full != root:
            raise ValueError(f"Refusing to access key outside storage root: {key!r}")
        return full

    def put(self, key: str, content: bytes, content_type: str) -> str:
        path = self._path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)
        return key

    def get(self, key: str) -> bytes:
        with open(self._path(key), "rb") as f:
            return f.read()

    def exists(self, key: str) -> bool:
        return os.path.exists(self._path(key))

    def presigned_url(self, key: str, expires_in: int = 3600) -> str | None:
        # Local backend can't produce a URL; caller will stream from the API.
        return None
