"""Private object-storage adapters for local and Supabase environments.

The adapter deliberately exposes object operations only to server-side services.
Callers receive bytes or a safe application error; object keys and local paths
are never included in errors or responses.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

from fastapi import Depends

from ..config.settings import Settings, get_settings
from ..core.errors import StorageConfigurationError, StorageWriteError


class StorageAdapter(Protocol):
    """Minimal private-object operations needed by ingestion services."""

    def put(self, key: str, content: bytes, content_type: str) -> None:
        """Write one immutable object."""

    def get(self, key: str) -> bytes:
        """Read one private object without exposing its storage location."""

    def delete(self, key: str) -> None:
        """Delete one object during failed metadata persistence cleanup."""


def _safe_key(key: str) -> str:
    if (
        not isinstance(key, str)
        or not key
        or "\\" in key
        or any(ord(character) < 0x20 or ord(character) == 0x7F for character in key)
    ):
        raise StorageWriteError()
    parts = key.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise StorageWriteError()
    return "/".join(parts)


class LocalStorageAdapter:
    """Private local object store for development and deterministic tests."""

    def __init__(self, root: str) -> None:
        try:
            self.root = Path(root).expanduser().resolve()
            self.root.mkdir(parents=True, exist_ok=True)
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            raise StorageWriteError() from exc

    def _path_for(self, key: str) -> Path:
        safe_key = _safe_key(key)
        try:
            path = (self.root / safe_key).resolve()
        except (OSError, RuntimeError, ValueError) as exc:
            raise StorageWriteError() from exc
        if self.root not in path.parents:
            raise StorageWriteError()
        return path

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        target = self._path_for(key)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageWriteError() from exc
        temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
        try:
            temporary.write_bytes(content)
            temporary.replace(target)
        except OSError as exc:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise StorageWriteError() from exc

    def get(self, key: str) -> bytes:
        try:
            return self._path_for(key).read_bytes()
        except OSError as exc:
            raise StorageWriteError() from exc

    def delete(self, key: str) -> None:
        try:
            self._path_for(key).unlink(missing_ok=True)
        except OSError as exc:
            raise StorageWriteError() from exc


class SupabaseStorageAdapter:
    """Server-only Supabase Storage REST adapter for a private bucket."""

    def __init__(self, settings: Settings, bucket: str | None = None) -> None:
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise StorageConfigurationError()
        self.base_url = settings.supabase_url.rstrip("/")
        self.bucket = bucket or settings.storage_bucket_raw
        self.service_role_key = settings.supabase_service_role_key

    def _request(
        self, method: str, key: str, content: bytes | None, content_type: str
    ) -> bytes | None:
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
            with urlopen(request, timeout=30) as response:
                return response.read() if method == "GET" else None
        except (HTTPError, URLError, OSError) as exc:
            raise StorageWriteError() from exc

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self._request("POST", key, content, content_type)

    def get(self, key: str) -> bytes:
        content = self._request("GET", key, None, "application/octet-stream")
        if content is None:
            raise StorageWriteError()
        return content

    def delete(self, key: str) -> None:
        self._request("DELETE", key, None, "application/json")


def get_storage(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    """Build the configured adapter without logging credentials or paths."""

    return get_storage_for_bucket(settings, settings.storage_bucket_raw)


def get_storage_for_bucket(settings: Settings, bucket: str) -> StorageAdapter:
    """Build a private adapter for one configured bucket."""

    backend = settings.storage_backend.strip().lower()
    if backend == "local":
        return LocalStorageAdapter(settings.storage_root)
    if backend == "supabase":
        return SupabaseStorageAdapter(settings, bucket=bucket)
    raise StorageConfigurationError()


def get_cleaned_storage(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    """Build the private adapter used for derived Parquet artifacts."""

    return get_storage_for_bucket(settings, settings.storage_bucket_cleaned)
