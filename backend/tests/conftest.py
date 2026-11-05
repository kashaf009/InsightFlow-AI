"""Shared test configuration.

Rate limiting is disabled before any application module imports the limiter,
so route-level limits never accumulate across tests.
"""

import os

os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
