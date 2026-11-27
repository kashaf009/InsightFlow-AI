"""Unit tests for the blog image provider abstraction.

Every provider call is faked and every download uses an in-memory transport, so
nothing here touches Euri or the network.
"""

from __future__ import annotations

import base64
import io
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from app.blog.llm import BlogLLMConfigurationError
from app.blog.schemas import ImageSpec
from app.blog.tools.images import (
    IMAGE_PROMPT_PREFIX,
    MAX_IMAGE_BYTES,
    MAX_IMAGE_DIMENSION,
    NullImageProvider,
    OpenAICompatibleImageProvider,
    build_image_prompt,
    build_image_provider,
    image_extension,
    validate_image_bytes,
)
from app.config.settings import Settings
from PIL import Image


class FakeImages:
    """Records image calls and replays queued outcomes."""

    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    def generate(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if not self.outcomes:
            raise AssertionError("unexpected image generation call")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeImageClient:
    """The one attribute ``OpenAICompatibleImageProvider`` reads."""

    def __init__(self, outcomes: list[Any]) -> None:
        self.images = FakeImages(outcomes)


class FakeTimeoutError(Exception):
    """Name-based transient failure, like the OpenAI SDK timeouts."""


class FakeRateLimitError(Exception):
    """Name-based rate limit failure."""


class FakeStatusError(Exception):
    """Failure with an HTTP status code."""

    def __init__(self, status_code: int) -> None:
        super().__init__(f"status {status_code}")
        self.status_code = status_code


class FakeInvalidSizeError(Exception):
    """Provider size rejection carrying text that must never be surfaced."""

    def __init__(self, message: str = "invalid size: 1344x768") -> None:
        super().__init__(message)
        self.status_code = 400


def _image_bytes(
    image_format: str = "PNG",
    *,
    size: tuple[int, int] = (512, 512),
) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "navy").save(buffer, format=image_format)
    return buffer.getvalue()


def _b64(content: bytes) -> str:
    return base64.b64encode(content).decode("ascii")


def _response(**attributes: Any) -> SimpleNamespace:
    return SimpleNamespace(data=[SimpleNamespace(**attributes)])


def _spec(**overrides: Any) -> ImageSpec:
    values: dict[str, Any] = {
        "id": "img-1",
        "role": "inline",
        "section_id": "s-1",
        "anchor": "## Governance",
        "prompt": "An abstract editorial illustration of a governance dashboard",
        "negative_prompt": "logos, watermarks",
        "alt_text": "Abstract governance dashboard illustration",
        "caption": "Governance needs a clear operating model.",
        "style": "editorial illustration",
    }
    values.update(overrides)
    return ImageSpec(**values)


def _settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **overrides)


def _provider(
    outcomes: list[Any],
    *,
    retries: int = 1,
    http_client: httpx.Client | None = None,
) -> tuple[OpenAICompatibleImageProvider, FakeImageClient]:
    fake = FakeImageClient(outcomes)
    return (
        OpenAICompatibleImageProvider(
            fake,
            "euri-image-fast",
            retries=retries,
            timeout_seconds=30,
            http_client=http_client,
        ),
        fake,
    )


def test_build_image_prompt_is_deterministic_and_editorial() -> None:
    spec = _spec(prompt="  A   calm\n editorial scene ", style=" muted ", negative_prompt=" logos ")

    prompt = build_image_prompt(spec)

    assert prompt.startswith(IMAGE_PROMPT_PREFIX)
    assert "Style: muted." in prompt
    assert "A calm editorial scene" in prompt
    assert "Avoid: logos." in prompt
    assert build_image_prompt(spec) == prompt


def test_build_image_prompt_is_capped() -> None:
    spec = _spec(prompt="word " * 200, style="x" * 120, negative_prompt="y" * 600)

    assert len(build_image_prompt(spec)) <= 4000


def test_null_provider_is_selected_when_images_are_disabled() -> None:
    settings = _settings(
        blog_image_max_per_blog=0,
        euri_api_key="test-key",
        image_model="euri-image-fast",
    )
    provider = build_image_provider(settings)

    assert isinstance(provider, NullImageProvider)
    assert provider.available is False

    render = provider.generate(_spec())
    assert render.ok is False
    assert render.content is None
    assert render.image.status == "failed"
    assert render.image.error == "IMAGE_DISABLED"
    assert render.image.spec_id == "img-1"


