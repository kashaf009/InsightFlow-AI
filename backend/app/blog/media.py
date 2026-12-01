"""Private media storage and capability URLs for blog images and PDFs."""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

from ..config.settings import Settings
from ..services.storage import StorageAdapter, StorageWriteError

logger = logging.getLogger(__name__)

MEDIA_URI_PREFIX = "blog-media://"
MEDIA_ROUTE = "/api/v1/blog/media/{image_id}"
DEFAULT_TTL_SECONDS = 3600
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "pdf"}
_MIME_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "pdf": "application/pdf",
}


class MediaConfigurationError(RuntimeError):
    """Signed blog media cannot be produced from the current settings."""


def image_storage_key(
    *,
    owner_id: UUID | str,
    blog_id: UUID | str,
    image_id: UUID | str,
    extension: str = "png",
) -> str:
    """Build the private object key for one generated image."""

    suffix = extension.lower().lstrip(".")
    if suffix not in ALLOWED_EXTENSIONS:
        suffix = "png"
    return f"blog/{owner_id}/{blog_id}/{image_id}.{suffix}"


def put_media(
    storage: StorageAdapter,
    *,
    key: str,
    content: bytes,
    extension: str = "png",
) -> str:
    """Store one private media object and return its key."""

    storage.put(
        key, content, _MIME_TYPES.get(extension.lower().lstrip("."), "application/octet-stream")
    )
    return key


def placeholder_key_for(key: str) -> str:
    """Return the sidecar object key used for a tiny blur placeholder."""

    return f"{key}.placeholder.jpg"


def read_media(storage: StorageAdapter, key: str) -> bytes | None:
    """Read one private media object, returning ``None`` when it is missing."""

    try:
        return storage.get(key)
    except StorageWriteError:
        return None


def delete_media(storage: StorageAdapter, keys: list[str]) -> int:
    """Best-effort deletion of a session's media objects."""

    removed = 0
    for key in keys:
        try:
            storage.delete(key)
            removed += 1
        except StorageWriteError:
            logger.debug("blog media delete failed", exc_info=False)
    return removed


def media_uri(image_id: UUID | str) -> str:
    """Return the logical URI embedded in Markdown for one image."""

    return f"{MEDIA_URI_PREFIX}{image_id}"


def image_id_from_uri(uri: str) -> str | None:
    """Extract an image id from a logical media URI."""

    if not uri.startswith(MEDIA_URI_PREFIX):
        return None
    value = uri[len(MEDIA_URI_PREFIX) :].strip()
    return value or None


def sign_media_token(
    settings: Settings,
    *,
    image_id: UUID | str,
    owner_id: UUID | str,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> tuple[str, datetime]:
    """Create an owner-scoped capability token ``owner.exp.signature``.

    Expiry is rounded to a stable window so the same image resolves to the same
    URL within the TTL window, allowing browser HTTP cache to work.
    """

    secret = settings.resolved_blog_media_secret
    if not secret:
        raise MediaConfigurationError(
            "Blog media links are not configured. Set BLOG_MEDIA_SIGNING_SECRET "
            "or EXPORT_SIGNING_SECRET."
        )
    ttl = max(30, int(ttl_seconds))
    now = int(time.time())
    # Stable window: same URL for requests within the same TTL bucket, while
    # still guaranteeing at least `ttl` seconds of validity.
    expires = ((now // ttl) + 1) * ttl
    if expires - now < ttl:
        expires += ttl
    signature = _signature(secret, str(image_id), str(owner_id), expires)
    token = f"{owner_id}.{expires}.{signature}"
    return token, datetime.fromtimestamp(expires, tz=UTC)


def verify_media_token(
    settings: Settings,
    *,
    image_id: UUID | str,
    owner_id: UUID | str,
    token: str,
    now: int | None = None,
) -> bool:
    """Validate a capability token for one image and owner."""

    secret = settings.resolved_blog_media_secret
    if not secret or not token:
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    token_owner, expires_raw, signature = parts
    if token_owner != str(owner_id):
        return False
    try:
        expires = int(expires_raw)
    except ValueError:
        return False
    active_now = int(time.time()) if now is None else now
    if expires <= active_now:
        return False
    expected = _signature(secret, str(image_id), str(owner_id), expires)
    return hmac.compare_digest(expected, signature)


def signed_media_url(
    settings: Settings,
    *,
    image_id: UUID | str,
    owner_id: UUID | str,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> str | None:
    """Build a fresh capability URL for one private image."""

    try:
        token, _ = sign_media_token(
            settings, image_id=image_id, owner_id=owner_id, ttl_seconds=ttl_seconds
        )
    except MediaConfigurationError:
        return None
    path = MEDIA_ROUTE.format(image_id=image_id)
    base = (settings.public_api_base_url or "").strip().rstrip("/")
    query = urlencode({"token": token})
    return f"{base}{path}?{query}" if base else f"{path}?{query}"


def _signature(secret: str, image_id: str, owner_id: str, expires: int) -> str:
    message = f"blog-media:{image_id}:{owner_id}:{expires}".encode()
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def content_type_for(key: str) -> str:
    extension = key.rsplit(".", 1)[-1].lower() if "." in key else "png"
    return _MIME_TYPES.get(extension, "application/octet-stream")


def list_image_keys(images: list[Any]) -> list[str]:
    """Collect stored keys from image rows for session cleanup."""

    keys: list[str] = []
    for image in images:
        key = getattr(image, "storage_path", None)
        if isinstance(key, str) and key:
            keys.append(key)
    return keys


__all__ = (
    "MEDIA_URI_PREFIX",
    "MediaConfigurationError",
    "content_type_for",
    "delete_media",
    "image_id_from_uri",
    "image_storage_key",
    "list_image_keys",
    "media_uri",
    "placeholder_key_for",
    "put_media",
    "read_media",
    "sign_media_token",
    "signed_media_url",
    "verify_media_token",
)
