"""Database engine and request-scoped SQLAlchemy sessions."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from ..config.settings import get_settings
from ..core.errors import DatabaseConfigurationError


def normalize_database_url(url: str) -> str:
    """Use psycopg 3 for plain PostgreSQL URLs supplied by Supabase."""

    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    return url


@lru_cache
def get_engine(database_url: str) -> Engine:
    """Create one engine per normalized URL without logging credentials."""

    return create_engine(normalize_database_url(database_url), pool_pre_ping=True)


def get_db_session() -> Iterator[Session]:
    """Yield a request-scoped session or a safe configuration error."""

    database_url = get_settings().resolved_database_url
    if not database_url:
        raise DatabaseConfigurationError()

    with Session(get_engine(database_url)) as session:
        yield session
