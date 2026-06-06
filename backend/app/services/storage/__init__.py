"""Storage abstraction for document files.

Per the agreed spec, production uses a single S3 bucket; dev/test uses
local-disk storage so the stack runs without AWS creds. The interface is
tiny on purpose — we only need put/get/exists for the AP workflow.
"""
from __future__ import annotations

import abc


class StorageBackend(abc.ABC):
    """Object-store interface. Implementations: S3, LocalDisk."""

    name: str

    @abc.abstractmethod
    def put(self, key: str, content: bytes, content_type: str) -> str:
        """Store bytes under `key`. Returns the canonical key (may differ from
        input if the backend adds a prefix or hashes)."""

    @abc.abstractmethod
    def get(self, key: str) -> bytes: ...

    @abc.abstractmethod
    def exists(self, key: str) -> bool: ...

    @abc.abstractmethod
    def presigned_url(self, key: str, expires_in: int = 3600) -> str | None:
        """A short-lived URL for direct download. Returns None if the backend
        can't produce one (the API will stream the file instead)."""


_backend: StorageBackend | None = None


def get_storage() -> StorageBackend:
    """Return the configured storage backend (singleton)."""
    global _backend
    if _backend is not None:
        return _backend

    from app.core.config import settings
    if settings.DOCUMENT_STORAGE_BACKEND == "s3":
        from app.services.storage.s3_backend import S3StorageBackend
        _backend = S3StorageBackend()
    else:
        from app.services.storage.local_backend import LocalStorageBackend
        _backend = LocalStorageBackend()
    return _backend


def reset_storage_for_tests() -> None:
    """Test hook — force re-init after changing settings."""
    global _backend
    _backend = None