def test_null_provider_is_selected_without_key_or_model() -> None:
    no_key = _settings(blog_image_api_key=None, euri_api_key=None, image_model="euri-image-fast")
    no_model = _settings(euri_api_key="test-key", image_model="   ")

    assert isinstance(build_image_provider(no_key), NullImageProvider)
    assert isinstance(build_image_provider(no_model), NullImageProvider)


def test_build_image_provider_selects_the_euri_provider() -> None:
    settings = _settings(
        euri_api_key="test-key",
        image_model=" euri-image-fast ",
        blog_image_timeout_seconds=20,
        blog_image_max_per_blog=2,
    )
    fake = FakeImageClient([_response(b64_json=_b64(_image_bytes()))])

    provider = build_image_provider(settings, client=fake)

    assert isinstance(provider, OpenAICompatibleImageProvider)
    assert provider.available is True
    assert provider.model == "euri-image-fast"
    assert provider.timeout_seconds == 20
    assert provider.generate(_spec()).ok is True


def test_generate_accepts_b64_response_and_records_metadata() -> None:
    content = _image_bytes()
    provider, fake = _provider([_response(b64_json=_b64(content))])

    render = provider.generate(_spec())

    assert render.ok is True
    assert render.content == content
    assert render.image.status == "ready"
    assert render.image.provider == "euri"
    assert render.image.model == "euri-image-fast"
    assert render.image.size == "1024x1024"
    assert render.image.width == 512
    assert render.image.height == 512
    assert render.image.bytes == len(content)
    assert render.image.error is None

    call = fake.images.calls[0]
    assert call["model"] == "euri-image-fast"
    assert call["n"] == 1
    assert call["size"] == "1024x1024"
    assert call["response_format"] == "b64_json"
    assert call["prompt"].startswith(IMAGE_PROMPT_PREFIX)


def test_build_image_provider_locks_the_model_to_the_euri_provider() -> None:
    settings = _settings(
        euri_api_key="test-key",
        euri_base_url="https://api.euron.one/api/v1/euri",
        text_model="euri-fast",
        image_model="gpt-image-1",
        blog_image_max_per_blog=3,
    )

    with pytest.raises(BlogLLMConfigurationError):
        build_image_provider(settings)


def test_generate_normalizes_aspect_ratio_sizes_before_the_provider_call() -> None:
    provider, fake = _provider([_response(b64_json=_b64(_image_bytes()))])

    render = provider.generate(_spec(), size="16:9")

    assert render.ok is True
    assert render.image.size == "1344x768"
    assert fake.images.calls[0]["size"] == "1344x768"


def test_generate_accepts_url_response_after_response_format_fallback() -> None:
    content = _image_bytes()
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(200, content=content)

    outcomes = [
        TypeError("unexpected keyword argument 'response_format'"),
        _response(url="https://images.example/a.png"),
    ]
    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        provider, fake = _provider(outcomes, http_client=http_client)
        render = provider.generate(_spec(), size="512x512")

    assert render.ok is True
    assert render.content == content
    assert render.image.size == "512x512"
    assert requested == ["https://images.example/a.png"]
    assert len(fake.images.calls) == 2
    assert fake.images.calls[0]["response_format"] == "b64_json"
    assert "response_format" not in fake.images.calls[1]
    assert fake.images.calls[1]["size"] == "512x512"


def test_generate_rejects_an_unsafe_download_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("unsafe URLs must never be downloaded")

    outcomes = [
        TypeError("response_format unsupported"),
        _response(url="file:///etc/passwd"),
    ]
    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        provider, _ = _provider(outcomes, http_client=http_client)
        render = provider.generate(_spec())

    assert render.ok is False
    assert render.image.error == "IMAGE_INVALID"


def test_invalid_bytes_fail_without_retrying() -> None:
    provider, fake = _provider([_response(b64_json=_b64(b"not an image"))])

    render = provider.generate(_spec())

    assert render.ok is False
    assert render.content is None
    assert render.image.error == "IMAGE_INVALID"
    assert len(fake.images.calls) == 1


def test_transient_error_retries_once_then_succeeds() -> None:
    provider, fake = _provider([FakeTimeoutError("slow"), _response(b64_json=_b64(_image_bytes()))])

    render = provider.generate(_spec())

    assert render.ok is True
    assert len(fake.images.calls) == 2


def test_retry_exhaustion_returns_a_failed_render_without_leaking_details() -> None:
    provider, fake = _provider(
        [FakeTimeoutError("socket token=secret"), FakeTimeoutError("socket token=secret")]
    )

    render = provider.generate(_spec())

    assert render.ok is False
    assert render.content is None
    assert render.image.status == "failed"
    assert render.image.error == "IMAGE_TIMEOUT"
    assert "secret" not in (render.image.error or "")
    assert len(fake.images.calls) == 2


