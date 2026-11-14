"""Environment-backed application settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Development-only browser origins: any loopback port and the private IPv4
# ranges a laptop or phone on the same network uses. Production keeps exact
# origins from CORS_ALLOWED_ORIGINS.
_DEV_CORS_ORIGIN_REGEX = (
    r"^https?://("
    r"localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]"
    r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
    r")(?::\d{1,5})?$"
)


class Settings(BaseSettings):
    """Settings that are safe to load even before Supabase is configured."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"
    cors_allowed_origins: str = "http://localhost:3000"

    # SlowAPI rate limiting. Route-level limits are declared on the endpoints;
    # the default applies to decorated routes without an explicit limit.
    rate_limit_enabled: bool = True
    rate_limit_default: str = "100/hour"

    # Long-term memory embeddings. Local hashing keeps this offline; the
    # column is pgvector on PostgreSQL and JSON on SQLite.
    memory_embeddings_enabled: bool = True

    supabase_url: str | None = None
    supabase_service_role_key: str | None = None
    database_url: str | None = None
    supabase_db_url: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_secret: str | None = None
    supabase_jwt_audience: str = "authenticated"
    supabase_jwt_issuer: str | None = None
    jwt_algorithms: str = "HS256,RS256,ES256"
    jwt_clock_skew_seconds: int = Field(default=10, ge=0, le=60)
    max_upload_mb: int = Field(default=50, ge=1, le=512)
    max_rows: int = Field(default=200_000, ge=1, le=5_000_000)
    max_columns: int = Field(default=1_000, ge=1, le=16_384)
    max_uncompressed_xlsx_mb: int = Field(default=200, ge=1, le=2_000)
    storage_backend: str = "local"
    storage_root: str = ".data/storage"
    storage_bucket_raw: str = "raw-uploads"
    storage_bucket_cleaned: str = "cleaned-data"
    storage_bucket_exports: str = "exports"
    signed_url_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    export_signing_secret: str | None = None
    public_api_base_url: str | None = None
    export_max_rows: int = Field(default=200_000, ge=1, le=1_000_000)
    export_max_mb: int = Field(default=25, ge=1, le=100)

    # Phase 7 analysis agent. Provider keys stay server-side and untracked.
    llm_provider: Literal["groq", "euri", "ollama"] = "ollama"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    euri_base_url: str = "https://api.euron.one/api/v1/euri"
    euri_api_key: str | None = None
    euri_model: str = "gpt-4.1"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_api_key: str | None = None
    ollama_model: str = "llama3.1:latest"
    agent_max_tool_calls: int = Field(default=8, ge=1, le=8)
    agent_timeout_seconds: int = Field(default=60, ge=5, le=300)
    agent_max_output_tokens: int = Field(default=2_000, ge=128, le=8_192)
    agent_max_run_tokens: int = Field(default=20_000, ge=1_000, le=200_000)
    agent_max_retries: int = Field(default=2, ge=0, le=3)

    @property
    def resolved_database_url(self) -> str | None:
        """Prefer the application URL, with Supabase's connection name as a fallback."""

        return self.database_url or self.supabase_db_url

    @property
    def allowed_cors_origins(self) -> list[str]:
        """Return exact browser origins allowed to call the API."""

        origins: list[str] = []
        for origin in self.cors_allowed_origins.split(","):
            stripped = origin.strip()
            if stripped:
                origins.append(stripped)
        if self.app_env.lower() in {"development", "dev", "local"}:
            for local_origin in (
                "http://localhost:3000",
                "http://localhost:3001",
                "http://127.0.0.1:3000",
                "http://127.0.0.1:3001",
            ):
                if local_origin not in origins:
                    origins.append(local_origin)
        return origins

    @property
    def allowed_cors_origin_regex(self) -> str | None:
        """Allow loopback and private-network origins in local development only."""

        if self.app_env.lower() not in {"development", "dev", "local"}:
            return None
        return _DEV_CORS_ORIGIN_REGEX

    @property
    def allowed_jwt_algorithms(self) -> tuple[str, ...]:
        """Return normalized, explicitly configured signing algorithms."""

        return tuple(
            algorithm.strip() for algorithm in self.jwt_algorithms.split(",") if algorithm.strip()
        )

    @property
    def max_upload_bytes(self) -> int:
        """Return the configured upload cap in bytes."""

        return self.max_upload_mb * 1024 * 1024

    @property
    def max_uncompressed_xlsx_bytes(self) -> int:
        """Return the configured XLSX archive expansion cap in bytes."""

        return self.max_uncompressed_xlsx_mb * 1024 * 1024

    @property
    def export_max_bytes(self) -> int:
        """Return the configured export size cap in bytes."""

        return self.export_max_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Load settings once per process, without requiring Supabase for health."""

    return Settings()
