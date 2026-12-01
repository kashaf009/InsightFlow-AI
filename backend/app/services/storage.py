"""Private object-storage adapters for local and Supabase environments.

The adapter deliberately exposes object operations only to server-side services.
Callers receive bytes or a safe application error; object keys and local paths
are never included in errors or responses.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from fastapi import Depends

from ..config.settings import Settings, get_settings
from ..core.errors import (
    ExportSigningConfigurationError,
    StorageConfigurationError,
    StorageWriteError,
)

_DOWNLOAD_PATH = "/api/v1/exports/{resource_id}/download"


@dataclass(frozen=True)
class SignedUrl:
    """A short-lived download URL that never reveals the private object key."""

    url: str
    expires_at: datetime


class StorageAdapter(Protocol):
    """Minimal private-object operations needed by ingestion and export services."""

    def put(self, key: str, content: bytes, content_type: str) -> None:
        """Write one immutable object."""

    def get(self, key: str) -> bytes:
        """Read one private object without exposing its storage location."""

    def delete(self, key: str) -> None:
        """Delete one object during failed metadata persistence cleanup."""

    def exists(self, key: str) -> bool:
        """Return whether one private object exists."""

    def create_signed_url(
        self,
        key: str,
        expires_in_seconds: int,
        *,
        resource_id: str,
        base_url: str,
    ) -> SignedUrl:
        """Create one short-lived download URL for a private object."""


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


def _local_signature(secret: str, key: str, resource_id: str, expires: int) -> str:
    message = f"{resource_id}:{expires}:{key}".encode()
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_local_signed_url(
    secret: str | None,
    *,
    key: str,
    resource_id: str,
    expires: int,
    signature: str,
) -> bool:
    """Compare a local capability signature in constant time."""

    if not secret or not signature:
        return False
    expected = _local_signature(secret, key, resource_id, expires)
    return hmac.compare_digest(expected, signature)


def _local_signed_url(
    secret: str | None,
    *,
    key: str,
    resource_id: str,
    expires_in_seconds: int,
    base_url: str,
) -> SignedUrl:
    if not secret:
        raise ExportSigningConfigurationError()
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise ExportSigningConfigurationError()
    expires = int(time.time()) + int(expires_in_seconds)
    signature = _local_signature(secret, key, resource_id, expires)
    query = urlencode({"expires": expires, "signature": signature})
    url = f"{base}{_DOWNLOAD_PATH.format(resource_id=quote(resource_id, safe=''))}?{query}"
    return SignedUrl(url=url, expires_at=datetime.fromtimestamp(expires, tz=UTC))


class LocalStorageAdapter:
    """Private local object store for development and deterministic tests."""

    def __init__(self, root: str, *, signing_secret: str | None = None) -> None:
        try:
            self.root = Path(root).expanduser().resolve()
            self.root.mkdir(parents=True, exist_ok=True)
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            raise StorageWriteError() from exc
        self.signing_secret = signing_secret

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

    def exists(self, key: str) -> bool:
        try:
            return self._path_for(key).is_file()
        except StorageWriteError:
            return False

    def get_local_path(self, key: str) -> Path:
        """Return a validated local path for safe internal file serving."""

        return self._path_for(key)

    def create_signed_url(
        self,
        key: str,
        expires_in_seconds: int,
        *,
        resource_id: str,
        base_url: str,
    ) -> SignedUrl:
        return _local_signed_url(
            self.signing_secret,
            key=_safe_key(key),
            resource_id=resource_id,
            expires_in_seconds=expires_in_seconds,
            base_url=base_url,
        )


class SupabaseStorageAdapter:
    """Server-only Supabase Storage REST adapter for a private bucket."""

    def __init__(self, settings: Settings, bucket: str | None = None) -> None:
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise StorageConfigurationError()
        self.base_url = settings.supabase_url.rstrip("/")
        self.bucket = bucket or settings.storage_bucket_raw
        self.service_role_key = settings.supabase_service_role_key

    def _headers(self, content_type: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
            "Content-Type": content_type,
            "x-upsert": "false",
        }

    def _object_url(self, key: str) -> str:
        safe_key = _safe_key(key)
        return (
            f"{self.base_url}/storage/v1/object/{quote(self.bucket, safe='')}/"
            f"{quote(safe_key, safe='/')}"
        )

    def _request(
        self, method: str, key: str, content: bytes | None, content_type: str
    ) -> bytes | None:
        request = Request(
            self._object_url(key),
            data=content,
            method=method,
            headers=self._headers(content_type),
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

    def exists(self, key: str) -> bool:
        try:
            self._request("HEAD", key, None, "application/json")
            return True
        except StorageWriteError:
            return False

    def create_signed_url(
        self,
        key: str,
        expires_in_seconds: int,
        *,
        resource_id: str,
        base_url: str,
    ) -> SignedUrl:
        del resource_id, base_url
        safe_key = _safe_key(key)
        sign_url = (
            f"{self.base_url}/storage/v1/object/sign/{quote(self.bucket, safe='')}/"
            f"{quote(safe_key, safe='/')}"
        )
        body = json.dumps({"expiresIn": int(expires_in_seconds)}).encode("utf-8")
        request = Request(
            sign_url,
            data=body,
            method="POST",
            headers=self._headers("application/json"),
        )
        try:
            with urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, OSError, ValueError) as exc:
            raise StorageWriteError() from exc

        signed = payload.get("signedURL") if isinstance(payload, dict) else None
        if not isinstance(signed, str) or not signed:
            raise StorageWriteError()
        if signed.startswith(("http://", "https://")):
            full_url = signed
        else:
            normalized = signed if signed.startswith("/") else f"/{signed}"
            if normalized.startswith("/storage/v1/"):
                full_url = f"{self.base_url}{normalized}"
            else:
                full_url = f"{self.base_url}/storage/v1{normalized}"
        return SignedUrl(
            url=full_url,
            expires_at=datetime.fromtimestamp(int(time.time()) + int(expires_in_seconds), tz=UTC),
        )


def signed_download_url(
    settings: Settings,
    storage: StorageAdapter,
    *,
    key: str,
    resource_id: str,
    base_url: str,
) -> SignedUrl:
    """Create a fresh short-lived URL using the configured storage backend."""

    if settings.storage_backend.strip().lower() == "local":
        return _local_signed_url(
            settings.export_signing_secret,
            key=key,
            resource_id=resource_id,
            expires_in_seconds=settings.signed_url_ttl_seconds,
            base_url=base_url,
        )
    creator = getattr(storage, "create_signed_url", None)
    if creator is None:
        raise ExportSigningConfigurationError()
    return creator(
        key,
        settings.signed_url_ttl_seconds,
        resource_id=resource_id,
        base_url=base_url,
    )


def get_storage(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    """Build the configured adapter without logging credentials or paths."""

    return get_storage_for_bucket(settings, settings.storage_bucket_raw)


def get_storage_for_bucket(settings: Settings, bucket: str) -> StorageAdapter:
    """Build a private adapter for one configured bucket."""

    backend = settings.storage_backend.strip().lower()
    if backend == "local":
        return LocalStorageAdapter(
            settings.storage_root,
            signing_secret=settings.export_signing_secret,
        )
    if backend == "supabase":
        return SupabaseStorageAdapter(settings, bucket=bucket)
    raise StorageConfigurationError()


def get_cleaned_storage(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    """Build the private adapter used for derived Parquet artifacts."""

    return get_storage_for_bucket(settings, settings.storage_bucket_cleaned)


def get_exports_storage(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    """Build the private adapter used for generated export objects."""

    return get_storage_for_bucket(settings, settings.storage_bucket_exports)
