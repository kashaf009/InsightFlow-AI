"""Shared test configuration.

Rate limiting is disabled before any application module imports the limiter,
so route-level limits never accumulate across tests.
"""

import os

os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

# Tests build their own in-memory SQLite databases and override the session
# dependency. Clear any developer database URLs so app startup recovery never
# dials a real Postgres instance (seconds per TestClient, and it can touch live
# data). Always set these explicitly rather than setdefault so a local .env or
# shell export cannot leak into the suite.
os.environ["DATABASE_URL"] = ""
os.environ["SUPABASE_DB_URL"] = ""
