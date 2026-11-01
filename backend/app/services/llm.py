"""Thin OpenAI-compatible adapter for the bounded analysis agent.

Groq, Euri, and a local Ollama server all expose the chat-completions shape
used here, so the orchestrator stays provider-agnostic. The adapter only
transports a system/user prompt and returns a parsed JSON object; it never
interprets the plan, calls a tool, or retries business logic.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import httpx

from ..config.settings import Settings

ProviderName = Literal["groq", "euri", "ollama"]


class LLMConfigurationError(RuntimeError):
    """The selected provider profile is incomplete."""


class LLMTransportError(RuntimeError):
    """The provider could not be reached or returned a non-success status."""


class LLMOutputError(RuntimeError):
    """The provider returned a non-JSON or non-object completion."""


@dataclass(frozen=True)
class LLMProviderConfig:
    """The resolved, secret-bearing connection profile for one provider."""

    provider: ProviderName
    base_url: str
    model: str
    api_key: str | None = None


@dataclass(frozen=True)
class LLMCompletion:
    """One parsed completion plus the token usage the provider reported."""

    content: dict[str, Any]
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class LLMClient(Protocol):
    """The narrow interface the orchestrator depends on."""

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        max_output_tokens: int,
        timeout_seconds: float,
    ) -> LLMCompletion:
        """Return one JSON object completion for the given prompt."""


def provider_config(settings: Settings) -> LLMProviderConfig:
    """Resolve the selected provider profile or fail before any request."""

    provider = settings.llm_provider.strip().lower()
    if provider == "groq":
        config = LLMProviderConfig(
            provider="groq",
            base_url=settings.groq_base_url.strip(),
            model=settings.groq_model.strip(),
            api_key=(settings.groq_api_key or "").strip() or None,
        )
    elif provider == "euri":
        config = LLMProviderConfig(
            provider="euri",
            base_url=settings.euri_base_url.strip(),
            model=settings.euri_model.strip(),
            api_key=(settings.euri_api_key or "").strip() or None,
        )
    elif provider == "ollama":
        config = LLMProviderConfig(
            provider="ollama",
            base_url=settings.ollama_base_url.strip(),
            model=settings.ollama_model.strip(),
            api_key=(settings.ollama_api_key or "").strip() or None,
        )
    else:  # pragma: no cover - guarded by the Literal settings type
        raise LLMConfigurationError("The configured LLM provider is not supported.")

    if not config.base_url or not config.model:
        raise LLMConfigurationError("The LLM provider profile is incomplete.")
    if config.provider != "ollama" and config.api_key is None:
        raise LLMConfigurationError("The selected LLM provider requires an API key.")
    return config


def build_llm_client(
    settings: Settings,
    *,
    http_client: httpx.Client | None = None,
) -> LLMClient:
    """Build the provider client from server-side settings."""

    return OpenAICompatibleClient(provider_config(settings), http_client=http_client)


class OpenAICompatibleClient:
    """A minimal JSON-mode chat-completions client."""

    def __init__(
        self,
        config: LLMProviderConfig,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._config = config
        self._client = http_client or httpx.Client()
        self._owns_client = http_client is None

    @property
    def config(self) -> LLMProviderConfig:
        return self._config

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> OpenAICompatibleClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        max_output_tokens: int,
        timeout_seconds: float,
    ) -> LLMCompletion:
        headers = {"Content-Type": "application/json"}
        if self._config.api_key is not None:
            headers["Authorization"] = f"Bearer {self._config.api_key}"
        payload = {
            "model": self._config.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "max_tokens": max_output_tokens,
            "response_format": {"type": "json_object"},
            "stream": False,
        }
        url = f"{self._config.base_url.rstrip('/')}/chat/completions"
        try:
            response = self._client.post(
                url,
                json=payload,
                headers=headers,
                timeout=timeout_seconds,
            )
        except httpx.TimeoutException:
            raise LLMTransportError("The LLM request timed out.") from None
        except httpx.HTTPError:
            raise LLMTransportError("The LLM provider could not be reached.") from None

        if response.status_code >= 400:
            raise LLMTransportError("The LLM provider rejected the request.")
        try:
            body = response.json()
        except ValueError:
            raise LLMOutputError("The LLM provider returned a non-JSON response.") from None
        return _completion_from_body(body)


def _completion_from_body(body: Any) -> LLMCompletion:
    """Extract and parse the assistant message without trusting its shape."""

    if not isinstance(body, dict):
        raise LLMOutputError("The LLM provider returned an unexpected response.")
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMOutputError("The LLM provider returned no completion.")
    first = choices[0]
    if not isinstance(first, dict):
        raise LLMOutputError("The LLM provider returned an unexpected completion.")
    message = first.get("message")
    if not isinstance(message, dict):
        raise LLMOutputError("The LLM provider returned no assistant message.")
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise LLMOutputError("The LLM provider returned empty content.")
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        raise LLMOutputError("The LLM provider returned non-JSON content.") from None
    if not isinstance(parsed, dict):
        raise LLMOutputError("The LLM provider did not return a JSON object.")

    usage = body.get("usage")
    prompt_tokens = 0
    completion_tokens = 0
    if isinstance(usage, dict):
        prompt_tokens = _non_negative_int(usage.get("prompt_tokens"))
        completion_tokens = _non_negative_int(usage.get("completion_tokens"))
    return LLMCompletion(
        content=parsed,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def _non_negative_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0
    return value


__all__ = [
    "LLMClient",
    "LLMCompletion",
    "LLMConfigurationError",
    "LLMOutputError",
    "LLMProviderConfig",
    "LLMTransportError",
    "OpenAICompatibleClient",
    "ProviderName",
    "build_llm_client",
    "provider_config",
]
