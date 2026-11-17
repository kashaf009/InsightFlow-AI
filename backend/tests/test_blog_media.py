"""Tests for blog media storage keys and HMAC capability tokens."""

from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
from app.blog.media import (
    MEDIA_ROUTE,
    MediaConfigurationError,
    content_type_for,
    delete_media,
    image_id_from_uri,
    image_storage_key,
    list_image_keys,
    media_uri,
    put_media,
    read_media,
    sign_media_token,
    signed_media_url,
    verify_media_token,
)
from app.config.settings import Settings
from app.services.storage import LocalStorageAdapter, StorageWriteError

OWNER = UUID("11111111-1111-4111-8111-111111111111")
OTHER_OWNER = UUID("22222222-2222-4222-8222-222222222222")
BLOG = UUID("b0000000-0000-4000-8000-000000000001")
IMAGE = UUID("1a000000-0000-4000-8000-000000000001")


class FakeStorage:
    """In-memory storage adapter with injectable failures."""

    def __init__(
        self,
        *,
        fail_get: set[str] | None = None,
        fail_delete: set[str] | None = None,
    ) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}
        self.fail_get = fail_get or set()
        self.fail_delete = fail_delete or set()

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.objects[key] = content
        self.content_types[key] = content_type

    def get(self, key: str) -> bytes:
        if key in self.fail_get or key not in self.objects:
            raise StorageWriteError()
        return self.objects[key]

    def delete(self, key: str) -> None:
        if key in self.fail_delete:
            raise StorageWriteError()
        self.objects.pop(key, None)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def create_signed_url(self, *args: Any, **kwargs: Any) -> Any:
        raise NotImplementedError


def _settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "blog_media_signing_secret": "test-media-secret",
        "public_api_base_url": "https://api.example/",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_sign_and_verify_a_valid_token() -> None:
    settings = _settings()

    token, expires = sign_media_token(settings, image_id=IMAGE, owner_id=OWNER, ttl_seconds=60)

    parts = token.split(".")
    assert len(parts) == 3
    assert parts[0] == str(OWNER)
    assert parts[1] == str(int(expires.timestamp()))
    active_now = int(expires.timestamp()) - 1
    assert verify_media_token(settings, image_id=IMAGE, owner_id=OWNER, token=token, now=active_now)


def test_expired_token_is_rejected() -> None:
    settings = _settings()
    token, expires = sign_media_token(settings, image_id=IMAGE, owner_id=OWNER)

    assert not verify_media_token(
        settings, image_id=IMAGE, owner_id=OWNER, token=token, now=int(expires.timestamp())
    )


def test_token_for_another_owner_or_image_is_rejected() -> None:
    settings = _settings()
    token, expires = sign_media_token(settings, image_id=IMAGE, owner_id=OWNER)
    active_now = int(expires.timestamp()) - 1

    assert not verify_media_token(
        settings, image_id=IMAGE, owner_id=OTHER_OWNER, token=token, now=active_now
    )
    assert not verify_media_token(
        settings, image_id=BLOG, owner_id=OWNER, token=token, now=active_now
    )


def test_tampered_or_malformed_tokens_are_rejected() -> None:
    settings = _settings()
    token, expires = sign_media_token(settings, image_id=IMAGE, owner_id=OWNER)
    owner, expiry, signature = token.split(".")
    active_now = int(expires.timestamp()) - 1

    tampered = f"{owner}.{expiry}.{'0' * len(signature)}"
    assert not verify_media_token(
        settings, image_id=IMAGE, owner_id=OWNER, token=tampered, now=active_now
    )
    for malformed in ("", "two.parts", "a.b.c.d", f"{owner}.tomorrow.{signature}"):
        assert not verify_media_token(
            settings, image_id=IMAGE, owner_id=OWNER, token=malformed, now=active_now
        )


def test_missing_signing_secret_is_a_configuration_error() -> None:
    settings = _settings(blog_media_signing_secret=None, export_signing_secret=None)

    with pytest.raises(MediaConfigurationError):
        sign_media_token(settings, image_id=IMAGE, owner_id=OWNER)

    assert verify_media_token(settings, image_id=IMAGE, owner_id=OWNER, token="a.b.c") is False
    assert signed_media_url(settings, image_id=IMAGE, owner_id=OWNER) is None


def test_export_signing_secret_is_used_as_a_fallback() -> None:
    settings = _settings(blog_media_signing_secret=None, export_signing_secret="fallback-secret")

    token, expires = sign_media_token(settings, image_id=IMAGE, owner_id=OWNER)

    assert verify_media_token(
        settings,
        image_id=IMAGE,
        owner_id=OWNER,
        token=token,
        now=int(expires.timestamp()) - 1,
    )


