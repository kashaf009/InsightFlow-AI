"""Image generation adapters for blog covers and inline illustrations."""

from __future__ import annotations

import base64
import binascii
import io
import logging
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx
from PIL import Image

from ...config.settings import Settings
from ..llm import build_image_client, validate_blog_provider_settings
from ..schemas import DEFAULT_IMAGE_SIZE, GeneratedImage, ImageSpec, normalize_image_size

logger = logging.getLogger(__name__)

IMAGE_PROMPT_PREFIX = (
    "Editorial magazine illustration for a professional business article. "
    "Clean composition, generous negative space, soft natural light, restrained "
    "palette, subtle depth. No text, no lettering, no logos, no watermarks, no "
    "identifiable real people, no brand marks."
)
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MIN_IMAGE_DIMENSION = 256
MAX_IMAGE_DIMENSION = 4096
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}
_EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}


@dataclass(frozen=True)
class ImageRender:
    """One generation attempt: validated metadata plus optional bytes."""

    image: GeneratedImage
    content: bytes | None = None

    @property
    def ok(self) -> bool:
        return self.image.status == "ready" and self.content is not None


class ImageProvider(Protocol):
    """The narrow image interface the graph depends on."""

    @property
    def available(self) -> bool:
        """Whether this provider can generate images."""

    def generate(self, spec: ImageSpec, *, size: str | None = None) -> ImageRender:
        """Generate one image for a validated specification."""


class NullImageProvider:
    """Used when image generation is disabled or unconfigured."""

    @property
    def available(self) -> bool:
        return False

    def generate(self, spec: ImageSpec, *, size: str | None = None) -> ImageRender:
        return ImageRender(
            image=GeneratedImage(
                spec_id=spec.id,
                role=spec.role,
                section_id=spec.section_id,
                anchor=spec.anchor,
                alt_text=spec.alt_text,
                caption=spec.caption,
                size=size or spec.size,
                status="failed",
                error="IMAGE_DISABLED",
            ),
            content=None,
        )