def test_invalid_size_retries_once_with_the_safe_default() -> None:
    provider, fake = _provider(
        [FakeInvalidSizeError("invalid size: 1344x768"), _response(b64_json=_b64(_image_bytes()))]
    )

    render = provider.generate(_spec(), size="16:9")

    assert render.ok is True
    assert render.image.size == "1024x1024"
    assert [call["size"] for call in fake.images.calls] == ["1344x768", "1024x1024"]


def test_persistent_invalid_size_returns_a_stable_code_without_provider_text() -> None:
    provider, fake = _provider(
        [
            FakeInvalidSizeError("invalid size: token=secret"),
            FakeInvalidSizeError("invalid size: token=secret"),
        ]
    )

    render = provider.generate(_spec(), size="16:9")

    assert render.ok is False
    assert render.image.status == "failed"
    assert render.image.error == "IMAGE_INVALID_SIZE"
    assert "secret" not in (render.image.error or "")
    assert [call["size"] for call in fake.images.calls] == ["1344x768", "1024x1024"]


def test_invalid_size_does_not_trigger_the_response_format_fallback() -> None:
    provider, fake = _provider(
        [FakeInvalidSizeError("unsupported size"), _response(b64_json=_b64(_image_bytes()))]
    )

    render = provider.generate(_spec(), size="9:16")

    assert render.ok is True
    # One call per attempt: no second call without response_format.
    assert len(fake.images.calls) == 2
    assert all(call["response_format"] == "b64_json" for call in fake.images.calls)


def test_server_status_is_transient_but_client_status_is_not() -> None:
    transient, transient_fake = _provider(
        [FakeStatusError(503), _response(b64_json=_b64(_image_bytes()))]
    )
    assert transient.generate(_spec()).ok is True
    assert len(transient_fake.images.calls) == 2

    permanent, permanent_fake = _provider([FakeStatusError(400), FakeStatusError(400)])
    render = permanent.generate(_spec())
    assert render.ok is False
    assert render.image.error == "IMAGE_FAILED"
    # One attempt with response_format, one fallback without, and no retry loop.
    assert len(permanent_fake.images.calls) == 2


def test_rate_limit_maps_to_a_specific_error_code() -> None:
    provider, _ = _provider([FakeRateLimitError("slow down")], retries=0)

    render = provider.generate(_spec())

    assert render.ok is False
    assert render.image.error == "IMAGE_RATE_LIMITED"


@pytest.mark.parametrize("image_format", ["PNG", "JPEG", "WEBP"])
def test_validate_image_bytes_accepts_supported_formats(image_format: str) -> None:
    width, height, detected = validate_image_bytes(_image_bytes(image_format))

    assert (width, height) == (512, 512)
    assert detected == image_format
    assert image_extension(detected) in {"png", "jpg", "webp"}


def test_image_extension_defaults_to_png() -> None:
    assert image_extension("PNG") == "png"
    assert image_extension("JPEG") == "jpg"
    assert image_extension("WEBP") == "webp"
    assert image_extension("GIF") == "png"


def test_validate_image_bytes_rejects_empty_and_garbage() -> None:
    with pytest.raises(ValueError, match="empty"):
        validate_image_bytes(b"")
    with pytest.raises(ValueError, match="not a valid image"):
        validate_image_bytes(b"not an image")
    with pytest.raises(ValueError, match="not a valid image"):
        validate_image_bytes(_image_bytes()[:60])


def test_validate_image_bytes_rejects_unsupported_small_and_large_images(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValueError, match="format is not supported"):
        validate_image_bytes(_image_bytes("GIF"))

    with pytest.raises(ValueError, match="too small"):
        validate_image_bytes(_image_bytes(size=(128, 128)))

    monkeypatch.setattr("app.blog.tools.images.MAX_IMAGE_DIMENSION", 512)
    with pytest.raises(ValueError, match="too large"):
        validate_image_bytes(_image_bytes(size=(600, 600)))

    monkeypatch.setattr("app.blog.tools.images.MAX_IMAGE_BYTES", 32)
    with pytest.raises(ValueError, match="too large"):
        validate_image_bytes(_image_bytes())


def test_bounds_are_sane() -> None:
    assert MAX_IMAGE_BYTES == 8 * 1024 * 1024
    assert MAX_IMAGE_DIMENSION == 4096