def test_signed_media_url_uses_the_public_base_and_a_verifiable_token() -> None:
    settings = _settings()

    url = signed_media_url(settings, image_id=IMAGE, owner_id=OWNER, ttl_seconds=120)

    assert url is not None
    assert url.startswith(f"https://api.example{MEDIA_ROUTE.format(image_id=IMAGE)}?")
    parsed = urlparse(url)
    token = parse_qs(parsed.query)["token"][0]
    assert verify_media_token(settings, image_id=IMAGE, owner_id=OWNER, token=token)


def test_signed_media_url_is_relative_without_a_public_base() -> None:
    settings = _settings(public_api_base_url=None)

    url = signed_media_url(settings, image_id=IMAGE, owner_id=OWNER)

    assert url is not None
    assert url.startswith(f"{MEDIA_ROUTE.format(image_id=IMAGE)}?token=")
    assert not url.startswith("http")


def test_token_ttl_has_a_short_floor() -> None:
    settings = _settings()
    before = int(time.time())

    _, expires = sign_media_token(settings, image_id=IMAGE, owner_id=OWNER, ttl_seconds=1)

    assert int(expires.timestamp()) >= before + 29


def test_image_storage_key_builds_a_private_deterministic_path() -> None:
    key = image_storage_key(owner_id=OWNER, blog_id=BLOG, image_id=IMAGE)

    assert key == f"blog/{OWNER}/{BLOG}/{IMAGE}.png"
    assert (
        image_storage_key(owner_id=OWNER, blog_id=BLOG, image_id=IMAGE, extension=".JPEG")
        == f"blog/{OWNER}/{BLOG}/{IMAGE}.jpeg"
    )
    assert (
        image_storage_key(owner_id=OWNER, blog_id=BLOG, image_id=IMAGE, extension="exe")
        == f"blog/{OWNER}/{BLOG}/{IMAGE}.png"
    )


def test_put_read_and_delete_media_use_the_storage_contract() -> None:
    storage = FakeStorage()
    key = image_storage_key(owner_id=OWNER, blog_id=BLOG, image_id=IMAGE)
    content = b"\x89PNG\r\n\x1a\nfake-image"

    assert put_media(storage, key=key, content=content, extension="jpg") == key
    assert storage.content_types[key] == "image/jpeg"
    assert read_media(storage, key) == content
    assert delete_media(storage, [key]) == 1
    assert read_media(storage, key) is None


def test_read_media_returns_none_for_a_missing_or_failing_object() -> None:
    storage = FakeStorage(fail_get={"broken.png"})

    assert read_media(storage, "missing.png") is None
    assert read_media(storage, "broken.png") is None


def test_delete_media_is_best_effort_and_counts_successes() -> None:
    storage = FakeStorage(fail_delete={"b.png"})
    storage.objects.update({"a.png": b"a", "b.png": b"b", "c.png": b"c"})

    assert delete_media(storage, ["a.png", "b.png", "c.png"]) == 2
    assert set(storage.objects) == {"b.png"}


def test_local_storage_round_trip(tmp_path: Path) -> None:
    storage = LocalStorageAdapter(str(tmp_path))
    key = image_storage_key(owner_id=OWNER, blog_id=BLOG, image_id=IMAGE)

    put_media(storage, key=key, content=b"image-bytes")
    assert read_media(storage, key) == b"image-bytes"
    assert delete_media(storage, [key]) == 1
    assert read_media(storage, key) is None


def test_media_uri_round_trip() -> None:
    uri = media_uri(IMAGE)

    assert uri == f"blog-media://{IMAGE}"
    assert image_id_from_uri(uri) == str(IMAGE)
    assert image_id_from_uri("https://example.com/image.png") is None
    assert image_id_from_uri("blog-media://   ") is None


def test_content_types_cover_allowed_extensions() -> None:
    assert content_type_for("a.png") == "image/png"
    assert content_type_for("a.jpg") == "image/jpeg"
    assert content_type_for("a.jpeg") == "image/jpeg"
    assert content_type_for("a.webp") == "image/webp"
    assert content_type_for("a.pdf") == "application/pdf"
    assert content_type_for("a.bin") == "application/octet-stream"
    assert content_type_for("no-extension") == "image/png"


def test_list_image_keys_ignores_unstored_rows() -> None:
    rows = [
        SimpleNamespace(storage_path="blog/a.png"),
        SimpleNamespace(storage_path=None),
        SimpleNamespace(storage_path="blog/b.pdf"),
        SimpleNamespace(storage_path=""),
        object(),
    ]

    assert list_image_keys(rows) == ["blog/a.png", "blog/b.pdf"]
