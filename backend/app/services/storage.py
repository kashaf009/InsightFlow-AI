"""Private raw-object storage adapters for local and Supabase environments."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

from fastapi import Depends

from ..config.settings import Settings, get_settings
from ..core.errors import StorageConfigurationError, StorageWriteError


class StorageAdapter(Protocol):
    """Minimal object operations needed by raw upload persistence."""

    def put(self, key: str, content: bytes, content_type: str) -> None:
        """Write one immutable object."""

    def delete(self, key: str) -> None:
        """Delete one object during failed metadata persistence cleanup."""


def _safe_key(key: str) -> str:
    path = PurePosixPath(key)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise StorageWriteError()
    return path.as_posix()


class LocalStorageAdapter:
    """Private local object store for development and deterministic tests."""

    def __init__(self, root: str) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path_for(self, key: str) -> Path:
        safe_key = _safe_key(key)
        path = (self.root / safe_key).resolve()
        if self.root not in path.parents:
            raise StorageWriteError()
        return path

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        target = self._path_for(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
        try:
            temporary.write_bytes(content)
            temporary.replace(target)
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            raise StorageWriteError() from exc

    def delete(self, key: str) -> None:
        try:
            self._path_for(key).unlink(missing_ok=True)
        except OSError as exc:
            raise StorageWriteError() from exc


class SupabaseStorageAdapter:
    """Server-only Supabase Storage REST adapter for a private bucket."""

    def __init__(self, settings: Settings) -> None:
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise StorageConfigurationError()
        self.base_url = settings.supabase_url.rstrip("/")
        self.bucket = settings.storage_bucket_raw
        self.service_role_key = settings.supabase_service_role_key

    def _request(self, method: str, key: str, content: bytes | None, content_type: str) -> None:
        safe_key = _safe_key(key)
        url = (
            f"{self.base_url}/storage/v1/object/{quote(self.bucket, safe='')}/"
            f"{quote(safe_key, safe='/')}"
        )
        request = Request(
            url,
            data=content,
            method=method,
            headers={
                "Authorization": f"Bearer {self.service_role_key}",
                "apikey": self.service_role_key,
                "Content-Type": content_type,
                "x-upsert": "false",
            },
        )
        try:
            with urlopen(request, timeout=30):
                return
        except (HTTPError, URLError, OSError) as exc:
            raise StorageWriteError() from exc

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self._request("POST", key, content, content_type)

    def delete(self, key: str) -> None:
        self._request("DELETE", key, None, "application/json")


def get_storage(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    """Build the configured adapter without logging credentials or paths."""

    backend = settings.storage_backend.strip().lower()
    if backend == "local":
        return LocalStorageAdapter(settings.storage_root)
    if backend == "supabase":
        return SupabaseStorageAdapter(settings)
    raise StorageConfigurationError()