class OpenAICompatibleImageProvider:
    """OpenAI SDK images endpoint pointed at Euri."""

    def __init__(
        self,
        client: Any,
        model: str,
        *,
        retries: int = 1,
        timeout_seconds: float = 120,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._client = client
        self.model = model
        self.retries = max(0, retries)
        self.timeout_seconds = timeout_seconds
        self._http = http_client

    @property
    def available(self) -> bool:
        return True

    def generate(self, spec: ImageSpec, *, size: str | None = None) -> ImageRender:
        requested_size = normalize_image_size(size or spec.size)
        prompt = build_image_prompt(spec)
        last_error: Exception | None = None
        used_default_size = False
        for attempt in range(self.retries + 1):
            try:
                content = self._request(prompt, requested_size)
                width, height, image_format = validate_image_bytes(content)
                return ImageRender(
                    image=GeneratedImage(
                        spec_id=spec.id,
                        role=spec.role,
                        section_id=spec.section_id,
                        anchor=spec.anchor,
                        alt_text=spec.alt_text,
                        caption=spec.caption,
                        provider="euri",
                        model=self.model,
                        size=requested_size,
                        width=width,
                        height=height,
                        bytes=len(content),
                        status="ready",
                    ),
                    content=content,
                )
            except Exception as exc:  # provider and validation failures
                last_error = exc
                # A rejected size is the only failure worth retrying with a
                # different value: fall back once to the provider-safe default.
                if _is_invalid_size(exc) and not used_default_size:
                    used_default_size = True
                    if requested_size != DEFAULT_IMAGE_SIZE:
                        requested_size = DEFAULT_IMAGE_SIZE
                        continue
                if attempt < self.retries and _is_transient(exc):
                    continue
                break

        logger.warning(
            "blog image generation failed spec_id=%s code=%s",
            spec.id,
            type(last_error).__name__,
            exc_info=False,
        )
        return ImageRender(
            image=GeneratedImage(
                spec_id=spec.id,
                role=spec.role,
                section_id=spec.section_id,
                anchor=spec.anchor,
                alt_text=spec.alt_text,
                caption=spec.caption,
                provider="euri",
                model=self.model,
                size=requested_size,
                status="failed",
                error=_error_code(last_error),
            ),
            content=None,
        )

    def _request(self, prompt: str, size: str) -> bytes:
        try:
            response = self._client.images.generate(
                model=self.model,
                prompt=prompt,
                size=size,
                n=1,
                response_format="b64_json",
            )
        except Exception as exc:
            if _is_transient(exc) or _is_invalid_size(exc):
                raise
            # Some OpenAI-compatible endpoints reject response_format; retry
            # once without it and accept either a URL or base64 data.
            response = self._client.images.generate(
                model=self.model,
                prompt=prompt,
                size=size,
                n=1,
            )
        data = getattr(response, "data", None)
        if not data:
            raise ValueError("The image endpoint returned no image.")
        first = data[0]
        encoded = getattr(first, "b64_json", None)
        if isinstance(encoded, str) and encoded:
            return _decode_b64(encoded)
        url = getattr(first, "url", None)
        if isinstance(url, str) and url:
            return self._download(url)
        raise ValueError("The image endpoint returned no image data.")

    def _download(self, url: str) -> bytes:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("The image endpoint returned an unsafe URL.")
        client = self._http or httpx.Client(timeout=self.timeout_seconds)
        owns_client = self._http is None
        try:
            with client.stream("GET", url, timeout=self.timeout_seconds) as response:
                response.raise_for_status()
                content = bytearray()
                for chunk in response.iter_bytes():
                    content.extend(chunk)
                    if len(content) > MAX_IMAGE_BYTES:
                        raise ValueError("The generated image is too large.")
                return bytes(content)
        finally:
            if owns_client:
                client.close()


def build_image_prompt(spec: ImageSpec) -> str:
    """Build the deterministic editorial prompt shared by all providers."""

    parts = [IMAGE_PROMPT_PREFIX]
    style = " ".join((spec.style or "").split())
    if style:
        parts.append(f"Style: {style}.")
    parts.append(" ".join(spec.prompt.split()))
    if spec.negative_prompt:
        parts.append(f"Avoid: {' '.join(spec.negative_prompt.split())}.")
    return " ".join(parts)[:4000]


def validate_image_bytes(content: bytes) -> tuple[int, int, str]:
    """Validate size, format and dimensions and return the actual shape."""

    if not content:
        raise ValueError("The generated image is empty.")
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError("The generated image is too large.")
    try:
        with Image.open(io.BytesIO(content)) as image:
            image_format = (image.format or "").upper()
            width, height = image.size
            if image_format not in ALLOWED_FORMATS:
                raise ValueError("The generated image format is not supported.")
            if width < MIN_IMAGE_DIMENSION or height < MIN_IMAGE_DIMENSION:
                raise ValueError("The generated image is too small.")
            if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                raise ValueError("The generated image is too large.")
            image.verify()
    except OSError:
        raise ValueError("The generated image is not a valid image.") from None
    return width, height, image_format


def optimize_image_bytes(content: bytes, *, max_width: int = 1280) -> tuple[bytes, int, int, str]:
    """Downscale and recompress images for fast preview delivery.

    Returns optimized bytes, width, height, and format. Falls back to the
    original bytes when optimization would fail or produce a larger file.
    """
    if not content:
        raise ValueError("The generated image is empty.")
    try:
        with Image.open(io.BytesIO(content)) as image:
            image_format = (image.format or "PNG").upper()
            if image_format not in ALLOWED_FORMATS:
                raise ValueError("The generated image format is not supported.")
            if image_format in {"PNG", "WEBP"}:
                image = image.convert("RGBA")
            else:
                image = image.convert("RGB")
            width, height = image.size
            if width > max_width:
                target_height = max(1, round(height * (max_width / width)))
                image = image.resize((max_width, target_height), Image.LANCZOS)
                width, height = image.size

            buffer = io.BytesIO()
            target_format = "WEBP"
            save_kwargs: dict[str, Any] = {"format": target_format, "quality": 82, "method": 4}
            if image.mode == "RGBA":
                save_kwargs["lossless"] = False
            image.save(buffer, **save_kwargs)
            optimized = buffer.getvalue()
    except OSError:
        raise ValueError("The generated image is not a valid image.") from None

    if not optimized or len(optimized) >= len(content):
        width, height, image_format = validate_image_bytes(content)
        return content, width, height, image_format
    return optimized, width, height, "WEBP"


def image_extension(image_format: str) -> str:
    return _EXTENSIONS.get(image_format.upper(), "png")


def build_image_provider(
    settings: Settings,
    *,
    client: Any | None = None,
    http_client: httpx.Client | None = None,
) -> ImageProvider:
    """Select the image provider from settings without making a request."""

    if settings.blog_image_max_per_blog <= 0:
        return NullImageProvider()
    if not settings.resolved_blog_image_api_key or not (settings.image_model or "").strip():
        return NullImageProvider()
    validate_blog_provider_settings(settings)
    active_client = client if client is not None else build_image_client(settings)
    return OpenAICompatibleImageProvider(
        active_client,
        settings.image_model.strip(),
        retries=1,
        timeout_seconds=settings.blog_image_timeout_seconds,
        http_client=http_client,
    )


def _decode_b64(encoded: str) -> bytes:
    try:
        return base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The image endpoint returned invalid base64 data.") from None


_INVALID_SIZE_TOKENS = (
    "invalid size",
    "unsupported size",
    "size not supported",
    "invalid image size",
    "invalid dimensions",
    "unsupported dimensions",
    "size must be",
)


def _is_invalid_size(error: Exception) -> bool:
    """Classify a provider size rejection without exposing its message."""

    name = type(error).__name__.lower()
    if "size" in name:
        return True
    message = str(error).lower()
    if any(token in message for token in _INVALID_SIZE_TOKENS):
        return True
    status = getattr(error, "status_code", None)
    return status == 400 and ("size" in message or "dimension" in message)


def _is_transient(error: Exception) -> bool:
    """Only timeouts, rate limits and server-side failures deserve a retry."""

    name = type(error).__name__.lower()
    if any(
        token in name
        for token in ("timeout", "ratelimit", "connection", "internalserver", "serviceunavailable")
    ):
        return True
    status = getattr(error, "status_code", None)
    return isinstance(status, int) and (status == 429 or status >= 500)


def _error_code(error: Exception | None) -> str:
    if error is None:
        return "IMAGE_FAILED"
    name = type(error).__name__
    if "Timeout" in name:
        return "IMAGE_TIMEOUT"
    if "RateLimit" in name:
        return "IMAGE_RATE_LIMITED"
    if _is_invalid_size(error):
        return "IMAGE_INVALID_SIZE"
    if isinstance(error, ValueError):
        return "IMAGE_INVALID"
    return "IMAGE_FAILED"


__all__ = (
    "IMAGE_PROMPT_PREFIX",
    "ImageProvider",
    "ImageRender",
    "NullImageProvider",
    "OpenAICompatibleImageProvider",
    "build_image_prompt",
    "build_image_provider",
    "image_extension",
    "optimize_image_bytes",
    "validate_image_bytes",
)
