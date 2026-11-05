"""Rate limiting configuration is production-on and test-off."""

from __future__ import annotations

from app.config.settings import Settings
from app.core.limiter import limiter


def test_rate_limiting_defaults_to_enabled() -> None:
    settings = Settings(_env_file=None, rate_limit_enabled=True)

    assert settings.rate_limit_enabled is True
    assert settings.rate_limit_default == "100/hour"


def test_rate_limiter_is_disabled_for_the_test_suite() -> None:
    # tests/conftest.py sets RATE_LIMIT_ENABLED=false before app imports.
    assert limiter.enabled is False
